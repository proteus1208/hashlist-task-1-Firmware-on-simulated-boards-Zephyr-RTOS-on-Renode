Need you to fix the firmware in `/app/event_controller` (target board `nucleo_f767zi`) so it actually holds up on the line. Right now `src/main.c` just fires on any edge where `sw0` goes active and sleeps in `main()` while driving `led0`, so noise triggers false pulses, fast bursts drop events, and `led2` isn't used at all.

The project is already unpacked in `/app/event_controller` (original zip is `/app/files/event_controller.zip`). Note `sw0` is active-low: the sensor pulls PC13 low while a part is in front of it, and the board devicetree already has it as `GPIO_ACTIVE_LOW`. "Active" below always means a part is there.

Here's what it needs to do (same numbers are in `requirements.txt`):

1. Build cleanly for `nucleo_f767zi` with `west build`. On boot, both `led0` (PB0) and `led2` (PB14) must be outputs held low (`0`), and they have to be set up as outputs before the first input shows up (the bench idles 500 ms after reset first). Don't emit any pulses or alarms while the input is sitting idle.
2. Debounce `sw0` (PC13): the pin has to stay continuously active for at least 20 ms to count as a real event. Anything shorter than 20 ms (5-15 ms spikes, contact chatter, etc.) has to be ignored: 0 pulses on `led0`, 0 alarms on `led2`, and normal events after the noise still need to work.
3. One valid assertion (>= 20 ms continuous active) = exactly 1 pulse on `led0`, no matter how long it stays high. Once an event is accepted, `sw0` must stay continuously inactive for at least 20 ms before another event can trigger. When the output is idle, an isolated event should start its `led0` pulse 20 to 40 ms after `sw0` went active.
4. Output timing on `led0`: every pulse must be 80 ms +/- 5 ms (75 to 85 ms). Off-time between pulses must be at least 20 ms. If another event is already waiting in the queue when a pulse ends, start the next one after a 20 to 35 ms gap.
5. Burst handling: buffer pending events so bursts of up to 8 valid events arriving faster than the 100 ms output period don't lose any counts. Keep `led2` low during normal bursts, finish draining all queued pulses within 1.5 s of the last input event, and keep working normally afterward.
6. Jam alarm on `led2` (PB14): if `sw0` stays continuously active for >= 500 ms, set `led2` high between 500 and 540 ms after `sw0` went active (still only 1 `led0` pulse for that part). Short low dips (< 20 ms) while jammed shouldn't clear `led2` or re-trigger `led0`. Once `sw0` stays continuously low for >= 20 ms, clear `led2` within 20 to 50 ms and go back to normal operation.

Couple notes for hand-in:
- Only `src/` and `prj.conf` in `/app/event_controller/` are graded (the test harness uses its own `CMakeLists.txt` and board overlay).
- Put your build dir in `/app/event_controller/build` or outside the project folder so we don't blow past the 50 MB upload cap.
- Implementation details are up to you. Grading runs the build on Renode's stock `nucleo_f767zi` platform, drives `sw0` with the board's user button (`sysbus.gpioPortC.UserButton1 Press` = part present, `Release` = no part) and checks the actual `led0` and `led2` level changes in virtual time, not your code layout or console logs. `zephyr-renode-run --resc <build-dir>` prints the base Renode script if you want to try your own input sequences.
