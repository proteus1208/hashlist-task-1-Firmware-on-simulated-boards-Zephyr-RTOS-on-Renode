#!/usr/bin/env python3
"""Local verification suite for the upgraded Event Signal Controller Hashlist task."""
from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

WORK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORK / "verifier"))
import grade  # noqa: E402


def simulate_firmware(
    mode: str, commands: list[tuple[str, int]]
) -> tuple[list[tuple[float, int]], list[tuple[float, int]]]:
    """Discrete 1 ms virtual-time simulator of the C firmware state machines."""
    waveform: list[int] = []
    pin_in = 0
    for action, arg in commands:
        if action == "press":
            pin_in = 1
        elif action == "release":
            pin_in = 0
        elif action == "run":
            waveform.extend([pin_in] * arg)

    led0_edges: list[tuple[float, int]] = []
    led2_edges: list[tuple[float, int]] = []
    led0_state = 0
    led2_state = 0

    def set_led0(t_ms: int, val: int) -> None:
        nonlocal led0_state
        if val != led0_state:
            led0_state = val
            led0_edges.append((float(t_ms), val))

    def set_led2(t_ms: int, val: int) -> None:
        nonlocal led2_state
        if val != led2_state:
            led2_state = val
            led2_edges.append((float(t_ms), val))

    sem = 0
    sem_max = 1 if mode == "naive_b" else 32
    db_state = "IDLE"
    active_cnt = 0
    inactive_cnt = 0
    delay_cnt = 0
    jam_asserted = False
    has_jam = mode != "naive_c"

    out_phase = "WAIT"
    out_rem = 0

    for t_ms, val in enumerate(waveform):
        if t_ms > 0 and t_ms % 2 == 0:
            if mode in ("gold", "naive_b", "naive_c"):
                if db_state == "IDLE":
                    if val > 0:
                        active_cnt += 1
                        if active_cnt >= 11:
                            inactive_cnt = 0
                            db_state = "WAIT_INACTIVE"
                            sem = min(sem + 1, sem_max)
                    else:
                        active_cnt = 0
                else:
                    if val > 0:
                        inactive_cnt = 0
                        if has_jam and active_cnt < 251:
                            active_cnt += 1
                            if active_cnt >= 251 and not jam_asserted:
                                jam_asserted = True
                                set_led2(t_ms, 1)
                    else:
                        if not jam_asserted:
                            active_cnt = 0
                        inactive_cnt += 1
                        if inactive_cnt >= 11:
                            inactive_cnt = 0
                            active_cnt = 0
                            if jam_asserted:
                                jam_asserted = False
                                set_led2(t_ms, 0)
                            db_state = "IDLE"
            elif mode == "naive_a":
                if db_state == "IDLE":
                    if val > 0:
                        delay_cnt = 1
                        active_cnt = 1
                        db_state = "QUALIFYING_BLIND"
                elif db_state == "QUALIFYING_BLIND":
                    delay_cnt += 1
                    active_cnt = active_cnt + 1 if val > 0 else 0
                    if delay_cnt >= 11:
                        delay_cnt = 0
                        inactive_cnt = 0
                        db_state = "WAIT_INACTIVE"
                        sem = min(sem + 1, sem_max)
                else:
                    if val > 0:
                        inactive_cnt = 0
                        if active_cnt < 251:
                            active_cnt += 1
                            if active_cnt >= 251 and not jam_asserted:
                                jam_asserted = True
                                set_led2(t_ms, 1)
                    else:
                        if not jam_asserted:
                            active_cnt = 0
                        inactive_cnt += 1
                        if inactive_cnt >= 11:
                            inactive_cnt = 0
                            active_cnt = 0
                            if jam_asserted:
                                jam_asserted = False
                                set_led2(t_ms, 0)
                            db_state = "IDLE"

        if out_phase == "WAIT":
            if sem > 0:
                sem -= 1
                set_led0(t_ms, 1)
                out_phase = "HIGH"
                out_rem = 80
        elif out_phase == "HIGH":
            out_rem -= 1
            if out_rem <= 0:
                set_led0(t_ms, 0)
                out_phase = "LOW"
                out_rem = 20
        elif out_phase == "LOW":
            out_rem -= 1
            if out_rem <= 0:
                if sem > 0:
                    sem -= 1
                    set_led0(t_ms, 1)
                    out_phase = "HIGH"
                    out_rem = 80
                else:
                    out_phase = "WAIT"

    return led0_edges, led2_edges


def score_checks(checks: dict[str, dict]) -> tuple[float, list[str]]:
    total_w = sum(c["weight"] for c in checks.values())
    earned_w = sum(c["weight"] for c in checks.values() if c["passed"])
    failed = [k for k, c in checks.items() if not c["passed"]]
    return round(earned_w / total_w, 4), failed


def main() -> int:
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

    def as_run(mode: str, cmds: list[tuple[str, int]]) -> "grade.Run":
        if mode == "empty":  # firmware that never touches GPIOB
            return grade.Run(moder_b=0x0, probes_ok=True, done=True)
        led0, led2 = simulate_firmware(mode, cmds)
        # PB0 and PB14 in general-purpose output mode, as Renode reads them
        return grade.Run(led0=led0, led2=led2, moder_b=0x10000001, probes_ok=True, done=True)

    baseline = [as_run("gold", scenario) for scenario in (s1, s2, s3)]

    def jam_passes(on: int, off: int, *, extra_part=False, drop_alarm=False) -> bool:
        run = as_run("gold", s4)
        # Second activation at 810 ms, final release at 1610 ms.
        run.led2 = [(810 + on, 1), (1610 + off, 0)]
        if drop_alarm:
            run.led2[1:1] = [(1460, 0), (1470, 1)]
        if extra_part:
            run.led0[2:2] = [(830, 1), (910, 0)]
        return grade.evaluate_scenarios(*baseline, run)["jam_fault_alarm"]["passed"]

    assert jam_passes(500, 20) and jam_passes(540, 50)
    assert not jam_passes(200, 20)  # Old counter retained 300 ms of activity.
    assert not jam_passes(499, 20) and not jam_passes(541, 20)
    assert not jam_passes(500, 19) and not jam_passes(500, 51)
    assert not jam_passes(500, 20, extra_part=True)
    assert not jam_passes(500, 20, drop_alarm=True)
    print("[PASS] Jam timing boundaries, pre-alarm interruption and post-alarm dip")

    every = list(grade.WEIGHTS)
    for mode, exp_score, exp_failed in (
        ("gold", 1.00, []),
        ("naive_a", 0.80, ["glitch_rejection"]),
        ("naive_b", 0.75, ["burst_preservation"]),
        ("naive_c", 0.85, ["jam_fault_alarm"]),
        ("empty", 0.00, every),
    ):
        checks = grade.evaluate_scenarios(
            as_run(mode, s1),
            as_run(mode, s2),
            as_run(mode, s3),
            as_run(mode, s4),
        )
        score, failed = score_checks(checks)
        assert score == exp_score and failed == exp_failed, (
            f"{mode}: got score={score}, failed={failed}; expected {exp_score}, {exp_failed}\n{checks}"
        )
        print(f"[PASS] Simulated {mode:7s}: score={score:.2f}, failed={failed}")

    silent = grade.Run(moder_b=0x10000001, probes_ok=True, done=True)
    assert score_checks(grade.evaluate_scenarios(*([silent] * 4))) == (0.0, every)
    single = grade.Run(led0=[(520., 1), (600., 0)], moder_b=0x10000001, probes_ok=True, done=True)
    assert not grade.evaluate_scenarios(*([single] * 4))["pulse_timing"]["passed"]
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
