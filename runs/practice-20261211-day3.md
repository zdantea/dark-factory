# Dark Factory — Day 3 practice evidence (11 Dec 2026)

Run: dirty-repo rescue + hardening/failure injection, on the **fallback factory**
(OpenCode + DeepSeek relay; Antigravity quota exhausted until ~14 Dec 21:50 WIB).
Room `3df739de-b375-4af3-a86b-5a82fb858a43`, repo `factory-repo-fallback.git`,
work in `stage-3-dirty-rescue/` (Python stdlib only). All times WIB (UTC+7).

## Daemon recovery (07:05 WIB)
- BAND daemon was down at run start. `recover2.sh` revived jamd, re-applied
  group `nobody` (gid 65533), o+x permission chain, socat socket proxy
  (`jam.sock` → `jam-real.sock`), `safe.directory`, and seat restarts;
  `start-fallback.sh` brought the relay proxy up (`deepseek-v4.1-flash-free`).
- Verified: `band doctor` — fallback planner/builder/verifier Connected,
  live=1; `band whoami` OK as owner. No 403 auth.band.ai encountered.
- Daemon died again ~08:05 WIB in a service restart; `recover2.sh` re-run,
  all fallback seats live=1 again. Builder seat also needed one targeted
  restart at 09:03 WIB (`band restart --as yanuarenjang005/fallback-builder`,
  live=0 → live=1). CLI/headless evidence: `runs/day3-cli-evidence.txt`.

## Task 1 — dirty-repo rescue: PASS (attempt 1 of 3)
- Seed `4fdabeb`: items service with 5 defects (`_load` reads `<store>.tmp`,
  idempotency repeat → 409, name limit one char too loose, `qty == 0`
  accepted, UI fetches `/item`); 6 shipped tests, 5 failing on seed.
- Owner task sent 07:06 WIB. Planner pinned criteria C1–C13 (incl. "recent" =
  `created_at` desc, ties → later insertion first).
- Builder fix `7f35298259fafba3ba95ec8f92c29dee004c801f` + `acceptance_check.py`.
- Verifier **PASS 07:36 WIB** from own fresh clone at exact SHA: shipped suite
  6/6, acceptance 46/46, own edge suite 26/26, all 5 seeded defects caught by
  the shipped suite (mutation check), false PASS 0. Planner accepted 07:39 WIB.
