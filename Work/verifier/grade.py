#!/usr/bin/env python3
"""Automated hardware-in-the-loop grader for Reliable Production Event Signal Controller.

Invoked by report.py as:
    python3 grade.py <app_dir> <result_json_path>

Stages only permitted model files (src/ and optional prj.conf) alongside pristine
CMakeLists.txt and board overlay from /tests/, builds with `west build` for
`nucleo_f767zi`, runs 4 deterministic hidden Renode scenarios on Renode's own
nucleo_f767zi platform, drives sw0 with the board's user button (press = part
present), records actual GPIO transitions on led0 (PB0) and led2 (PB14) in virtual
time, and writes the weighted check results JSON.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
BOARD = "nucleo_f767zi"
PROJECT_NAME = "event_controller"
RENODE_PLATFORM = "@platforms/boards/nucleo_f767zi.repl"

BUILD_TIMEOUT_S = 240
RENODE_TIMEOUT_S = 90

GPIOB_MODER = 0x40020400
BOOT_SNAP_MS = 500

WEIGHTS = {
    "build_and_init": 0.10,
    "glitch_rejection": 0.20,
    "isolated_event": 0.15,
    "pulse_timing": 0.15,
    "burst_preservation": 0.25,
    "jam_fault_alarm": 0.15,
}


@dataclass
class Pulse:
    start_ms: float
    end_ms: float

    @property
    def width_ms(self) -> float:
        return self.end_ms - self.start_ms


@dataclass
class Run:
    """What one Renode scenario recorded."""
    led0: list[tuple[float, int]] = field(default_factory=list)
    led2: list[tuple[float, int]] = field(default_factory=list)
    moder_b: int | None = None      # GPIOB MODER read at BOOT_SNAP_MS
    probes_ok: bool = False         # LED probes attached to PB0 / PB14
    done: bool = False              # scenario ran to its last step
    problem: str = ""               # why it did not, for the check notes


def parse_trace(csv_text: str) -> Run:
    """Parse the probe file one Renode scenario wrote.

    led0,<ms>,<0|1> / led2,<ms>,<0|1>   GPIO level changes on PB0 / PB14
    probe,ok | probe_error,<msg>        probe attach result
    snap,<ms>,<moder>                   GPIOB MODER at the end of the idle start
    done,<ms>                           last scenario step reached
    """
    run = Run()
    for raw in csv_text.splitlines():
        parts = [p.strip() for p in raw.strip().split(",")]
        if not parts or not parts[0]:
            continue
        tag = parts[0]
        try:
            if tag in ("led0", "led2") and len(parts) == 3:
                edge = (float(parts[1]), 1 if int(parts[2]) else 0)
                (run.led0 if tag == "led0" else run.led2).append(edge)
            elif tag == "probe" and parts[1:2] == ["ok"]:
                run.probes_ok = True
            elif tag == "probe_error":
                run.problem = "probe error: " + ",".join(parts[1:])
            elif tag == "snap" and len(parts) == 3:
                run.moder_b = int(parts[2])
            elif tag == "done":
                run.done = True
        except ValueError:
            continue
    return run


def _pin_mode(moder: int, pin: int) -> int:
    return (moder >> (2 * pin)) & 0x3


def extract_pulses(edges: list[tuple[float, int]]) -> tuple[list[Pulse], bool]:
    """Convert raw GPIO edge transitions into (list of completed pulses, stuck_high)."""
    pulses: list[Pulse] = []
    high_start: float | None = None
    for t_ms, val in edges:
        if val == 1 and high_start is None:
            high_start = t_ms
        elif val == 0 and high_start is not None:
            pulses.append(Pulse(start_ms=high_start, end_ms=t_ms))
            high_start = None
    return pulses, (high_start is not None)


# Loaded into Renode's Python engine with `include`. Hooks the board's own LEDs on
# PB0 (GreenLED = led0) and PB14 (RedLED = led2) and logs every level change with its
# virtual time. Also adds two Monitor commands: `snap_gpio` and `trace_done`.
PROBE_PY = r'''
from Antmicro.Renode.Peripherals.Miscellaneous import LED

_m = monitor.Machine
_f = open(TRACE_PATH, 'a')

def _w(line):
    _f.write(line + '\n')
    _f.flush()

def _now():
    return _m.ElapsedVirtualTime.TimeElapsed.TotalMilliseconds

def _hook(ch):
    def _cb(led, state):
        _w('%s,%.3f,%d' % (ch, _now(), 1 if state else 0))
    return _cb

try:
    _want = {'GreenLED': 'led0', 'RedLED': 'led2'}
    _got = []
    for _led in _m.GetPeripheralsOfType[LED]():
        _name = _m.GetLocalName(_led)
        if _name in _want:
            _led.StateChanged += _hook(_want[_name])
            _got.append(_name)
    if len(_got) == 2:
        _w('probe,ok')
    else:
        _w('probe_error,found only %s' % _got)
except Exception as _e:
    _w('probe_error,%r' % (_e,))

def mc_snap_gpio():
    _w('snap,%.3f,%d' % (_now(), _m.SystemBus.ReadDoubleWord(GPIOB_MODER)))

def mc_trace_done():
    _w('done,%.3f' % _now())
'''


def build_probe_py(trace_path: str) -> str:
    return f"TRACE_PATH = {trace_path!r}\nGPIOB_MODER = {GPIOB_MODER}\n" + PROBE_PY


def build_resc_script(elf_path: str, probe_py_path: str, commands: list[tuple[str, int]]) -> str:
    """Renode script: the stock nucleo_f767zi platform, the firmware, the probes, the scenario.

    sw0 is driven with the board's user button (sysbus.gpioPortC.UserButton1): Press
    pulls PC13 low, which is sw0 active (the board devicetree marks it GPIO_ACTIVE_LOW).
    """
    lines = [
        'mach create "unit"',
        f"machine LoadPlatformDescription {RENODE_PLATFORM}",
        f"sysbus LoadELF @{elf_path}",
        f"include @{probe_py_path}",
        "emulation SetAdvanceImmediately true",
    ]
    t_ms = 0
    snapped = False
    for action, arg in commands:
        if action == "run":
            if not snapped and t_ms + arg >= BOOT_SNAP_MS:
                # split the run so GPIOB MODER is read exactly at BOOT_SNAP_MS
                first = BOOT_SNAP_MS - t_ms
                if first > 0:
                    lines.append(f'emulation RunFor "{first / 1000:.3f}"')
                lines.append("snap_gpio")
                snapped = True
                rest = arg - first
                if rest > 0:
                    lines.append(f'emulation RunFor "{rest / 1000:.3f}"')
            else:
                lines.append(f'emulation RunFor "{arg / 1000:.3f}"')
            t_ms += arg
        elif action == "press":
            lines.append("sysbus.gpioPortC.UserButton1 Press")
        elif action == "release":
            lines.append("sysbus.gpioPortC.UserButton1 Release")
    lines += ["trace_done", "quit"]
    return "\n".join(lines) + "\n"


def scenario_startup_and_glitches() -> list[tuple[str, int]]:
    """Scenario 1: 500 ms idle, 4 glitch/chatter patterns, then 1 recovery event."""
    return [
        ("run", 500),
        ("press", 0), ("run", 6), ("release", 0), ("run", 144),
        ("press", 0), ("run", 12), ("release", 0), ("run", 138),
        ("press", 0), ("run", 16), ("release", 0), ("run", 184),
        ("press", 0), ("run", 8), ("release", 0), ("run", 6),
        ("press", 0), ("run", 10), ("release", 0), ("run", 6),
        ("press", 0), ("run", 8), ("release", 0), ("run", 462),
        ("press", 0), ("run", 40), ("release", 0), ("run", 260),
    ]


def scenario_isolated_and_sustained() -> list[tuple[str, int]]:
    """Scenario 2: Isolated event, sustained 320 ms (< 500 ms), and short-gap re-arm."""
    return [
        ("run", 500),
        ("press", 0), ("run", 45), ("release", 0), ("run", 355),
        ("press", 0), ("run", 320), ("release", 0), ("run", 280),
        ("press", 0), ("run", 35), ("release", 0), ("run", 10),
        ("press", 0), ("run", 35), ("release", 0), ("run", 420),
    ]


def scenario_burst_8_events() -> list[tuple[str, int]]:
    """Scenario 3: Rapid burst of 8 valid events (30 ms on / 30 ms off) + recovery."""
    cmds: list[tuple[str, int]] = [("run", 500)]
    for _ in range(8):
        cmds.extend([("press", 0), ("run", 30), ("release", 0), ("run", 30)])
    cmds.append(("run", 1520))
    cmds.extend([("press", 0), ("run", 40), ("release", 0), ("run", 260)])
    return cmds


JAM_RESTART_MS = 500 + 300 + 10
JAM_RELEASE_MS = JAM_RESTART_MS + 650 + 10 + 140
RECOVERY_MS = JAM_RELEASE_MS + 300


def scenario_jam_fault_and_recovery() -> list[tuple[str, int]]:
    """Interrupt continuous activity before the alarm and again while it is on."""
    return [
        ("run", 500),
        ("press", 0), ("run", 300),
        # Restart jam timing without accepting a second part.
        ("release", 0), ("run", 10),
        ("press", 0), ("run", 650),
        # The same interruption must leave an asserted alarm on.
        ("release", 0), ("run", 10),
        ("press", 0), ("run", 140),
        ("release", 0), ("run", 300),
        # Normal part after the alarm clears.
        ("press", 0), ("run", 40), ("release", 0), ("run", 260),
    ]


def _not_measured(name: str, run: Run) -> str:
    if not run.probes_ok:
        return f"{name}: not measured ({run.problem or 'LED probes did not attach'})"
    if not run.done:
        return f"{name}: not measured ({run.problem or 'Renode did not finish the scenario'})"
    return ""


def evaluate_scenarios(s1: Run, s2: Run, s3: Run, s4: Run) -> dict[str, dict]:
    """Evaluate all 6 weighted requirements from recorded led0 & led2 traces."""
    p1, stuck1 = extract_pulses(s1.led0)
    a1, astuck1 = extract_pulses(s1.led2)
    p2, stuck2 = extract_pulses(s2.led0)
    a2, astuck2 = extract_pulses(s2.led2)
    p3, stuck3 = extract_pulses(s3.led0)
    a3, astuck3 = extract_pulses(s3.led2)
    p4, stuck4 = extract_pulses(s4.led0)
    a4, astuck4 = extract_pulses(s4.led2)

    unmeasured = {
        name: _not_measured(name, run)
        for name, run in (("s1", s1), ("s2", s2), ("s3", s3), ("s4", s4))
    }

    checks: dict[str, dict] = {}

    # R1: Build & Safe Initialization (0.10)
    # Needs positive evidence: the firmware put PB0 and PB14 in an output mode
    # (MODER 01 general output or 10 alternate function, not input/analog) by the end
    # of the 500 ms idle start, and neither line went high during that idle time.
    r1_reasons: list[str] = []
    if unmeasured["s1"]:
        r1_reasons.append(unmeasured["s1"])
    else:
        if s1.moder_b is None:
            r1_reasons.append("GPIOB MODER was not read at 500 ms")
        else:
            for label, pin in (("led0 PB0", 0), ("led2 PB14", 14)):
                mode = _pin_mode(s1.moder_b, pin)
                if mode not in (0b01, 0b10):
                    r1_reasons.append(
                        f"{label} not configured as an output at 500 ms (MODER bits {mode:02b})"
                    )
        if not any(p.start_ms >= 500.0 for p in p1):
            r1_reasons.append("no completed led0 pulse after startup to demonstrate a working output")
        startup_p = [p for p in p1 if p.start_ms < 500.0]
        startup_a = [a for a in a1 if a.start_ms < 500.0]
        early_hi = [t for t, v in s1.led0 + s1.led2 if v == 1 and t < 500.0]
        if startup_p or startup_a or early_hi:
            r1_reasons.append(
                f"activity during idle start: led0_pulses={len(startup_p)}, "
                f"led2_alarms={len(startup_a)}, rising_edges={len(early_hi)}"
            )
    r1_ok = not r1_reasons
    checks["build_and_init"] = {
        "passed": r1_ok,
        "weight": WEIGHTS["build_and_init"],
        "note": "Clean build; PB0 and PB14 configured as outputs and held low through 500 ms idle."
        if r1_ok
        else "; ".join(r1_reasons),
    }

    # R2: Glitch & Noise Rejection (0.20)
    glitch_window = [p for p in p1 if 500.0 <= p.start_ms < 1500.0]
    recovery_s1 = [p for p in p1 if p.start_ms >= 1500.0]
    r2_ok = (
        len(glitch_window) == 0
        and len(recovery_s1) == 1
        and len(a1) == 0
        and not stuck1
        and not astuck1
    )
    checks["glitch_rejection"] = {
        "passed": r2_ok,
        "weight": WEIGHTS["glitch_rejection"],
        "note": "Rejected all glitches/chatter and accepted post-noise recovery event."
        if r2_ok
        else (
            f"Glitch rejection failed: {len(glitch_window)} false pulse(s) during noise "
            f"(expected 0), {len(recovery_s1)} recovery pulse(s) (expected 1)."
        ),
    }

    # R3: Isolated Valid Event Detection & Re-arming (0.15)
    r3_reasons: list[str] = []
    if stuck2 or astuck2 or len(a2) > 0:
        r3_reasons.append("unexpected stuck output or false jam alarm (< 500 ms)")
    if len(p2) != 3:
        r3_reasons.append(f"expected 3 pulses in isolated/sustained/re-arm scenario, got {len(p2)}")
    else:
        lat_a = p2[0].start_ms - 500.0
        lat_b = p2[1].start_ms - 900.0
        lat_c = p2[2].start_ms - 1500.0
        if not (20.0 <= lat_a <= 40.0):
            r3_reasons.append(f"event A latency {lat_a:.1f} ms outside [20, 40] ms")
        if not (20.0 <= lat_b <= 40.0):
            r3_reasons.append(f"event B latency {lat_b:.1f} ms outside [20, 40] ms")
        if not (20.0 <= lat_c <= 40.0):
            r3_reasons.append(f"event C latency {lat_c:.1f} ms outside [20, 40] ms")
    r3_ok = len(r3_reasons) == 0
    checks["isolated_event"] = {
        "passed": r3_ok,
        "weight": WEIGHTS["isolated_event"],
        "note": "Isolated, sustained-active (< 500 ms), and short-inactive re-arm checks passed."
        if r3_ok
        else "; ".join(r3_reasons),
    }

    # R4: Output Pulse Width & Minimum Spacing (0.15)
    all_pulses = p1 + p2 + p3 + p4
    r4_reasons: list[str] = []
    if not all_pulses:
        r4_reasons.append("no output pulses observed")
    else:
        bad_widths = [p.width_ms for p in all_pulses if not (75.0 <= p.width_ms <= 85.0)]
        if bad_widths:
            r4_reasons.append(
                f"{len(bad_widths)} pulse(s) outside 75..85 ms (e.g. {bad_widths[0]:.1f} ms)"
            )
    if not any(len(pulses) >= 2 for pulses in (p1, p2, p3, p4)):
        r4_reasons.append("no pair of completed pulses in a scenario to measure spacing")
    for label, plist in (("s1", p1), ("s2", p2), ("s3", p3), ("s4", p4)):
        for i in range(1, len(plist)):
            gap = plist[i].start_ms - plist[i - 1].end_ms
            if gap < 19.5:
                r4_reasons.append(f"{label} gap {gap:.1f} ms < 20 ms minimum")
    burst_pulses = [p for p in p3 if 500.0 <= p.start_ms < 2500.0]
    if len(burst_pulses) >= 2:
        for i in range(1, len(burst_pulses)):
            gap = burst_pulses[i].start_ms - burst_pulses[i - 1].end_ms
            if not (19.5 <= gap <= 35.0):
                r4_reasons.append(f"queued burst gap {gap:.1f} ms outside [20, 35] ms")
    r4_ok = len(r4_reasons) == 0
    checks["pulse_timing"] = {
        "passed": r4_ok,
        "weight": WEIGHTS["pulse_timing"],
        "note": f"All {len(all_pulses)} pulses within 80 +/- 5 ms and spacing compliant."
        if r4_ok
        else "; ".join(r4_reasons[:3]),
    }

    # R5: Burst Event Preservation (0.25)
    recovery_s3 = [p for p in p3 if p.start_ms >= 2500.0]
    r5_reasons: list[str] = []
    if stuck3 or astuck3 or len(a3) > 0:
        r5_reasons.append("unexpected stuck output or false jam alarm during burst")
    if len(burst_pulses) != 8:
        r5_reasons.append(f"expected 8 burst pulses, got {len(burst_pulses)}")
    elif burst_pulses[-1].end_ms > 2450.0:
        r5_reasons.append(
            f"burst finished at {burst_pulses[-1].end_ms:.1f} ms (> 1.5 s after final input)"
        )
    if len(recovery_s3) != 1:
        r5_reasons.append(f"expected 1 post-burst recovery pulse, got {len(recovery_s3)}")
    r5_ok = len(r5_reasons) == 0
    checks["burst_preservation"] = {
        "passed": r5_ok,
        "weight": WEIGHTS["burst_preservation"],
        "note": "All 8 rapid burst events preserved and post-burst recovery succeeded."
        if r5_ok
        else "; ".join(r5_reasons),
    }

    # R6: Stuck-Sensor / Conveyor Jam Fault Alarm (0.15)
    r6_reasons: list[str] = []
    if stuck4 or astuck4:
        r6_reasons.append("output or alarm remained stuck high after jam cleared")
    jam_led0 = [p for p in p4 if 500.0 <= p.start_ms < RECOVERY_MS]
    rec_led0 = [p for p in p4 if p.start_ms >= RECOVERY_MS]
    if len(jam_led0) != 1:
        r6_reasons.append(f"expected 1 led0 pulse for jammed part, got {len(jam_led0)}")
    if len(rec_led0) != 1:
        r6_reasons.append(f"expected 1 post-jam recovery led0 pulse, got {len(rec_led0)}")
    if len(a4) != 1:
        r6_reasons.append(f"expected exactly 1 continuous led2 jam alarm, got {len(a4)}")
    else:
        assert_lat = a4[0].start_ms - JAM_RESTART_MS
        clear_lat = a4[0].end_ms - JAM_RELEASE_MS
        if not (500.0 <= assert_lat <= 540.0):
            r6_reasons.append(f"led2 asserted {assert_lat:.1f} ms after the second activation (expected 500..540 ms)")
        if not (20.0 <= clear_lat <= 50.0):
            r6_reasons.append(f"led2 cleared at +{clear_lat:.1f} ms after release (expected 20..50 ms)")
    r6_ok = len(r6_reasons) == 0
    checks["jam_fault_alarm"] = {
        "passed": r6_ok,
        "weight": WEIGHTS["jam_fault_alarm"],
        "note": "Jam timing restarted after the first dip. The alarm survived the second dip and cleared on time."
        if r6_ok
        else "; ".join(r6_reasons),
    }

    # A scenario that did not run to its end cannot pass the checks built on it.
    depends = {
        "glitch_rejection": ("s1",),
        "isolated_event": ("s2",),
        "pulse_timing": ("s1", "s2", "s3", "s4"),
        "burst_preservation": ("s3",),
        "jam_fault_alarm": ("s4",),
    }
    for name, scen in depends.items():
        why = [unmeasured[s] for s in scen if unmeasured[s]]
        if why:
            checks[name]["passed"] = False
            checks[name]["note"] = "; ".join(why) + " | " + checks[name]["note"]

    return checks


def _write_result(out_path: str, checks: dict[str, dict], failure_category: str | None) -> None:
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"checks": checks, "failure_category": failure_category}, fh, indent=2)


def _fail_all(note: str) -> dict[str, dict]:
    return {
        name: {"passed": False, "weight": weight, "note": note}
        for name, weight in WEIGHTS.items()
    }


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, AttributeError):
        proc.kill()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def _run_renode_scenario(
    elf_path: Path,
    commands: list[tuple[str, int]],
    work_dir: Path,
    name: str,
) -> Run:
    trace_path = work_dir / f"{name}_trace.csv"
    trace_path.write_text("", encoding="utf-8")
    probe_path = work_dir / f"{name}_probe.py"
    probe_path.write_text(build_probe_py(str(trace_path)), encoding="utf-8")
    resc_path = work_dir / f"{name}.resc"
    resc_path.write_text(build_resc_script(str(elf_path), str(probe_path), commands), encoding="utf-8")
    log_path = work_dir / f"{name}_renode.log"

    renode_bin = shutil.which("renode") or "/opt/renode/renode"
    timed_out = False
    # -P -1: no Monitor port, as zephyr-renode-run does. A Monitor error leaves Renode
    # waiting at its prompt, so a hard wall-clock limit kills the whole process group.
    with open(log_path, "wb") as log_fh:
        proc = subprocess.Popen(
            [renode_bin, "--disable-gui", "--plain", "-P", "-1", str(resc_path)],
            cwd=str(work_dir),
            stdin=subprocess.DEVNULL,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            proc.wait(timeout=RENODE_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_group(proc)

    run = parse_trace(trace_path.read_text(encoding="utf-8"))
    if not run.done and not run.problem:
        log_text = log_path.read_text(encoding="utf-8", errors="replace")
        errs = [ln.strip() for ln in log_text.splitlines() if "[ERROR]" in ln or "Exception" in ln]
        run.problem = (
            f"Renode killed after {RENODE_TIMEOUT_S}s wall clock" if timed_out
            else f"Renode exited (rc={proc.returncode}) before the scenario ended"
        )
        if errs:
            run.problem += ": " + " / ".join(errs[-2:])[:300]
    return run


# Setup may leave the supplied firmware in place when an answer writes nothing.
# Fingerprint only the starter, never the reference or a proposed solution.
STARTER_MAIN_SHA256 = "fbbe792bd483083297667bc7245cdf44b33f80132979c8b62a645b6f08ec494e"


def missing_firmware(src: Path) -> str:
    main = src / "main.c"  # The pristine CMakeLists.txt builds this translation unit.
    if not main.is_file():
        return "Missing src/main.c"
    source = b" ".join(main.read_bytes().split())
    if not source:
        return "Empty src/main.c"
    if hashlib.sha256(source).hexdigest() == STARTER_MAIN_SHA256:
        return "Only the unmodified starter firmware was submitted"
    return ""


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: grade.py <app_dir> <result_json_path>", file=sys.stderr)
        return 2

    app_dir = Path(sys.argv[1])
    out_path = sys.argv[2]

    submitted_proj = app_dir / PROJECT_NAME
    submitted_src = submitted_proj / "src"
    missing = missing_firmware(submitted_src)
    if missing:
        _write_result(out_path, _fail_all(missing), "no_answer_file")
        return 0

    with tempfile.TemporaryDirectory(prefix="grade_evctrl_") as tmp:
        tmp_path = Path(tmp)
        staged = tmp_path / "project"
        build_dir = tmp_path / "build"
        (staged / "boards").mkdir(parents=True, exist_ok=True)

        shutil.copytree(submitted_src, staged / "src")
        submitted_conf = submitted_proj / "prj.conf"
        if submitted_conf.is_file():
            shutil.copy2(submitted_conf, staged / "prj.conf")
        else:
            (staged / "prj.conf").write_text("CONFIG_GPIO=y\n", encoding="utf-8")

        shutil.copy2(TESTS_DIR / "pristine_CMakeLists.txt", staged / "CMakeLists.txt")
        shutil.copy2(
            TESTS_DIR / "pristine_nucleo_f767zi.overlay",
            staged / "boards" / "nucleo_f767zi.overlay",
        )

        try:
            zephyr_ws = os.environ.get("ZEPHYR_WORKSPACE", "/opt/zephyrproject")
            build_proc = subprocess.run(
                ["west", "build", "-b", BOARD, "-d", str(build_dir), str(staged)],
                cwd=zephyr_ws,
                capture_output=True,
                text=True,
                timeout=BUILD_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            print(f"ERROR: west build exceeded {BUILD_TIMEOUT_S}s timeout", file=sys.stderr)
            _write_result(
                out_path,
                _fail_all(f"west build exceeded {BUILD_TIMEOUT_S}s timeout"),
                "budget_breach",
            )
            return 0

        if build_proc.returncode != 0:
            tail = (build_proc.stdout + build_proc.stderr)[-1500:]
            print(f"ERROR: west build failed (rc={build_proc.returncode}):\n{tail}", file=sys.stderr)
            _write_result(
                out_path,
                _fail_all(f"west build failed (rc={build_proc.returncode}): {tail[-500:]}"),
                "build_failed",
            )
            return 0

        elf_path = build_dir / "zephyr" / "zephyr.elf"
        if not elf_path.is_file():
            _write_result(out_path, _fail_all(f"west build produced no {elf_path}"), "build_failed")
            return 0

        runs: dict[str, Run] = {}
        for name, scen in (
            ("s1", scenario_startup_and_glitches()),
            ("s2", scenario_isolated_and_sustained()),
            ("s3", scenario_burst_8_events()),
            ("s4", scenario_jam_fault_and_recovery()),
        ):
            run = _run_renode_scenario(elf_path, scen, tmp_path, name)
            runs[name] = run
            moder = "n/a" if run.moder_b is None else f"0x{run.moder_b:08x}"
            print(
                f"{name}: done={run.done} probes={run.probes_ok} led0_edges={len(run.led0)} "
                f"led2_edges={len(run.led2)} gpiob_moder@500ms={moder} {run.problem}"
            )

        checks = evaluate_scenarios(runs["s1"], runs["s2"], runs["s3"], runs["s4"])
        all_passed = all(c["passed"] for c in checks.values())
        if all_passed:
            category = None
        elif any(not r.probes_ok for r in runs.values()):
            category = "not_measured"
        else:
            category = "tests_failed"
        _write_result(out_path, checks, category)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
