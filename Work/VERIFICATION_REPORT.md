# PLC interlock revision

The hosted Verify log showed all seven scenarios timing out during Renode's STM32F7x6.svd.gz download. The grader now loads temporary copies of the installed Nucleo board and STM32F777 CPU descriptions, omitting the remote ApplySVD block. The offline preparation and all seven generated scripts were checked against the published Renode 1.17.0 files. The installed files remain untouched. The revised scripts still need a run inside Hashlist.

The host test in Work/dev/test_grader_local.py compiles each generated C timer callback using GCC. It substitutes GPIO and advances a simulated clock. This exercises the callback and scoring logic. It does not exercise Zephyr startup, scheduling, pin muxing or Renode.

| Reference | Host score | Failed checks |
|---|---:|---|
| gold | 1.00 | none |
| naive_a | 0.80 | part_matching |
| naive_b | 0.60 | request_expiry, part_matching |
| naive_c | 0.40 | plc_interlock, request_expiry, part_matching |
| empty | 0.00 | all nine |

With simulated GPIO, the matching scenario produced pulses at 710, 846, 1220, 1790, 2850 and 3180 ms. The unmatched entry held from 3500 to 4150 ms causes an alarm from 4000 to 4170 ms without a count. The interlock scenario produced pulses at 620, 940, 1042, 1940, 2280, 2400 and 2590 ms. The deadline scenario produced pulses at 1360, 1462, 1564, 2840, 3650, 3950 and 4052 ms. These are example times. The verifier accepts timing windows.

Run Verify in the locked image to check actual Zephyr timing and PC6/PC7 readback. The 240 s build limit and seven 80 s simulation limits total 800 s within the 840 s report timeout and 900 s sandbox limit. Neither the runtime nor the model reward distribution has been measured for this revision.

## Local empty-answer regression

The current report.py and grade.py returned 0.00 with all nine checks failed for a missing project, the unchanged starter ZIP extracted into the project, an artifact with every file emptied, and whitespace-only firmware. Simulated traces confirmed that initialized but silent pins fail build_and_init and single pulses without measurable spacing fail pulse_timing. The 0.25 starter result below belongs to the previous grader.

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

## 3. Historical grader implementation
- Writes its own `.resc`: stock `platforms/boards/nucleo_f767zi.repl`, the built ELF, then a probe `.py` loaded with `include`.
- The probe hooks the board's own `GreenLED` (PB0, led0) and `RedLED` (PB14, led2) `StateChanged` events and logs each change with its virtual time.
- sw0 is driven with `sysbus.gpioPortC.UserButton1 Press/Release`. That button is `invert: true` in Renode and sw0 is `GPIO_ACTIVE_LOW` in the Zephyr 4.4.2 board devicetree, so Press = sw0 active. The docs now say sw0 is active-low.
- `build_and_init` needs positive evidence: GPIOB MODER read at 500 ms shows PB0 and PB14 in an output mode, and no led0/led2 activity before 500 ms.
- Each scenario writes a `done` marker; a scenario that does not finish fails the checks built on it with a "not measured" note. Renode is killed (whole process group) after 90 s wall clock.
