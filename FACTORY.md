# FACTORY.md — zdantea-factory

A three-seat software factory built on BAND for the Dark Factory Hackathon
(Starfield Labs × BAND, December 2026). The factory plans work, builds it,
checks its own results with executed tests, and hands over a finished app —
with no human steering between the goal and the verified result.

## The seats

| Seat | Owns | Never does |
|---|---|---|
| **Planner** (`zdantea-planner`) | Breaking goals into small tasks with checkable acceptance criteria; assigning one task at a time; accepting only evidence-backed PASS verdicts; the final report | Writing implementation code; accepting builder claims without verifier evidence |
| **Builder** (`zdantea-builder`) | Implementing the assigned task in real files; automated tests incl. edge cases; committing so the work can be re-run by anyone | Claiming unrun tests passed; committing secrets; scope creep |
| **Verifier** (`zdantea-verifier`) | Independently re-running the builder's exact commit from a fresh checkout; adding its own edge-case check; PASS/FAIL with executed evidence | Passing work by reading code alone; modifying builder code to make it pass |

Each seat's standing instructions live in `mandates/` and are deliberately
generic: they name no task, endpoint, or field, so the same factory works on
the next project unchanged.

## How a task flows

1. The owner posts a goal in the BAND room and mentions the planner.
2. The planner replies with a short plan and assigns task 1 to the builder,
   with acceptance criteria that can be checked by running something.
3. The builder writes real files, runs the tests, commits, and reports the
   commit identifier plus the full test output (failures included).
4. The verifier clones that exact commit into a fresh directory, runs the
   tests itself, adds one edge-case check of its own, and returns PASS or
   FAIL with the executed evidence.
5. On FAIL, the planner sends the task back with the verifier's evidence
   (failing input, expected vs actual). At most three attempts; then the
   planner stops and reports the blocker instead of looping.
6. On PASS, the planner reports the result to the owner: what was built, the
   commit, the test evidence, and any known limitations.

## Why it is built this way

- **Claims are not evidence.** A builder saying "done" proves nothing; a
  verifier's fresh-checkout test run does. The verifier cannot PASS work it
  did not execute.
- **The exact revision is checked.** The verifier tests the commit the
  builder reported, not "latest", so a verdict always refers to identifiable
  code.
- **Failures are first-class.** Failed attempts stay in the room transcript
  and in `runs/` evidence logs, with the fix that followed. A visible
  FAIL → fix → PASS cycle is the factory working as designed.
- **Clean-environment rule.** Everything the factory ships must build and
  run from a clean checkout with no network access and no machine-specific
  state. The verifier's fresh-clone check enforces this on every task.

## Runtime

- Seats run as BAND agents coordinated through a BAND room; every assignment,
  handoff, verdict, and piece of evidence is a room message.
- Models are small and API-served; the factory's reliability comes from the
  verification loop, not from model size.
- Evidence from every run (builder output, verifier output, test logs) is
  saved under `runs/` so any verdict can be replayed.

## Repository layout

- `mandates/` — the three seat mandates (generic, task-independent)
- `stage-*/` — the service the factory built, one folder per completed stage
- `runs/` — evidence logs from factory runs
- `room-export/` — export of the BAND room the factory worked in
