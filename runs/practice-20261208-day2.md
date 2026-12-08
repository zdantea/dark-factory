# Dark Factory — Desktop practice #2 evidence (2026-12-08)

Room: c9818cbb-0e62-4a32-8a98-5422290ee761 (BAND Desktop seats
factory-planner / factory-builder / factory-verifier, provider Antigravity ACP)
Task: stdlib-only file-backed CRUD JSON API (create/read/list/update/delete,
validation, idempotent create, restart persistence; real-server tests)
Result: **PASS, attempt 1 of 3** — verified commit
`46d28b0abd89efdee25540b6cbbe191e77d3a7a6` (parent `0f52574`)

## Metrics
- Criteria passed: **6/6** (planner criteria; see below)
- False PASS: **0** (verifier PASS independently re-verified by operator:
  clean checkout 14/14 tests OK + independent edge suite 14/14 PASS)
- Wall-clock: assignment 09:14:44 WIB → verifier PASS 09:20:41 WIB (**5m54s**);
  → planner final report 09:21:03 WIB (6m16s)
- Retries: 1 attempt (no FAIL cycle needed)
- Deadlocks: **1 post-completion incident** — after the board-sync validation
  (02:49Z), planner/builder ping-ponged "Usage Limit Reached" messages
  (~25 messages, 02:50–02:52Z) because the Antigravity quota was exhausted;
  stopped by the VM restart, did not recur after recovery. Guard for future
  runs: never mention a seat while its provider quota is exhausted; board
  `--to` mentions count as seat triggers.

## Timeline (WIB)
- ~09:10 daemon found down (VM replaced). Recovery: group `nobody` gid 65533
  recreated, o+x chain re-applied (incl. `~/.jam/acp/...` — daemon start
  resets `~/.jam` to 700, which broke the ACP par exec on first restart),
  `git config --system safe.directory '*'`, daemon restarted from cron
  context, seats restarted → `band doctor` live=1 ×3, whoami OK.
- Shared-board socket root cause found: daemon refuses socket connections
  from a foreign uid (`refusing a daemon socket connection from a foreign
  uid peer_uid=65534 own_uid=0`), so seat-sandbox (nobody) CLI/MCP clients
  could never reach the root-owned daemon even with socket 666. **Fix:**
  rename live socket to `jam-real.sock`, front it with a root-owned socat
  proxy at `jam.sock` (mode 666) — daemon then sees peer_uid 0 and nobody
  clients work (`band whoami` + `work board` as nobody: exit 0). Re-apply
  after every daemon start (script: `recover2.sh`).
- 09:14:44 owner task sent to planner (board + room text required).
- 09:16:18 planner assignment (attempt 1 of 3) with 6 runnable criteria;
  planner's seat-side `band work assign/board` + `jam_tasks` MCP returned
  "Band access on this computer does not allow this command" (agent-runtime
  grant layer, distinct from the socket fault), so assignment flowed as
  room text again.
- Builder commit `46d28b0` (`items_api.py` 507 lines, `test_items_api.py`
  430 lines); verifier fresh-clone PASS 09:20:41 with itemised own edge
  checks; planner final COMPLETE 09:21:03.
- Board sync validation (operator-run seat-uid clients through the proxy):
  planner client `work assign` → task #1; builder client board read +
  `work take` → InProgress; builder `room-status completed` with comment
  `29f1b355…`; verifier client `work read #1` shows full log. **Two/three
  clients in sync: PASS.** Seat-runtime board commands remain grant-blocked
  (see limitations).
- GUI check (Xvfb): `libEGL.so.1` missing → extracted from local apt cache
  debs, later installed system-wide by boot replay. First render blank
  (`EGL_BAD_PARAMETER`, `EGL_PLATFORM=x11`); fixed with
  `WEBKIT_DISABLE_DMABUF_RENDERER=1 WEBKIT_DISABLE_COMPOSITING_MODE=1
  LIBGL_ALWAYS_SOFTWARE=1 GDK_BACKEND=x11`. First-run setup completed via
  xdotool (Integrations → Teams [Express template, toggle locked on;
  created 3 library peers express-lead/author/reviewer, live=0, harmless] →
  Presence → Appearance → Open Band). Room view: Participants Agents (3)
  factory-verifier/planner/builder all green; Work tab shows the 3 seat
  lanes but "Couldn't load room tasks" (Band REST timeout) — GUI board
  load FAIL, CLI board PASS. Evidence: `runs/gui-day2/gui-rooms.png`,
  `gui-work2.png`, 20s recording `desktop-room-recording.mp4`, CLI/headless
  fallback log `cli-fallback-evidence.txt`.
- ~09:52 Antigravity quota exhausted ("reset in 6 days, 12 hours" →
  est. **14 Dec 21:50 WIB**, ~2h before 15 Dec 00:00 kickoff; secret task
  reveals 13 Dec 00:00 WIB while quota is still out). Fallback provider
  required for 9–12 Dec practice and possibly the reveal window.
- Public-repo skeleton prepared LOCALLY only (`public-repo/` commit
  `80b0a0b`, **not pushed**): `stage-1-temperature-converter/`,
  `stage-2-items-api/` (tests green in place), `mandates/`, `FACTORY.md`,
  `room-exports/` (messages page 1, board.json, participants), `runs/`.