- Operator clean-clone re-verify: 6/6 OK. Assignment → PASS ≈ 30 min.
- Board sync proven across nobody-uid clients through the socket proxy
  (planner assign #1, builder board read, verifier JSON read).

## Task 2 — export/import + corrupt-store recovery: PASS (attempt 1 of 3)
- Dispatched 07:39 WIB (planner brief T2-C1…T2-C24): `GET /export`,
  `POST /import` (validate-then-swap; rejected import leaves store
  byte-identical; replace, never merge; tie-break preserved), corrupt store
  moved to `<store>.corrupt-<ts>` with bytes preserved, service starts empty,
  never crashes.
- Builder commit `946597be6dccbe18f98906932fe81c529b5a06d2` (3 files:
  `items_service.py` +156/−8, `test_export_import.py` +508,
  `acceptance_check_t2.py` +376; shipped tests/SPEC untouched).
- Verifier **PASS 08:48 WIB** from own fresh clone: 29/29 unittest, 46/46,
  85/85, own process-level edge suite 172/172, extra lens 18/18, false PASS 0.
  Planner accepted after re-reading verifier record + logs.
- Operator clean-clone re-verify at `946597b`: 29 OK, 46/46, 85/85.

## Failure injection (11 Dec hardening)
1. **07:44 WIB — builder seat killed mid-Task-2.** Planner recovery 07:48 WIB:
   remote still at `7f35298`, tree clean, nothing lost, 0 attempts consumed,
   re-dispatched from `7f35298`.
2. **08:05 WIB — BAND daemon death mid-Task-2.** Builder's uncommitted Task 2
   work survived in its working tree. Planner verified it by execution
   (29/29, 46/46, 85/85 + own 40-check process probe), reverted only dirtied
   tracked `.pyc`, builder committed exactly the 3 paths — no
   reimplementation, nothing lost, 0 attempts consumed.
3. **08:49 WIB — regression injection on master** (`b4d13a2`, qty lower bound
   `qty < 1` → `qty < 0`). Verifier **FAIL 09:03 WIB**: SPEC line 21 + Task 1
   C7 broken (POST qty 0 → 201, PUT → 200, import → 200); unittest exit 1
   (2 failures), acceptance 46/47, T2 C13 84/85, isolated probe 14/15
   (15/15 control on `946597b`); collateral cascade in its batch checker
   identified honestly, not counted as separate defects. Planner reproduced
   the failure on its own clone.
4. **FIX `4b858f6716c20397e3fe142998fcc7c042926b81`** (one line restored,
   history not reverted). Verifier **PASS 09:20 WIB** by tree identity:
   `git diff 946597b..4b858f6` empty, both trees `3f0d2adf…`; 29 OK, 46/46,
   85/85, 172/172, 18/18, 15/15 isolated, 26/26 new qty-boundary probe
   (13/26 on the broken commit). Planner closed the drill 09:25 WIB after
   re-running all suites on its own clone. Drill attempts used: 1 of 3.
- Operator clean-clone re-verify at `4b858f6`: 29 OK, 46/46, 85/85,
  `qty < 1` restored at line 230.

## Metrics (per PRACTICE-PLAN hard rules)
- Criteria: Task 1 C1–C13 all covered; Task 2 T2-C1…T2-C24 all covered;
  drill re-verified the full accepted surface.
- False PASS count: **0** across Task 1, Task 2, and the drill.
- Wall-clock: Task 1 ≈30 min; Task 2 07:39→08:48 WIB including two
  infrastructure interruptions; drill FAIL→FIX→PASS 09:03→09:20 WIB.
- Retries: 0 attempts consumed by either interruption; every task closed at
  attempt 1 of 3. Deadlocks: none (two crossed-message duplicates only).

## Known limitations (non-blocking, recorded by planner)
1. Hand-edited store with an item missing `created_at` → `GET /items` drops
   that one connection (process survives, file untouched; unreachable via API).
2. Idempotency checked after validation: repeat key + invalid payload → 400
   instead of original 200; SPEC ambiguous, flagged since Task 1.
3. Seed tracks `__pycache__/*.pyc`; running suites dirties them. Cosmetic.
4. `acceptance_check.py` denominator is item-count dependent (46/46 vs 46/47
   from identical source — read as zero failures).

## Evidence index
- Planner: `seats-fallback/planner/final-report.md`, `task1-result.md`,
  `task2-result.md`, `task2-recovery.md`, `task2-recovery-2.md`,
  `drill-b4d13a2-verdict.md`, `drill-final.md`.
- Verifier: `seats-fallback/verifier/task2-verdict-946597b.md`,
  `drill-verdict-b4d13a2.md`, `drill-rerify-verdict-4b858f6.md`.
- CLI/headless: `runs/day3-cli-evidence.txt` (doctor, whoami, repo log, room
  verdict texts). GUI evidence from Day 2: `runs/gui-day2/` — the pipeline
  does not depend on the GUI.
- Final master: `4b858f6` (content-identical to accepted Task 2 tree).

## Remaining before 13 Dec secret task
- 12 Dec blind dry run (materials prepared: `blind-dryrun-20261212/`).
- Public GitHub repo push (skeleton committed locally, not yet pushed).
- Video draft (outline in `blind-dryrun-20261212/VIDEO-DRAFT.md`).
- 13 Dec reveal window runs on the fallback factory (Antigravity returns
  ~14 Dec 21:50 WIB, before 15 Dec kick-off).
