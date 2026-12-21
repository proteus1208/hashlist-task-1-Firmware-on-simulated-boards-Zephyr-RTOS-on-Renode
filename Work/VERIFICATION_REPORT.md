# Verification Report

These results predate the engineer setup and the pre-alarm interruption test. Re-run Verify for the revised task.

## Local empty-answer regression

The current report.py and grade.py returned 0.00 with all six checks failed for a missing project, the unchanged starter ZIP extracted into the project, an artifact with every file emptied, and whitespace-only firmware. Simulated traces confirmed that initialized but silent pins fail build_and_init and single pulses without measurable spacing fail pulse_timing. The 0.25 starter result below belongs to the previous grader.

## 1. Historical Renode run in the locked grader image
Image: `ghcr.io/talentrator/dop-docker-images/zephyr-renode:v4.4.2@sha256:33c8bd54...`
(Zephyr 4.4.2, SDK 1.0.1, Renode 1.17.0), run as root with 2 CPUs / 4 GiB, through
`report.py` -> `grade.py` exactly as Verify calls it.

| Answer | Reward | Failed checks | Wall time |
|---|---|---|---|
| gold | 1.00 | none | ~105 s |
| naive_a | 0.80 | glitch_rejection | ~90 s |
| naive_b | 0.75 | burst_preservation | ~96 s |
| naive_c | 0.85 | jam_fault_alarm | ~108 s |
| empty answer (gold's `src/main.c` emptied) | 0.00 | all six | ~101 s |
| original starter firmware | 0.25 | glitch, isolated, burst, jam | ~93 s |

Gold graded twice: identical results.

## 2. What was wrong before (every answer scored 0.10)
- The probe LEDs were added with a one-line REPL using `;` and the Python hook was squashed into one Monitor string with `\n` escapes. Neither loaded, so no GPIO edge was ever recorded.
- `zephyr-renode-run <dir> --resc` exits 2 (options must come first), and the base script it prints ends with `emulation RunFor "5"`, which the old grader kept, so every scenario would have been shifted 5 s.
- `build_and_init` passed on an empty trace, so an empty answer scored 0.10.

## 3. How grade.py works now
- Writes its own `.resc`: stock `platforms/boards/nucleo_f767zi.repl`, the built ELF, then a probe `.py` loaded with `include`.
- The probe hooks the board's own `GreenLED` (PB0, led0) and `RedLED` (PB14, led2) `StateChanged` events and logs each change with its virtual time.
- sw0 is driven with `sysbus.gpioPortC.UserButton1 Press/Release`. That button is `invert: true` in Renode and sw0 is `GPIO_ACTIVE_LOW` in the Zephyr 4.4.2 board devicetree, so Press = sw0 active. The docs now say sw0 is active-low.
- `build_and_init` needs positive evidence: GPIOB MODER read at 500 ms shows PB0 and PB14 in an output mode, and no led0/led2 activity before 500 ms.
- Each scenario writes a `done` marker; a scenario that does not finish fails the checks built on it with a "not measured" note. Renode is killed (whole process group) after 90 s wall clock.

## 4. Local simulator suite (`Work/dev/test_grader_local.py`)
Passes inside the image: report.py matches the grader kit, zip valid, all four references emit C, simulated scores gold 1.00 / naive_a 0.80 / naive_b 0.75 / naive_c 0.85 / empty 0.00, missing-file contract gives `no_answer_file`.
