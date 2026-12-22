On line 3 the PLC counts parts leaving the transfer belt. The original board only saw the entry photoeye. We sometimes pull a damaged part off the belt by hand, and operators can jog the belt backwards to clear a blockage. Both have been throwing the batch totals off. We've added a second photoeye at the discharge end.

The PLC also goes busy during batch changes. The belt keeps moving, so a late count can end up on the wrong batch. We still need the red jam light to work even if a part never makes it past the first eye.

The starter project is in /app/event_controller. The wiring and timing limits are in /app/data/task/requirements.txt. The captures in bench_logs.txt are from the original single-eye setup.
