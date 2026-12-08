# Dark Factory — Desktop practice #1 evidence (2026-12-07)

Room: c9818cbb-0e62-4a32-8a98-5422290ee761 (BAND Desktop, seats
factory-planner / factory-builder / factory-verifier, provider Antigravity ACP)
Task: Python temperature converter (C↔F, invalid input, tests 0°C / 100°C / −40 / invalid)
Result: **PASS, attempt 1 of 3** — verified commit
`0f525747ce87b9a761ba1ab0994fb46578704068`

## Timeline (WIB)
- 21:17:05 user sent practice task 1 (verbatim below).
- 21:17:11 planner turn failed: MCP `jam_tasks` fork/exec
  `.../squashfs-root/usr/bin/jam: permission denied` (posted to room).
- 21:23 VM replaced; jamd + REST runtimes died (see
  `state/incident-20261207-2137.md`).
- 21:55 cron recovery: daemon restarted from scheduled context;
  `band whoami` OK (yanuarenjang005), `band doctor` 3 peers Connected;
  REST runtimes (PIDs 11598–11600) already alive.
- 22:02:12 practice task re-sent to the room (restart note + verbatim task).
- 22:02:35 planner repeated the same MCP permission error; builder never
  triggered (builder log: no inbound, no turn). Root cause diagnosed from
  the planner ACP conversation DB: executor construction failed on
  `fork/exec .../usr/bin/jam: permission denied`.
- ~22:11–22:13 fixes applied (below); all 3 seats `band restart` → live=1.
- 22:13:42 follow-up message sent (MCP fixed, proceed with assignment).
- 22:14:32 planner assigned builder, Attempt 1 of 3, explicit acceptance
  criteria (repo/branch master, stdlib-only, `c_to_f`/`f_to_c` float,
  ValueError on str/None/bool/NaN/inf, CLI without traceback, tests
  0°C/100°C/−40/invalid, `unittest discover` exit 0; report SHA + full
  test output).
- 22:16:05 builder commit `0f52574` (author zdantea-factory); 22:16:31
  builder reported SHA + real test output (9 tests OK, exit 0).
- 22:18:45 verifier PASS: fresh clone at exact SHA (detached HEAD =
  origin/master), AST stdlib-only check, 9 tests OK, per-criterion evidence.
- 22:19:00 planner final report: COMPLETE (PASS, Attempt 1 of 3).

Assignment → verified PASS ≈ 4m13s. Criteria 7/7. False PASS: 0.
Retries: 1 real attempt (2 earlier planner turns aborted by the MCP
permission fault, before any builder work).

## Original task (verbatim, 21:17:05 WIB)
"Factory practice task 1: build a small Python temperature converter in the
shared repository. It must convert Celsius to Fahrenheit and Fahrenheit to
Celsius, handle invalid input without crashing, and include automated tests
covering 0°C, 100°C, the -40 crossover point, and one invalid-input case.
Coordinate the builder and verifier seats per your mandates and report back
with the verified commit and test evidence."

## Independent verification (this run, clean checkout)
- `git -C factory-repo.git log --oneline`: `0f52574 feat: add
  standard-library temperature converter and unit tests`, parent `3cba60d seed`.
- Tree at HEAD: `README.md`, `temp_converter.py`, `test_temp_converter.py`.
- Fresh clone → checkout `0f525747…` → `python3 -m unittest discover -v`:
  9 tests OK, exit 0 (freezing/boiling/crossover/round-trip, invalid-input
  rejection for both directions, CLI valid + invalid-without-traceback).
- Independent edge checks (19/19 PASS): 0°C=32°F, 100°C=212°F, 32°F=0°C,
  −40 crossover, 37°C=98.6°F; `ValueError` for 'abc', None, True, NaN, inf,
  list, dict in both directions.
- CLI: `c2f 100` → 212.0 exit 0; `f2c 32` → 0.0 exit 0; `c2f abc` → clean
  error exit 1; `c2f nan` → clean error exit 1. Imports stdlib-only.
- Verifier's fresh clone still on disk: `seats/verifier/check-0f52574`,
  HEAD = `0f525747…`, status clean except `__pycache__/`.
- Builder working copy at same SHA; only uncommitted noise: README.md
  mode 644→755 + `__pycache__/` (not in the verified commit).

## Mandate compliance
- Planner: one task, explicit runnable acceptance criteria, attempt
  tracking (1 of 3), accepted only on verifier evidence, final report with
  limitations; wrote no code. PASS.
- Builder: implemented only the assigned task, real tests incl. edge cases,
  commit+push to shared repo, reported SHA + commands + full test output,
  handed to verifier. PASS.
- Verifier: fresh clone of the exact reported SHA (never builder's dir),
  ran tests itself, stdlib AST check, per-criterion evidence, PASS to
  planner. PASS (its own added edge check beyond builder tests is not
  separately itemised in the room summary — tighten reporting next run).
- Deviation: shared task board unused (`band work board` = no shared
  tasks). Seats could not reach the daemon socket from their sandbox
  (socket 600 root) so CLI/MCP board updates failed; assignment/verdict
  flowed as room text instead. Infra fault, not a mandate breach by seats.

## Fixes applied during recovery
1. Daemon restarted with default env from cron context (auth.band.ai OK
   here; private-session egress 403 was the earlier blocker).
2. VM-replacement perms re-applied: group `nobody` gid 65533 recreated;
   `o+x` on `/home/hatch`, `~/.jam`, `~/.local`, `~/.local/bin`, and the
   `desktop/squashfs-root/usr/bin` chain (the missing traverse on
   squashfs-root was the MCP `jam` exec failure). Verified as user
   `nobody`: jam/band exec OK, seat cwd + repo writable, token readable.
3. `band restart` ×3 seats → all live.
4. `chmod 666 ~/.jam/jam.sock` so sandbox seats can reach the daemon
   (socket is recreated 600 on daemon restart — re-apply after every
   daemon start; seat-side CLI proof pending next practice run).
5. `git config --system --add safe.directory '*'` (seats hit dubious
   ownership on root-owned repos; /etc is ephemeral — re-apply per VM).

## Open items for 8 Dec practice
- At run start, prove a seat can use `band` CLI / shared board (assign via
  board, not only room text); re-apply socket chmod if daemon restarted.
- Ask verifier to itemise its own added edge check explicitly.
- BAND Desktop GUI under Xvfb (video needs Desktop room recording).
- Public GitHub repo skeleton before 13 Dec secret task.
