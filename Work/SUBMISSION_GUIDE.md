# Hashlist / DOP Submission Guide

Follow these exact steps in the Hashlist web builder (`Zephyr 4.4.2 on Renode`).

## Step 1 — Prompt Screen (Section 3)
- **Task title:** `Reliable Production Event Signal Controller`
- **Context (`agent/CONTEXT.md`):** Upload `Work/agent/CONTEXT.md`
- **Prompt (`agent/PROMPT.md`):** Upload `Work/agent/PROMPT.md`

## Step 2 — Handouts & Setup Hook (Section 4.1)
- **Upload to `files/` (arrives in `/app/files/`):**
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

Also re-upload the files changed in the Renode fix: `agent/CONTEXT.md`, `agent/PROMPT.md`,
`files/requirements.txt`, `files/bench_logs.txt`, `references/steps.md`.

## Step 5 — Click **Verify** & Submit
1. Click **Verify** in Hashlist.
2. Confirm `SOUND`:
   - `gold.py` = **1.00**
   - `naive_a.py` = **0.80** (`glitch_rejection` failed)
   - `naive_b.py` = **0.75** (`burst_preservation` failed)
   - `naive_c.py` = **0.85** (`jam_fault_alarm` failed)
3. Submit the task.
