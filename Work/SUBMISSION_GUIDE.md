# Hashlist / DOP Submission Guide

## Resolve the runtime user before Run

The [builder guide](https://dop.hashlist.com/docs/using-dop/builder.html) says a pre-created sandbox is read-only. The builder generates the [task manifest](https://dop.hashlist.com/docs/writing-tasks/by-hand.html). The local `Work/task.json` mirrors the shared draft with `agent_user` added. It does not update the hosted draft. Do not upload it as a handout.

Look in Brief for an agent user control. If available, set it to `engineer`, save, and check the generated manifest. Preserve any other live fields, including scored criteria. If the builder exposes Model hooks, paste `Work/hooks/setup.sh` into the setup hook. The hook assigns project permissions. It cannot select the user for the later agent process.

If the control is unavailable and the draft still lacks the field, keep this review item open. Verify checks the references and cannot establish the agent identity. If a contact channel becomes available, include the task ID with this request.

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
  - `naive_a`: Upload `Work/references/naive_a.py` (expected: `0.80`, fails only `glitch_rejection`)
  - `naive_b`: Upload `Work/references/naive_b.py` (expected: `0.75`, fails only `burst_preservation`)
  - `naive_c`: Upload `Work/references/naive_c.py` (expected: `0.85`, fails only `jam_fault_alarm`)
- **Notes (`references/steps.md`):** Upload `Work/references/steps.md`

## Step 4 — Verifier (`verifier/` — flat filenames, no subfolders)
Upload all four files into `verifier/` (replace any older copies, especially `grade.py`):
1. `Work/verifier/report.py`
2. `Work/verifier/grade.py`
3. `Work/verifier/pristine_CMakeLists.txt`
4. `Work/verifier/pristine_nucleo_f767zi.overlay`

Do not upload `verifier/__pycache__/` or `verifier/grade.zip` (the zip is just a bundle of the same four files).

For an existing task, replace the context, prompt, requirements, setup hook, gold, naive_a, naive_b, steps and grade.py together. The starter ZIP, bench logs, naive_c, pristine files and grader kit report are unchanged.

If the builder asks for [scored steps](https://dop.hashlist.com/docs/writing-tasks/golden-set.html), use the existing check names and the equivalent 20-point split.

| Check | Points | Common mistake |
|---|---:|---|
| build_and_init | 2 | |
| glitch_rejection | 4 | naive_a |
| isolated_event | 3 | |
| pulse_timing | 3 | |
| burst_preservation | 5 | naive_b |
| jam_fault_alarm | 3 | naive_c |

## Step 5 — Click **Verify** & Submit
1. Click **Verify** in Hashlist.
2. Confirm `SOUND`:
   - `gold.py` = **1.00**
   - `naive_a.py` = **0.80** (`glitch_rejection` failed)
   - `naive_b.py` = **0.75** (`burst_preservation` failed)
   - `naive_c.py` = **0.85** (`jam_fault_alarm` failed)
   - Empty answer = **0.00**
3. Check the current acceptance criteria on the live brief. Once the runtime user and setup are confirmed, press **Run** to resubmit. [Review and acceptance](https://dop.hashlist.com/docs/writing-tasks/review.html) explains the later model runs and reviewer checks.
