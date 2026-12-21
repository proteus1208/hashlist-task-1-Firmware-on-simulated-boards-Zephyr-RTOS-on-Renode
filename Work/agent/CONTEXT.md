We've got a Zephyr firmware running on a `nucleo_f767zi` board out on production line 3. There's an optical part sensor wired to `sw0` (PC13, active-low: it pulls the line low while a part is in front of it). Every time a valid part passes, the board is supposed to send a clean 80 ms pulse on `led0` (PB0, active-high) to the PLC counter. `led2` (PB14, active-high) is the red jam alarm LED.

Ops came back with three complaints from the floor:
- short EMI spikes on the sensor line are causing false counts on the PLC
- when parts come through in a fast burst, the counter misses some of them
- if a part jams in front of the sensor, the red alarm LED never comes on

The starter project is in `/app/event_controller`. The spec (`requirements.txt`) and bench captures (`bench_logs.txt`) are in `/app/data/task/`. If the handouts were uploaded together, look in `/app/files/`.
