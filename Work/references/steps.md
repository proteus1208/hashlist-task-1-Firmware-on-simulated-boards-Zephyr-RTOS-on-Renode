Keep sampling sw0 while the PLC pulse is running so we can count the next part even if led0 is still on.

1. Set up led0 (PB0) and led2 (PB14) as outputs and drive both low. They should stay low for the first 500 ms while the sensor is inactive.

2. Read sw0 (PC13) every 2 ms. It takes 11 active samples in a row to cover 20 ms because the first sample is at time zero. Depending on when the part arrives, we pick it up after 20 to 22 ms.

3. Give the semaphore once per part. I used a limit of 32 so there's room for the 8-part burst. The main thread takes one count at a time, drives led0 high for 80 ms and waits another 20 ms with led0 low. The timer keeps checking the sensor during both waits.

4. Keep counting active samples after the part qualifies. Turn on led2 at 251 consecutive samples, which covers 500 ms. Until then, reset the active count on every inactive sample.

5. Wait for 11 consecutive inactive samples before counting another part. If the alarm is on, clear it at the same time.

The case that's easy to miss is a 10 ms interruption. It's too short to count a new part, but it breaks the 500 ms of continuous activity needed for a jam.

On the bench, sw0 goes active at 500 ms, inactive at 800 ms and active again at 810 ms. If we keep the first 300 ms on the clock, led2 comes on at 1010 ms. That's 300 ms early. It should come on between 1310 and 1350 ms. There should only be one led0 pulse for that part.

After 650 ms of continuous activity, we repeat the 10 ms interruption at 1460 ms. The alarm is on by then and should stay on. At 1610 ms the sensor goes inactive for 300 ms. Count the 20 to 50 ms clear window from 1610 ms, so led2 should go off between 1630 and 1660 ms. The next part should give us one more pulse.

Expected scores with verifier/grade.py on Zephyr 4.4.2 and Renode 1.17


R1  build_and_init       0.10  Build, check both outputs during the 500 ms idle period and see a complete led0 pulse afterward.

R2  glitch_rejection     0.20  Ignore activity shorter than 20 ms and count the next valid part. naive_a waits 20 ms without checking whether the input stayed active. It scores 0.80.

R3  isolated_event       0.15  One pulse per part, starting 20 to 40 ms after activation when the output is idle. Re-arm after 20 ms continuously inactive.

R4  pulse_timing         0.15  Measure at least one pair of pulses. Width is 80 +/- 5 ms. The gap is at least 20 ms, or 20 to 35 ms if another part is queued.

R5  burst_preservation   0.25  Count all 8 parts at 30 ms active and 30 ms inactive each. Finish within 1.5 s of the last input, keep led2 off and count the next part. naive_b can hold only one pending event and scores 0.75.

R6  jam_fault_alarm      0.15  Alarm after 500 to 540 ms continuously active. Once on, it stays on through gaps shorter than 20 ms and clears 20 to 50 ms from the start of sustained inactivity. naive_c counts parts but never raises the alarm. It scores 0.85.

Each example misses only the check listed against it. None of the examples targets R1, R3 or R4 on its own. gold.py should score 1.00 and an empty answer should score 0.00.