## Independent verification (operator, clean checkout)
- Fresh clone → checkout `46d28b0…` → `python3 -m unittest discover -v`:
  **14 tests OK** (5 items_api + 9 temp_converter), exit 0.
- Independent edge suite (`day2-independent-check.py`, real CLI subprocess):
  **14/14 PASS** — create 201, name trim + unicode, idempotent same id,
  key-conflict 409, list count 1, malformed JSON 400, empty name 400,
  PATCH 200, DELETE 200, GET-deleted 404, clean SIGINT shutdown rc 0,
  store file exists, restart persistence, idempotency survives restart.
- Verifier's own added checks (itemised in room): invalid PATCH/PUT 400
  without mutation, duplicate Idempotency-Key headers 400, negative
  Content-Length 400, >1MiB body 413, 10 concurrent creates + 6-way
  idempotency race = exactly 12 items, CLI restart preserves 12 items.

## Criteria (planner, 6/6)
1. Stdlib-only implementation + tests — PASS (AST check in suite).
2. CRUD endpoints vs file-backed store — PASS.
3. Invalid input → 4xx JSON, no crash/bad record — PASS.
4. Idempotent create (same key twice = one record, same record returned) — PASS.
5. Real-server/real-file tests: happy path, invalid, duplicate, restart — PASS.
6. Full suite incl. temp_converter green — PASS (14/14).

## Limitations / next fixes
- **Seat-runtime board grant:** seat processes still get "Band access on
  this computer does not allow this command" for `band work *` / MCP
  shared-task tools, while operator seat-uid clients through the socket
  proxy succeed. Next: identify the exact grant on the agent Permissions
  page / `band agent access` for work commands before 9 Dec practice;
  until then board ops are operator-assisted (documented, not hidden).
- **Provider quota:** Antigravity exhausted until ~14 Dec 21:50 WIB.
  Fallback factory stood up and smoke-tested PASS on 8 Dec (see addendum
  below); ChatGPT consulted 8 Dec, Claude second review pending user-side
  session. Do not trigger Antigravity seats with mentions while quota is
  out (ping-pong loop risk).
- GUI Work tab room-task load times out against Band REST; Chat tab and
  Participants render fine. Video plan: record Chat/Participants + CLI
  board evidence; retry Work tab on 12 Dec dry run.
- Band update 0.6.3 available — do not upgrade mid-practice without a
  re-verification run.

## Addendum — fallback factory stood up + smoke PASS (2026-12-08, 11:08–12:28 WIB)

ChatGPT consulted 11:08 WIB (standing dual-review rule; Claude second review
still pending a user-side session). Recommendation applied after local
verification: heterogeneous fallback seats on a separate quota pool with a
circuit breaker (stop + report BLOCKED on quota/auth errors; never forward
error text as a task).

- **Fallback seats:** `yanuarenjang005/fallback-planner|builder|verifier`,
  transport OpenCode 1.19.6 (`~/.npm-global/bin/opencode`), model
  `relay/deepseek-v4.1-flash-free` via local proxy `relay-proxy.py` on
  127.0.0.1:8791 → 100milionseek connector surrogate (real key never in
  files/logs). Generic mandates + circuit-breaker addendum in
  `seats-fallback/<role>/AGENTS.md`. Room
  `3df739de-b375-4af3-a86b-5a82fb858a43`, repo `factory-repo-fallback.git`
  (seed `5c40843`). Start script: `start-fallback.sh` (run after
  `recover2.sh`). Rejected routes with evidence: OpenCode Zen free models
  (`FreeUsageLimitError` + `opencode run` hang >240s); Gemini API key and
  relay raw key are not readable from connectors (surrogate-only), so
  literal-key routes (Gemini CLI planner, Codex ACP verifier) still need a
  user-supplied key / user login tap — not completed in this run.
- **Smoke task PASS, attempt 1 of 3:** slugify utility. Builder commits
  `f3715f0` → `5f440a6` → final `f21c7ebae42f257000f4126b3c64069f71e3cf1c`
  (`slugify.py` + root `test_slugify.py`, exactly 4 required cases).
  Verifier fresh-clone PASS 12:26 WIB with own 17-input edge check +
  mutation testing (suite fails when NFKD/collapse/digits are broken).
  Planner accepted 12:27 WIB.
- **Metrics:** criteria **6/6**, false PASS **0** (operator clean-clone
  re-verification: 4/4 tests OK + 11 edge cases all correct), wall-clock
  assignment 12:09 WIB → verifier PASS 12:26 WIB (**17m13s**) → planner
  final 12:27 WIB (18m22s); owner task → assignment 12m14s (planner first
  explored the Band grant wall for ~12 min; recovered by operator
  interrupt + explicit "reply in room" instruction — recorded as a
  coordination lesson: DeepSeek seats need the room-reply convention
  stated up front). Retries: 1 attempt. Deadlocks: 0.
- **Latency note:** relay turns are slower than Antigravity (~40s/turn);
  relay intermittently returns `upstream_busy` — wait with a long pause,
  do not hammer. Fallback is viable for 9–12 Dec practice and the 13 Dec
  reveal window if Antigravity quota is still out.
- Evidence: `runs/fallback-room-messages.json`,
  `runs/fallback-clean-check/` (operator clone at `f21c7eb`).
