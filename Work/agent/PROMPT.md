Update the line 3 controller in /app/event_controller for the nucleo_f767zi. The starter counts on entry. We need one PLC pulse per confirmed forward transfer, even when several parts are on the belt at once.

Use requirements.txt for the wiring and timing limits. The entry eye is sw0 on PC13, low when active and high when inactive. The exit eye is on PC7, high when active. Both need 20 ms of continuous activity to qualify and 20 ms of inactivity to re-arm. Follow the transit rules in R9 for missing, early and overlapping detections.

Drive led0 (PB0) for 80 +/- 5 ms per confirmed transfer. With the PLC ready and output idle, the pulse should start 20 to 40 ms after the exit eye becomes active. Keep at least 20 ms between pulses, 20 to 35 ms with counts waiting. Handle bursts of up to 8 parts.

PC6 is the PLC's BUSY line. Finish the current pulse if it goes high. Keep watching both eyes while the PLC is busy. R7 and R8 cover when to resume and which counts still belong to the batch.

The jam light on led2 (PB14) follows the entry eye alone. Turn it on after 500 to 540 ms of uninterrupted activity. Once on, it stays on through inactive intervals shorter than 20 ms. If the entry eye stays inactive for at least 20 ms, clear the light 20 to 50 ms from the start of that inactive interval.

Build with west. Set up both outputs and keep them low during the first 500 ms of idle time. Keep all firmware source in src/main.c. You can edit prj.conf. The grader supplies its own CMakeLists.txt and board overlay and only compiles src/main.c from your project. Build in /app/event_controller/build or outside the project to stay under the 50 MB upload limit.

The bench drives all three inputs on Renode's stock nucleo_f767zi and measures PB0 and PB14 in virtual time. The input commands are in requirements.txt. You can get a starting script with zephyr-renode-run --resc <build-dir>. The implementation is up to you.
