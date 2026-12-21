Grader kit for "Firmware on simulated boards: Zephyr RTOS on Renode" tasks
==========================================================================

Every task on this brief is graded inside the locked `Zephyr 4.4.2 on Renode`
grader box (`b00d2a07`): Zephyr 4.4.2, Zephyr SDK 1.0.1, `west`, Renode 1.17.0,
and `pytest 9.1.1`, 2 vCPU, 4 GiB RAM, 8 GiB disk, internet off, `timeout_s = 900`.

All files uploaded in the DOP web builder `verifier/` panel land flat in `/tests/`.
Never use subdirectories under `verifier/` (the web uploader flattens filenames).

1. Files to upload into `verifier/` (flat filenames)
----------------------------------------------------
Option A (recommended custom grader):
  report.py         Copy from `environment/grader_kit/report.py`. Exports Zephyr and
                    Renode environment defaults (`/opt/venv/bin`, `ZEPHYR_BASE`,
                    `ZEPHYR_WORKSPACE`, `ZEPHYR_SDK_INSTALL_DIR`,
                    `ZEPHYR_TOOLCHAIN_VARIANT`, `RENODE_ROOT`), runs `/tests/grade.py`
                    (or `/tests/test_outputs.py`), and writes `/out/reward.json` using
                    only DOP-whitelisted failure categories.
  grade.py          Stages only the allowed model files (for example `src/` and
                    `prj.conf`) alongside your pristine build files (`CMakeLists.txt`,
                    overlays, board configs) from `/tests/`, runs `west build` with an
                    explicit timeout, executes hidden Renode scenarios with per-run
                    wall-clock timeouts, and writes `result.json` to `argv[2]`:
                    `{"checks": {"check_name": {"passed": true/false, "weight": 1.0, "note": "..."}}, "failure_category": "..."}`
  pristine_*.txt    Any pristine `CMakeLists.txt`, overlays, or Renode `.resc`/`.cs`
                    files uploaded flat in `verifier/` (for example `pristine_CMakeLists.txt`).

Option B (pytest suite):
  report.py         Copy from `environment/grader_kit/report.py` (or rely on scaffold `report.py`).
  test_outputs.py   Pytest checks that run `west build` and Renode scenarios with
                    explicit subprocess timeouts.

2. Model artifact contract and build hygiene
--------------------------------------------
- Add `/app/<project>/` (with a trailing slash) on the Correct answer screen.
- Keep handed-in project artifacts under 50 MB by building into `build/` at the
  project root or outside `/app/<project>/`.
- Always copy only the editable source files from `/app/<project>/` into a clean temp
  project directory alongside pristine `CMakeLists.txt` and overlays from `/tests/`.
- Always pass an explicit `timeout` to both `west build` and every Renode run so
  hung firmware fails cleanly inside the 900 s container limit.

3. Whitelisted `failure_category` values (`dop/taxonomy.py`)
------------------------------------------------------------
Any other string causes a DOP HarnessError. Use ONLY:
  `None` (when `strict_pass` is true), `no_answer_file`, `tampering`, `not_measured`,
  `build_failed`, `tests_failed`, `wrong_answer`, `budget_breach`.
