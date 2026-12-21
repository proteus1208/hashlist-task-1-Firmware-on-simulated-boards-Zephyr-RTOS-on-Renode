# Scoring map (dev only, do not upload)

| Req | Check | Weight | Breaks only this | Score |
|-----|-------|--------|------------------|-------|
| R1 - build and idle outputs low | build_and_init | 0.10 | broken build / stuck pin | 0.00 |
| R2 - reject under 20 ms glitches | glitch_rejection | 0.20 | naive_a.py (blind 20 ms delay) | 0.80 |
| R3 - 1 pulse per event, 20 ms re-arm | isolated_event | 0.15 | none in set | - |
| R4 - 80 +/- 5 ms width, 20 ms gap | pulse_timing | 0.15 | none in set | - |
| R5 - buffer 8-event burst | burst_preservation | 0.25 | naive_b.py (single flag) | 0.75 |
| R6 - 500 ms jam alarm on led2 | jam_fault_alarm | 0.15 | naive_c.py (no jam supervision) | 0.85 |
| Total | | 1.00 | gold.py | 1.00 |
