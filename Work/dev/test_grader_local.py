#!/usr/bin/env python3
"""Local verification suite for the upgraded Event Signal Controller Hashlist task."""
from __future__ import annotations

import json
import os
import functools
import runpy
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

WORK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORK / "verifier"))
import grade  # noqa: E402


# Host-only harness. Use the reference callbacks directly, with fake GPIO and time.
HARNESS = r'''
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
struct k_timer;
struct device;
struct gpio_dt_spec { int id; };
#define GPIO_DT_SPEC_GET(name, prop) {name}
#define DT_ALIAS(x) x
#define sw0 13
#define led0 0
#define led2 2
#define DEVICE_DT_GET(x) NULL
#define ARG_UNUSED(x) (void)(x)
static int part_in, busy_in, exit_in, ms;
static int gpio_pin_get_raw(const struct device *dev, int pin);
#define gpio_pin_get_dt(spec) ((void)(spec), part_in)
#define gpio_pin_set_dt(spec, value) printf("%d %d %d\n", ms, (spec)->id, value)
'''

DRIVER = r'''
static int gpio_pin_get_raw(const struct device *dev, int pin) {
    (void)dev;
    return pin == 6 ? busy_in : pin == 7 ? exit_in : -1;
}
int main(void) {
    int duration;
    while (scanf("%d%d%d%d", &part_in, &busy_in, &exit_in, &duration) == 4) {
        for (int i=0; i<duration; i++, ms++)
            if (ms && ms % SAMPLE_MS == 0) tick_cb(NULL);
    }
    return 0;
}
'''

build = tempfile.TemporaryDirectory()


@functools.lru_cache(None)
def host_binary(mode):
    code = runpy.run_path(str(WORK / "references" / f"{mode}.py"))["MAIN_C"]
    body = code[code.index("#define SAMPLE_MS"):code.index("K_TIMER_DEFINE")]
    exe = Path(build.name) / (mode + ".exe")
    subprocess.run(["gcc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", str(exe)],
                   input=HARNESS + body + DRIVER, text=True, check=True)
    return exe


def simulate_firmware(mode, commands):
    part = busy = discharge = 0
    intervals = []
    for action, arg in commands:
        if action == "busy":
            busy = arg
        elif action == "exit":
            discharge = arg
        elif action == "run":
            intervals.append(f"{part} {busy} {discharge} {arg}")
        else:
            part = int(action == "press")
    result = subprocess.run([str(host_binary(mode))], input="\n".join(intervals),
                            capture_output=True, text=True, check=True, timeout=5)
    edges = {0: [], 2: []}
    for line in result.stdout.splitlines():
        ms, pin, state = map(int, line.split())
        edges[pin].append((ms, state))
    return edges[0], edges[2]


def score_checks(checks: dict[str, dict]) -> tuple[float, list[str]]:
    total_w = sum(c["weight"] for c in checks.values())
    earned_w = sum(c["weight"] for c in checks.values() if c["passed"])
    failed = [k for k, c in checks.items() if not c["passed"]]
    return round(earned_w / total_w, 4), failed


def test_offline_platform():
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, RENODE_ROOT=tmp):
        root = Path(tmp)
        cpu = root / "platforms/cpus/stm32f777.repl"
        board = root / "platforms/boards/nucleo_f767zi.repl"
        cpu.parent.mkdir(parents=True)
        board.parent.mkdir(parents=True)
        wiring = 'using "platforms/cpus/stm32f777.repl"\nGreenLED: Miscellaneous.LED @ gpioPortB 0\n'
        board.write_text(wiring)
        model = "cpu:\n    init:\n        KeepThisCommand\n"
        remote = ("sysbus:\n    init:\n        ApplySVD "
                  "@https://dl.antmicro.com/projects/renode/svd/STM32F7x6.svd.gz")
        for suffix in (remote, remote + "\n", ""):
            cpu.write_text(model + suffix)
            result = grade.prepare_offline_platform(root)
            local_cpu = root / "offline-stm32f777.repl"
            assert local_cpu.read_text() == model
            assert result.read_text() == wiring.replace("platforms/cpus/stm32f777.repl",
                                                       local_cpu.resolve().as_posix())
            assert cpu.read_text() == model + suffix and board.read_text() == wiring
            script = grade.build_resc_script("test.elf", "probe.py", [], result)
            assert f"machine LoadPlatformDescription @{result.as_posix()}" in script
        cpu.write_text(model + remote.replace("STM32F7x6", "unknown"))
        try:
            grade.prepare_offline_platform(root)
        except ValueError:
            pass
        else:
            raise AssertionError("unexpected network dependency was accepted")
    print("[PASS] Offline platform, original files preserved, unexpected remote loads rejected")


