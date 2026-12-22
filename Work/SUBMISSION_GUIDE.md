# Hashlist / DOP Submission Guide

## Resolve the runtime user before Run

The [builder guide](https://dop.hashlist.com/docs/using-dop/builder.html) says a pre-created sandbox is read-only. The builder generates the [task manifest](https://dop.hashlist.com/docs/writing-tasks/by-hand.html). The local `Work/task.json` mirrors the shared draft with `agent_user` added. It does not update the hosted draft. Do not upload it as a handout.

Follow the warning link to Files and check for a manifest editor or user control. If available, set it to `engineer`, save, and check the generated manifest. Preserve any other live fields, including scored criteria. If the builder exposes Model hooks, paste `Work/hooks/setup.sh` into the setup hook. The hook assigns project permissions. It cannot select the user for the later agent process.

If the control is unavailable and the draft still runs as root, keep this review item open. Verify checks the references and cannot establish the agent identity. If a contact channel becomes available, include the task ID with this request.

> My Zephyr/Renode task was returned because the agent ran as root. The pre-created Sandbox limits screen is read-only. Please confirm or set `agent_user` to `engineer` in the generated task.json and confirm that hooks/setup.sh runs before the agent with permission to create and assign /app/event_controller. If I can edit those settings, where are they in this builder?

If a model sandbox terminal is available, run these checks there after setup. A verifier shell can run under a different user.

```bash
set -eu
test "$(id -un)" = engineer
cd /app/event_controller
test -w . && test -w src && test -w src/main.c && test -w prj.conf || exit 1
for handout in requirements.txt bench_logs.txt; do
    path=/app/data/task/$handout
    if [ ! -f "$path" ]; then path=/app/files/$handout; fi
    test -r "$path"
    test ! -w "$path"
done
test ! -w /app/files
test -e /app/files/event_controller.zip || test -d /app/files/event_controller
test -z "$(find /app/files -writable -print -quit)"
echo "Agent and handout checks passed"
```

## Step 1 — Prompt Screen (Section 3)
- **Task title:** `Reliable Production Event Signal Controller`
- **Context (`agent/CONTEXT.md`):** Upload `Work/agent/CONTEXT.md`
- **Prompt (`agent/PROMPT.md`):** Upload `Work/agent/PROMPT.md`. Preserve any [existing DOP canary comments](https://dop.hashlist.com/docs/writing-tasks/prompt-and-files.html) at the top of the platform prompt.

## Step 2 — Handouts & Setup Hook (Section 4.1)
- **Add these files in Section 4.1 under `task/`.** The builder places the ZIP or its expanded contents under `/app/files/` and text under `/app/data/task/`.
  - `Work/files/event_controller.zip`
  - `Work/files/requirements.txt`
  - `Work/files/bench_logs.txt`
- **Upload to `hooks/`:**
  - `Work/hooks/setup.sh`

## Step 3 — Correct Answer & Common Mistakes (Section 5)
- **Artifact path:** `/app/event_controller/` *(keep the trailing slash)*
- **Reference solution (`references/gold.py`):** Upload `Work/references/gold.py`
- **Common mistakes:**
  - `naive_a`: Upload `Work/references/naive_a.py` (expected: `0.80`, fails only `part_matching`)
  - `naive_b`: Upload `Work/references/naive_b.py` (expected: `0.60`, fails `request_expiry` and `part_matching`)
  - `naive_c`: Upload `Work/references/naive_c.py` (expected: `0.40`, fails `plc_interlock`, `request_expiry` and `part_matching`)
- **Notes (`references/steps.md`):** Upload `Work/references/steps.md`

## Step 4 — Verifier (`verifier/` — flat filenames, no subfolders)
Upload all four files into `verifier/` (replace any older copies, especially `grade.py`):
1. `Work/verifier/report.py`
2. `Work/verifier/grade.py`
3. `Work/verifier/pristine_CMakeLists.txt`
4. `Work/verifier/pristine_nucleo_f767zi.overlay`

Do not upload `verifier/__pycache__/` or `verifier/grade.zip` (the zip is just a bundle of the same four files).

If your draft already has both photoeyes and nine checks, replace naive_b.py, naive_c.py, steps.md and grade.py. Update the common mistake selections below. For an older draft, also replace the context, prompt, requirements, gold and naive_a. The starter ZIP, setup hook, bench logs, pristine files and grader kit report are unchanged.

If the builder asks for [scored steps](https://dop.hashlist.com/docs/writing-tasks/golden-set.html), use these nine check names and the equivalent 20-point split.

| Check | Points | Common mistake |
|---|---:|---|
| build_and_init | 1 | |
| glitch_rejection | 1 | |
| isolated_event | 1 | |
| pulse_timing | 1 | |
| burst_preservation | 2 | |
| jam_fault_alarm | 2 | |
| plc_interlock | 4 | naive_c |
| request_expiry | 4 | naive_b, naive_c |
| part_matching | 4 | naive_a, naive_b, naive_c |

## Step 5 — Click **Verify** & Submit
1. Click **Verify** in Hashlist.
2. Confirm `SOUND`:
   - `gold.py` = **1.00**
   - `naive_a.py` = **0.80** (`part_matching` failed)
   - `naive_b.py` = **0.60** (`request_expiry` and `part_matching` failed)
   - `naive_c.py` = **0.40** (`plc_interlock`, `request_expiry` and `part_matching` failed)
   - Empty answer = **0.00**
3. Check the current acceptance criteria on the live brief. Once the runtime user and setup are confirmed, press **Run** to resubmit. [Review and acceptance](https://dop.hashlist.com/docs/writing-tasks/review.html) explains the later model runs and reviewer checks.
