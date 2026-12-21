Idea: qualify sw0 by sampling that it stayed active for the whole 20 ms (not just that it was active once), and decouple that from a pulse generator fed by a counting queue, so glitches, 8-event bursts and a jammed part each come out with exactly the right number of led0 pulses and led2 alarms.

Requirements table (scores measured with verifier/grade.py on Renode 1.17, Zephyr 4.4.2):

| Requirement | Check (weight) | Wrong answer that breaks only it | Score |
|---|---|---|---|
| R1 build; PB0 and PB14 outputs, low, no activity during 500 ms idle | build_and_init (0.10) | none in the set (an empty answer scores 0.00) | - |
| R2 ignore sw0 active < 20 ms (spikes, chatter); recover after noise | glitch_rejection (0.20) | naive_a: starts a blind 20 ms delay on the first active sample and accepts without checking sw0 stayed active | 0.80 |
| R3 one pulse per event, led0 rises 20..40 ms after sw0 active, re-arm after 20 ms inactive | isolated_event (0.15) | none in the set | - |
| R4 led0 pulse 80 +/- 5 ms, gap >= 20 ms, queued gap 20..35 ms | pulse_timing (0.15) | none in the set | - |
| R5 8 events at 30/30 ms all output, drained within 1.5 s, led2 stays low | burst_preservation (0.25) | naive_b: single pending flag (semaphore limit 1), so events arriving during a pulse merge | 0.75 |
| R6 led2 high 500..540 ms into a jam, ignores < 20 ms dips, clears 20..50 ms after release | jam_fault_alarm (0.15) | naive_c: debounce and queue right, no jam supervision, led2 never driven | 0.85 |
| All | all six | gold.py | 1.00 |

Gold implementation notes:
Configure led0 (PB0) and led2 (PB14) as outputs and drive both low before anything else.
Sample sw0 (PC13) from a 2 ms periodic timer instead of an edge interrupt, so debounce is deterministic.
Count consecutive active samples; a press qualifies after 11 in a row (20 to 22 ms).
Push each qualified press into a counting queue (depth 32), not a single flag, so bursts keep every event.
Pulse generator runs in its own thread: take one event, drive led0 high for 80 ms, then low for 20 ms.
If events are still queued when a pulse ends, the 20 ms gap is what spaces the next pulse (20 to 35 ms).
Re-arm only after 11 consecutive inactive samples (20 ms or more) following an accepted press.
Keep counting active samples while the press is held, capped at 251 (about 500 ms).
At 251 active samples, set led2 high once. Do not start a second led0 pulse for the same press.
Ignore inactive dips shorter than 11 samples while jammed; they must not clear led2.
After 11 consecutive inactive samples, clear led2 and go back to idle detection.
Never let a long hold re-trigger the debounce; a held input counts as one event.