def main() -> int:
    test_offline_platform()
    kit_report = (WORK / "environment" / "grader_kit" / "report.py").read_bytes()
    ver_report = (WORK / "verifier" / "report.py").read_bytes()
    assert kit_report == ver_report
    print("[PASS] verifier/report.py matches grader_kit/report.py byte-for-byte")

    zip_path = WORK / "files" / "event_controller.zip"
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
    expected = {
        "event_controller/CMakeLists.txt",
        "event_controller/prj.conf",
        "event_controller/boards/nucleo_f767zi.overlay",
        "event_controller/src/main.c",
    }
    assert expected.issubset(names)
    print(f"[PASS] event_controller.zip valid ({zip_path.stat().st_size} bytes)")

    with tempfile.TemporaryDirectory() as tmp:
        for script in ("gold.py", "naive_a.py", "naive_b.py", "naive_c.py"):
            env = dict(os.environ, EVENT_CONTROLLER_DIR=str(Path(tmp) / script[:-3]))
            subprocess.run(
                [sys.executable, str(WORK / "references" / script)],
                env=env,
                check=True,
                capture_output=True,
            )
            out_c = Path(tmp) / script[:-3] / "src" / "main.c"
            assert out_c.is_file() and out_c.stat().st_size > 500
    print("[PASS] gold.py, naive_a.py, naive_b.py, naive_c.py generate valid C files")

    s1 = grade.scenario_startup_and_glitches()
    s2 = grade.scenario_isolated_and_sustained()
    s3 = grade.scenario_burst_8_events()
    s4 = grade.scenario_jam_fault_and_recovery()
    s5 = grade.scenario_plc_interlock()
    s6 = grade.scenario_request_expiry()
    s7 = grade.scenario_matching()

    def as_run(mode: str, cmds: list[tuple[str, int]]) -> "grade.Run":
        if mode == "empty":  # firmware that never touches GPIOB
            return grade.Run(moder_b=0x0, probes_ok=True, done=True)
        led0, led2 = simulate_firmware(mode, cmds)
        # PB0 and PB14 in general-purpose output mode, as Renode reads them
        return grade.Run(led0=led0, led2=led2, moder_b=0x10000001, probes_ok=True, done=True)

    plc = [as_run("gold", cmds) for cmds in (s5, s6, s7)]
    baseline = [as_run("gold", scenario) for scenario in (s1, s2, s3)]

    def jam_passes(on: int, off: int, *, extra_part=False, drop_alarm=False) -> bool:
        run = as_run("gold", s4)
        # Second activation at 810 ms, final release at 1610 ms.
        run.led2 = [(810 + on, 1), (1610 + off, 0)]
        if drop_alarm:
            run.led2[1:1] = [(1460, 0), (1470, 1)]
        if extra_part:
            run.led0[2:2] = [(830, 1), (910, 0)]
        return grade.evaluate_scenarios(*baseline, run, *plc)["jam_fault_alarm"]["passed"]

    assert jam_passes(500, 20) and jam_passes(540, 50)
    assert not jam_passes(200, 20)  # Old counter retained 300 ms of activity.
    assert not jam_passes(499, 20) and not jam_passes(541, 20)
    assert not jam_passes(500, 19) and not jam_passes(500, 51)
    assert not jam_passes(500, 20, extra_part=True)
    assert not jam_passes(500, 20, drop_alarm=True)
    print("[PASS] Jam timing boundaries, pre-alarm interruption and post-alarm dip")

    assert abs(sum(grade.WEIGHTS.values()) - 1) < 1e-8
    for cmds in (s5, s6, s7):
        script = grade.build_resc_script("test.elf", "probe.py", cmds, Path("offline.repl"))
        assert "sysbus.gpioPortC OnGPIO 6 true" in script
        assert "sysbus.gpioPortC OnGPIO 6 false" in script
        assert "sysbus.gpioPortC OnGPIO 7 true" in script
        assert "sysbus.gpioPortC OnGPIO 7 false" in script
        assert script.count("snap_inputs") == sum(action in ("busy","exit") for action, _ in cmds)
    assert grade.parse_trace("inputs,1\ninputs,0").input_levels == [1, 0]
    assert grade.BUILD_TIMEOUT_S + 7 * grade.RENODE_TIMEOUT_S < 840

    for delay in (-80, 60, 80, 100, 220, 240):
        run = as_run("gold", grade.belt_run(1400, [(600, 30)], [(600 + delay, 30)]))
        assert bool(run.led0) == (80 <= delay <= 220), (delay, run)
    for widths in [(12, 40), (40, 12), (24, 24)]:
        run = as_run("gold", grade.belt_run(1400, [(600, widths[0])], [(710, widths[1])]))
        assert bool(run.led0) == (min(widths) >= 20), run
    # No exit ever reaches the downstream eye. The jam must still be reported.
    jam = as_run("gold", grade.belt_run(1500, [(500, 650)], []))
    assert jam.led0 == [] and jam.led2 == [(1000, 1), (1170, 0)]
    for release in (1160, 1170):
        run = as_run("gold", grade.belt_run(1500, [(500, 30)], [(600, 30)], [(500, release-500)]))
        assert bool(run.led0) == (release == 1160)
    print("[PASS] Reverse travel, both sensor filters, transit limits, jam without exit and cutoff")

    def check_shift(index, pair, start, expected):
        run = as_run("gold", (s5, s6, s7)[index])
        run.led0[2*pair:2*pair+2] = [(start, 1), (start+80, 0)]
        changed = plc.copy()
        changed[index] = run
        check = ("plc_interlock", "request_expiry", "part_matching")[index]
        assert grade.evaluate_scenarios(*baseline, as_run("gold", s4), *changed)[check]["passed"] == expected

    check_shift(0, 1, 939, False)
    check_shift(0, 5, 2415, True)
    check_shift(0, 5, 2416, False)
    check_shift(0, 6, 2500, False)
    check_shift(1, 0, 1359, False)
    check_shift(1, 3, 2640, False)
    check_shift(1, 4, 3649, False)
    check_shift(1, 4, 3665, True)
    check_shift(1, 5, 3910, False)
    check_shift(1, 5, 3949, False)
    check_shift(1, 5, 3966, False)
    check_shift(1, 6, 4050, True)
    check_shift(1, 6, 4066, False)
    check_shift(2, 0, 709, False)
    check_shift(2, 4, 2866, False)
    bad = grade.Run(done=True, problem="PC6 readback mismatch")
    failed = grade.evaluate_scenarios(*baseline, as_run("gold", s4), bad, *plc[1:])
    assert score_checks(failed) == (0.80, ["plc_interlock"])
    assert "not measured" in failed["plc_interlock"]["note"]
    print("[PASS] PLC release windows, repeated BUSY, expired backlog and missing probes")
    every = list(grade.WEIGHTS)
    for mode, exp_score, exp_failed in (
        ("gold", 1.00, []),
        ("naive_a", 0.80, ["part_matching"]),
        ("naive_b", 0.60, ["request_expiry", "part_matching"]),
        ("naive_c", 0.40, ["plc_interlock", "request_expiry", "part_matching"]),
        ("empty", 0.00, every),
    ):
        checks = grade.evaluate_scenarios(
            as_run(mode, s1),
            as_run(mode, s2),
            as_run(mode, s3),
            as_run(mode, s4),
            as_run(mode, s5),
            as_run(mode, s6),
            as_run(mode, s7),
        )
        score, failed = score_checks(checks)
        assert score == exp_score and failed == exp_failed, (
            f"{mode}: got score={score}, failed={failed}; expected {exp_score}, {exp_failed}\n{checks}"
        )
        print(f"[PASS] Simulated {mode:7s}: score={score:.2f}, failed={failed}")

    silent = grade.Run(moder_b=0x10000001, probes_ok=True, done=True)
    assert score_checks(grade.evaluate_scenarios(*([silent] * 7))) == (0.0, every)
    single = grade.Run(led0=[(520., 1), (600., 0)], moder_b=0x10000001, probes_ok=True, done=True)
    assert not grade.evaluate_scenarios(*([single] * 7))["pulse_timing"]["passed"]
    print("[PASS] Configured but silent outputs and unmeasurable pulse spacing")

    with tempfile.TemporaryDirectory() as tmp:
        reward_out = Path(tmp) / "reward.json"
        env = dict(
            os.environ,
            TESTS_DIR=str(WORK / "verifier"),
            APP_DIR=str(Path(tmp) / "empty_app"),
            REWARD_OUT=str(reward_out),
        )
        def check_no_answer(case: str) -> None:
            reward_out.unlink(missing_ok=True)
            subprocess.run(
                [sys.executable, str(WORK / "verifier" / "report.py")],
                env=env,
                check=True,
            )
            payload = json.loads(reward_out.read_text(encoding="utf-8"))
            assert payload["reward"] == 0.0 and not payload["strict_pass"], payload
            assert payload["failure_category"] == "no_answer_file", payload
            assert set(payload["info"]["failed"]) == set(every), payload
            print(f"[PASS] report.py + grade.py: {case} scores 0.00, all checks fail")

        check_no_answer("missing project")
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(env["APP_DIR"])
        project = Path(env["APP_DIR"]) / "event_controller"
        check_no_answer("unchanged setup project")
        for file in project.rglob("*"):
            if file.is_file():
                file.write_bytes(b"")
        check_no_answer("all artifact files emptied")
        (project / "src" / "main.c").write_bytes(b"  \r\n")
        check_no_answer("whitespace-only firmware")
        for script in ("gold", "naive_a", "naive_b", "naive_c"):
            code = runpy.run_path(str(WORK / "references" / f"{script}.py"))["MAIN_C"]
            (project / "src" / "main.c").write_text(code, encoding="utf-8")
            assert not grade.missing_firmware(project / "src")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
