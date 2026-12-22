Count a part when it reaches the exit, but use its entry time to decide whether the PLC can still take the count.

1. Set PB0 and PB14 low. Read A through sw0, B on PC7 and BUSY on PC6. Check each eye every 2 ms. Eleven samples span 20 ms, including the first sample. Each eye has its own 20 ms re-arm time.

2. Keep the entry times in belt order. A part can be removed between the eyes, or the belt can jog backwards. At B, drop entries older than 220 ms. If the oldest remaining entry is less than 80 ms old, leave it for the next B. Otherwise move it to the PLC queue.

3. Two entries at 2100 and 2170 ms could both explain the exit at 2290 ms. The first one has priority. When the PLC is ready at 2850 ms that count is already too old. Picking the newer entry instead would add a count to the next batch.

4. A pause in the PLC doesn't stop the belt. In the cutoff test, the part from 550 ms expires during BUSY. At 1360 ms the one from 690 ms can still go. The one from 736 ms expires at 1436 ms, before the next slot. The ones from 940 and 1000 ms still fit. Check age at each start.

In the last burst, the PLC releases at 3610 ms and goes busy again at 3700 ms during the first pulse. The 28 ms low interval is too short to resume. At 3950 ms the parts from 3170 and 3230 ms have expired. The ones from 3470 and 3570 ms still count, including the exit that qualified during the second stop.

5. Finish any pulse that's underway. The 40 ms PLC recovery and the gap after a pulse can overlap. The reference holds led0 high for 80 ms and leaves 22 ms between queued pulses when the PLC stays ready.

6. A 10 ms interruption at A breaks the jam wait but doesn't re-arm the eye or clear an existing alarm. After 300 ms active and 10 ms inactive, A becomes active again at 810 ms. Expect led2 at 1310 to 1350 ms. The next 10 ms interruption leaves it on. The final release at 1610 ms puts the clear window at 1630 to 1660 ms. An entry jam without an exit still needs an alarm.

Expected scores for Zephyr 4.4.2 on Renode 1.17

R1  build_and_init       0.05  Build, 500 ms idle low and a working pulse output.
R2  glitch_rejection     0.05  Ignore short assertions on either eye and recover.
R3  isolated_event       0.05  One pulse per match, 20 to 40 ms from B when idle.
R4  pulse_timing         0.05  Pulse width 80 +/- 5 ms, gap at least 20 ms and at most 35 ms with work queued and PLC ready.
R5  burst_preservation   0.10  All 8 parts through at 30 ms active and 30 ms inactive. Finish within 1.5 s and recover.
R6  jam_fault_alarm      0.10  Alarm after 500 to 540 ms continuously active, clear 20 to 50 ms after sustained inactivity begins.
R7  plc_interlock        0.20  Finish the current pulse and retain pending counts through repeated stops. Missed by naive_c.
R8  request_expiry       0.20  Drop expired counts and keep the fresh ones during catch-up. Missed by naive_b and naive_c.
R9  part_matching        0.20  Match once in belt order and carry the matched entry time through PLC recovery. Missed by all three examples.

naive_a scores 0.80. It accepts the first exit it sees, even if the part couldn't have reached the exit yet. The exit at 1100 ms is only 40 ms after entry. It stays active across the 80 ms limit but its leading edge was too early.

naive_b scores 0.60. It timestamps a completed transfer at B. That gives the part an extra 80 to 220 ms of life. In the contested match above, the part that entered at 2100 ms gets counted at 2850 ms even though its deadline was 2800 ms.

naive_c scores 0.40. It treats BUSY as a batch reset and clears the queue while the line is high. That loses confirmed transfers which still belong to the batch, including the part that entered at 2610 ms and left at 2750 ms.

Gold should score 1.00 and an empty answer 0.00.
