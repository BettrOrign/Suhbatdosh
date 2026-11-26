# AGENTS.md — Suhbatdosh (a.k.a. ViaCall repo dir)

Read this before touching anything. It is the map of the codebase.

## What the product is

**Suhbatdosh** is an AI operations service for training centres / call centres in
Uzbekistan. **Call analytics is the first and currently deepest task, not the whole
product** — the product is going to be a multi-task service. Think: one org account,
one staff/client directory, one dashboard and notification layer, with several AI
tasks attached to it. Tasks already present alongside recorded-call analysis:

- recorded-call scoring & coaching (the flow below),
- live voice operator (`ico/` — real-time Gemini Live),
- Telegram inquiries and message reading (`telegram_bot.py`, `telegram_reader.py`),
- client/admissions pipeline driven by `analysis.lead_extraction`,
- configurable rubrics and problem escalation to the right staff member.

**Design consequence:** do not assume every future input is a recorded call, and do
not build a new task as a separate silo. Reuse `org_id` scoping, roles, notifications,
clients/users and the Uzbek AI prompt contract.

The call task today: **Zadarma PBX records a call → Suhbatdosh downloads it →
transcribes (Gemini, or locally in private mode) → Gemini scores & coaches →
dashboard + Telegram show the result.**

The business pitch for that task: a manager or receptionist takes a call, the
centre wants to find *where the rep lost the client* (a "flaw" / nuqson) and fix it
fast. So the unit of value is the **scorecard + coaching points**, not the transcript.

Language reality: UI is `uz` + `en`. **All AI prompts are Uzbek** and instruct the
model to answer in Uzbek, even for Russian-language calls. Keep that contract.

## Target architecture (decided direction — cloud-first SaaS)

This is the direction, not the current state. Read it before designing new features.

**Deployment truth:** Suhbatdosh is primarily a **cloud service** that gives each
company its own isolated container/tenant. The Tauri desktop build is either a
*local mode* for one company or an *on-prem package* for enterprise — not a third
competing architecture. Web/server and desktop must converge on the same tenant code.

**Two planes, two dashboards:**

- **Control plane (operator only, not built yet)** — what *we* run: create/suspend
  companies, set plan and quotas, see usage/cost/health, roll out versions, feature
  flags, keys, audit, backup/restore. No customer ever sees this.
- **Tenant / data plane** — what a company buys: the current app (`Analytics`,
  `Calls`, `Clients`, `Users`, `Rubrics`, `Escalations`, `Settings`). The **company
  admin is the leader of that company** and has full rights inside it.

Three role levels, never two: platform operator → company admin → employees /
supervisors / receptionists.

**Tenant abstraction to build toward:** every tenant has `id`, `slug`, `plan`,
`status`, `db_path`, `data_dir`, `limits`, and its own memory — `org_profile`,
`bot_settings`, `rubrics`, clients, transcripts/audio, telegram rows, tags,
`ico/knowledge.md`, audit log. Everything resolves through a `TenantContext`.
Today these are mostly `org_id` rows in one SQLite file with absolute paths into a
shared `data/audio` — that is level 1 below, not a real container. **Verified
Phase 0 gaps:** `ico/knowledge.md`, `ico/prompt.md`, `ico/org_profile.json` and
`ico/school.db` are **global** files (not per-tenant); `youtube.py:158` and
`telegram_reader.py:26,38,89` anchor to `org_id=1`; `audio.resolve_audio_path`
falls back to a shared directory by filename. `test_phase0_fixes.py` has one narrow
two-org purge test, not an isolation suite.

**Isolation levels (Zukko-style services offer these as plans):**
1. row-level `org_id` — where we are; one missing `WHERE` leaks data
2. schema-per-tenant — stronger, still one DB
3. DB/file + storage dir per tenant — real boundary, cheap backup/export/delete
4. container/pod per tenant — own process, volume, CPU/RAM limits; enterprise/on-prem

Target: introduce the tenant abstraction now so 1→3 is configuration, not a rewrite;
reserve 4 for enterprise. Control is achieved by **metering + enforced quotas +
audit + staged rollout**, not by one big settings screen.

**What must be true for real isolation:**
- every SQL read/write scoped by `org_id`; every job carries `org_id`
- every file/audio/knowledge path namespaced by tenant
- every AI prompt uses that tenant's profile/knowledge; no global prompt file
- auth tokens carry the tenant; cross-tenant resource IDs rejected on *every* endpoint
- quotas enforced centrally (tokens, storage, minutes, seats) so one company cannot
  drain the shared AI budget
- every action lands in `audit_logs`
- a test suite proves isolation: create org A + org B, assert A cannot read B anywhere

**Roadmap:**
- Phase 0 — cloud-first is the truth; desktop becomes local/on-prem packaging.
- Phase 1 — tenant boundary: `TenantContext`, tenant-scoped storage, isolation tests.
  **Write the isolation test suite first** — it tells us how far we actually are.
- Phase 2 — control plane: provisioning, plans/limits, usage metering, operator UI.
- Phase 3 — per-tenant DB file + volume; containers for enterprise tier.
- Phase 4 — billing, staged rollouts, observability, backup/restore, data residency
  (Uzbek clients care about this).

## Agent orchestration (how subagents are supervised)

The primary `build` agent is the **lead**. Subagent output is a proposal, not proof.

- Lead owns planning, scope, integration, `AGENTS.md` / `README.md` / workflows,
  and the final decision. Subagents never edit those, and never edit another
  agent's area. No two agents edit the same file in one round.
- Project subagents live in `.opencode/agents/` with distinct models: `backend`
  (FastAPI/SQLite/AI pipeline), `frontend` (React/TS/i18n), `checker` (read-only
  verification + isolation/security audit).
- Every delegation states: files in scope, acceptance criteria, and the exact
  verification command. Every agent returns the same handoff shape: **task, files
  changed, verification result, risks found, follow-ups for other agents**.
- Nothing is "done" until `checker` has run the verification stack and reported no
  critical finding in its area. The lead independently inspects the diff and
  re-runs the decisive command before accepting a claim.
- Conflicting findings are resolved by the lead and the decision is recorded here.
  Architecture/convention changes must be written back into `AGENTS.md` in the
  same round as the code.

## Repo layout

```
backend/          FastAPI + SQLite + Gemini + python-telegram-bot
  app/
    main.py       App assembly + lifespan + admin bootstrap + SPA static serving
    api.py        /api/calls + /api/stats  (the core read/write surface)
    db.py         All SQL + init_db() migrations + analytics queries (2567 lines)
    auth.py       PBKDF2 passwords, sessions, get_current_user, require_role
    crypto.py     Fernet encryption for secrets at rest (SECRET_ENCRYPTION_KEY)
    analysis.py   Gemini scoring → CallAnalysis pydantic schema
    prompts.py    SCORING_SYSTEM_PROMPT (Uzbek). Add new prompts here.
    transcribe.py Mode-aware transcription → transcript + segments (Gemini or local)
    local_stt.py  Thin adapter over local-stt/gigaam.py — availability + fallback
                  reasons only. The model lives in local-stt/, loaded by path.
    live.py       Old Gemini Live streaming path — ORPHANED. The live path is ico/.
    audio.py      ffmpeg normalisation to 16k mono WAV + stereo speaker assignment
    zadarma.py    Zadarma REST client (HMAC-SHA1 signing)
    escalation.py Gemini picks the most competent employee for a bad call
    notifications_dispatcher.py  Gmail/SMTP + Telegram alert delivery
    job_queue.py  Persistent SQLite-backed transcribe/analyze worker (started in lifespan)
    telegram_reader.py  Telegram message polling
    ico/          Live voice operator: engine.py, ai_operator.py, school_db.py, prompt.md
    routes_*.py   auth, clients, ico, ingest, managers, notifications, rubrics,
                  settings, sources, telegram, zadarma
    telegram_bot.py  1671 lines: full Telegram UI + APScheduler digests
    reports.py    Telegram text report formatters (consumed only by the bot)
    youtube.py    yt-dlp ingestion
  config.yaml     Non-secret defaults. env (.env) always wins. See config.py:_resolve
frontend/         Vite 8 + React 19 + TS + Tailwind v4 + shadcn/ui
  src/lib/        api.ts (single fetch wrapper, cookie+CSRF auth), auth.tsx, types.ts, format.ts
  src/pages/      Analytics, EmployeeHome, MyTasks, Profile, Signup, AcceptInvite,
                  Calls, CallDetail, Clients, ManagersList, ManagersDirections,
                  ManagersAdmin, Users, Login, Settings, Telegram, Escalations, Rubrics
  src/i18n/       i18n.tsx + translations.ts (flat dotted keys, en/uz, symmetric)
src-tauri/        Tauri 2 desktop shell (Rust) for Linux + Windows, embeds the
                  PyInstaller backend sidecar. See "Desktop app" below.
.github/workflows/  ci.yml (backend+frontend+Rust check), build-desktop.yml (installers)
nginx/            suhbatdosh.conf, suhbatdoshai.conf (prod vhosts)
run.sh            One-command launcher. ./run.sh | --netLAN | --stop
```

Runtime dirs are **gitignored**: `data/` (SQLite + audio + pcm), `logs/`.

## Running it

```bash
cp backend/.env.example backend/.env   # set GEMINI_API_KEY at minimum
./run.sh                               # backend :8123, vite :5173
./run.sh --stop
```

- Backend serves `frontend/dist` too, so `:8123` alone is a working app.
- Vite proxies `/api` → `127.0.0.1:8123` (`frontend/vite.config.ts:14`).
- Lint: `cd frontend && npm run lint` (oxlint). Typecheck: `npm run build`.
- Backend tests: `cd backend && uv run pytest` (106 tests, `TestClient`).
- Offline-STT tests are a **separate** suite outside `testpaths`:
  `cd local-stt && ./.venv/bin/python -m pytest tests` (20 tests, no weights needed —
  they inject a fake `decode`). Run both; backend `pytest` will not see them.
- Private-mode STT needs `sherpa-onnx` **and** `sherpa-onnx-core` (the latter ships
  the native `.so` the former dlopens — installing only `sherpa-onnx` gives a
  confusing `ImportError: /usr/lib/libonnxruntime.so: version VERS_1.28.2 not found`).

## Data model (db.py)

19 tables, no ORM, raw sqlite3 with a thread-local connection (`db.py:21`), WAL on.
Multi-tenant: `org_id` scopes users, clients, calls, tags, invites, settings,
telegram rows, rubrics, escalations and jobs. Count comes from
`grep -c 'CREATE TABLE IF NOT EXISTS' backend/app/db.py` — re-check after migrations.

- `organizations`, `org_settings`, `users`, `invites`, `login_attempts`, `sessions`.
- `users` — `role ∈ {admin, manager, receptionist, yonalish}`. `yonalish` = supervisor
  ("Masul" in the UI). Also holds `api_token`, `sip_extension`, `job_title`,
  `department`, `skills`, `supervisor_id` (used by escalation routing).
- `calls` — the hub. `audio_path` is an **absolute** string path into `data/audio`.
  `transcript`, `segments`, `analysis`, `source_meta` are **JSON text columns**.
  `call_type ∈ {manager, receptionist}`. `source_type ∈ {upload, ingest,
  telegram_voice, telegram_audio, telegram_video, youtube, zadarma}`.
  `problem_status ∈ {none, open}` — set from score < 50 or `coach_decision=ESCALATE`.
- `clients` — customer records, `manager_id` owner, plus admissions fields
  (`student_grade`, `test_date`, `test_location`, `pipeline_stage`) filled from
  `analysis.lead_extraction`.
- `notifications`, `escalations` — in-app bell/action items and routed problem alerts.
- `telegram_users`, `telegram_messages`, `tags`, `call_tags`, `youtube_whitelist`,
  `bot_settings`, `rubrics`, `audit_logs`, `jobs` (persistent work queue).

Migrations: **no Alembic**. `db.init_db()` does `CREATE TABLE IF NOT EXISTS` then
`PRAGMA table_info` + `ALTER TABLE ADD COLUMN`. To add a column, append an ALTER in
`init_db()` — `db.py:176-200` is the pattern. **ALTER-only**: you cannot rename,
retype, or drop anything.

## The pipeline (the thing you'll break if careless)

Ingest (upload / ingest API / Zadarma sync / Zadarma webhook / Telegram / YouTube /
Telegram reader) → `_process_call` (api.py:24) → `_analyze_call` (api.py:81).

There are two ways to start those two tasks:
- `job_queue.enqueue_call_pipeline()` writes `transcribe_call` + `analyze_call` rows
  into the `jobs` table; the worker started in `main.py:116` claims and runs them.
  Used by Zadarma sync/webhook (`routes_zadarma.py`) and YouTube (`youtube.py`).
- `BackgroundTasks` / raw threads, used by upload and reanalyse endpoints.

**Any new ingest path must spawn both tasks, or the call hangs in `queued`.**

Status flow:
`queued → transcribing → transcribed → analyzing → done | error`

- `_process_call`: `Transcriber().transcribe_wav()` via `asyncio.run(wait_for(…,120))`,
  3 retries with 2/4/8s backoff on 503/429/UNAVAILABLE.
- **Processing modes.** `bot_settings.processing_mode` is `online` (default) or
  `private`. `private` transcribes audio locally with GigaAM — `local_stt.py`
  is only an adapter; the implementation is `local-stt/gigaam.py`, loaded by
  path via `config.LOCAL_STT_IMPL_PATH` (weights via `LOCAL_STT_MODEL_DIR`,
  default `local-stt/model`). Audio never leaves the machine, but the
  **transcript still goes to Gemini** for analysis. If the local model is
  unusable it logs a warning and falls back to Gemini — a call never hangs.
  Read/written via `GET|PATCH /api/settings` (`routes_settings.py`).
  `Transcriber`'s Gemini client is built lazily for exactly this reason.
- **Local segments carry timings.** The GigaAM path returns `turns`
  (`start`/`end`/`text` per speech region, found by energy VAD, stitched across
  the 90 s chunk windows), so private-mode `calls.segments` rows have
  `start`/`end`. The Gemini path does not, so both are optional — see the
  `Segment` type and `CallDetail`'s `TranscriptView`.
- `_analyze_call`: polls up to 30×1s for a transcript, then `Analyzer().analyze()`
  (60s timeout, 5 retries), then a **second** Gemini call `extract_action_items` that
  fans out into `notifications` rows. On success the call's `name` is overwritten by
  the LLM's `topic`. It also sets `problem_status=open` when `overall < 50` or
  `coach_decision=ESCALATE`, enriches the linked client from `lead_extraction`, and
  calls `escalation.evaluate_and_escalate_call()` (wrapped in try/except so a failed
  alert never fails the analysis).
- **`escalation.py`**: for a low score / `ESCALATE` / `uncertain` outcome, Gemini reads
  the org staff directory and picks the most *competent* person — e.g. a principal
  rather than the teacher who failed — then `notifications_dispatcher.py` sends
  Gmail/SMTP and Telegram alerts. Gated by `notification_settings.auto_escalate_enabled`
  and `escalation_score_threshold`.
- **`routes_rubrics.py`**: admin/supervisor-defined weighted rubrics with evidence
  quotes (`evidence_quotes`, `rubric_scores` in the analysis JSON) and audit logs.
- **`routes_ico.py` + `ico/`**: Gemini Live voice operator over WebSocket. This is the
  real-time path; `live.py` is the old orphan. Settings live in `data/ico/settings.json`.

**Org profile grounds the prompts.** `bot_settings["org_profile"]` (JSON:
name / direction / services / rules / flaws / metrics / summary /
custom_instructions) is injected into the scoring system prompt on every
analysis (`prompts.scoring_system_prompt`). Filled from the Settings page or
the Telegram admin wizard (`/org` — bot interviews the admin, Gemini
normalizes the Q&A into the profile; raw answers are saved if Gemini fails).
The Settings page also has a "find automatically" mode:
`POST /api/settings/org/search` grounds Gemini in Google Search and returns a
**proposal** (profile + sources) that is only persisted when the admin
confirms it.
The Settings page toggles are all real: `flags` (punctuation / speaker_labels /
problem_alerts / gpu) and `retention_days` persist in `bot_settings` and change
pipeline behaviour live (`transcribe._transcribe_prompt`, notification gating in
`_analyze_call`, `local_stt.load` provider, hourly `_retention_worker` in
`main.py`). `POST /api/calls/reanalyze-all` re-scores analysed calls under the
current rules; `POST /api/settings/purge-audio` runs the retention purge now.
- Telegram still uses a throwaway `ThreadPoolExecutor(max_workers=2)` per message;
  upload/reanalyse use `BackgroundTasks`. `_analyze_call` just waits for transcription,
  so both tasks must always be started together.

Each task constructs its own `Transcriber()`/`Analyzer()` because the async genai
client cannot cross `asyncio.run()` loops (see the comment at `api.py:20`).

### Tests

`cd backend && uv run pytest` — `tests/` uses `TestClient` against the real app with a
temp `DATA_DIR` (set in `conftest.py` before the app import). No demo data is ever
seeded — every user/client/call in a database is real.

## The scorecard contract

`analysis.py:15` `Scorecard` + `analysis.py:44` `CallAnalysis` are passed to Gemini as
a **response_schema**. Changing them changes the persisted JSON shape, which
`ScoreDistributionChart`, `ScorecardView`, `Analytics`, `db.get_problem_calls` and
`db.get_manager_rankings` all read via `json_extract(analysis, '$.scorecard.overall')`.
**If you change a field name, you must migrate `calls.analysis` rows and the SQL.**

Rubric dims: `opening, discovery, objection_handling, value_prop, closing, rapport,
talk_ratio, overall` — all 0-100. Also `rep_share_of_talk` (0-1), `outcome`
(win/likely/uncertain/unknown), `key_metrics[]`, `coaching_points[]`, `next_steps[]`,
`action_items[]`.

Two derived business concepts live in SQL, not code:
- **Problem call** = `overall < 50` (`db.py:860`).
- **Solved vs unsolved problem** = whether `lower(analysis)` contains the Uzbek
  substring `'hal qilindi'` (`db.py:905-915`). That is a string match against
  free-text model output. It is fragile and you should probably replace it with a
  real column — but know that the Xodimlar leaderboard depends on it.

## Zadarma integration

- Credentials: env `ZADARMA_API_KEY` / `ZADARMA_API_SECRET`, falling back to
  `bot_settings` rows `zadarma_api_key` / `zadarma_api_secret` (**plaintext at rest**,
  `routes_zadarma.py:40`).
- `zadarma.py` signs requests: HMAC-SHA1 over `method + params + md5(params)`, hex,
  base64, sent as `Authorization: key:sig`.
- Two entry paths: `POST /api/zadarma/sync` (paginated pull of `GET /v1/statistics/pbx/`,
  admin only) and `POST /api/zadarma/webhook` (Zadarma `NOTIFY_RECORD` push,
  authenticated by the `ZADARMA_WEBHOOK_SECRET` shared secret).
  Both dedupe on `zadarma_call_id` stored in `source_meta`.

## Auth, Multi-Tenancy & Roles

- **Multi-tenant**: `organizations` table scopes `users`, `clients`, `calls`, `tags`,
  `org_settings`, `invites`, `telegram_users`, `telegram_messages`, and `youtube_whitelist`
  via `org_id`. Self-serve company registration (`POST /api/auth/signup`) creates an
  isolated organization + admin owner. Admins can invite teammates via one-time
  `/invite/<token>` links (`POST /api/invites`).
- **Sessions & CSRF**: Browser auth uses `httpOnly` `SameSite=Lax` cookie `sd_session`
  paired with readable `sd_csrf` cookie and `X-CSRF-Token` header validation on
  `POST`/`PUT`/`PATCH`/`DELETE`. Raw session tokens are SHA-256 hashed in the DB
  (`db._hash_token`). `Authorization: Bearer <token>` remains supported for API/CLI/tests.
- **Passwords**: PBKDF2-HMAC-SHA256, 600,000 iters (`pbkdf2$600000$salt$digest`,
  `auth.py`), with transparent rehash of legacy 100k hashes on login and brute-force
  lockout (`login_attempts` table).
- **Role-based workspaces**:
  - `admin` sees the Company Console + Setup Checklist (`Analytics.tsx`), Team & Invites (`Users.tsx`), and Settings.
  - `yonalish` (Supervisor / Mas'ul) sees the Coaching Desk (`Analytics.tsx`) + Managers/Employees leaderboards.
  - `manager` and `receptionist` land on their Personal Workspace (`EmployeeHome.tsx` via `/` and `/my-day`) powered by `GET /api/me/overview`, plus `MyTasks.tsx` (`/tasks`).
  - All roles have `Profile.tsx` (`/profile`) for password updates, active device sessions, and personal upload keys.

## Frontend conventions

- `api.ts` `request<T>()` is the only fetch wrapper. It attaches the bearer token
  from `localStorage['suhbatdosh_token']` and on 401 clears it and fires a window
  `auth:logout` event that `auth.tsx` listens for. Add endpoints there, not inline.
- No React Query / Redux / Zustand. `useState` + `useEffect` + hand-rolled polling
  (Calls every 3s, CallDetail every 10s, NotificationBell every 30s). Match this.
- `tsconfig.app.json` has `noUnusedLocals`/`noUnusedParameters` but **`strict` is OFF**.
  Several pages `as unknown as Client[]` across the user/client type boundary. This is
  why some real bugs typecheck.
- Score thresholds (`≥70` good / `≥40` bad) are hardcoded in ~6 files instead of
  `lib/format.ts`. Prefer `lib/format.ts` for anything new.
- i18n: add keys to **both** `translations.en` and `translations.uz` in
  `i18n/translations.ts`. Keys are flat dotted strings.
- UI is bilingual en/uz; `lib/format.ts:scoreLabel` returns Uzbek unconditionally —
  a known wart, don't propagate it.
- `WavePlayer` is a `forwardRef` exposing `seek(sec)` — the WaveSurfer instance
  lives inside it, so a parent that wants to drive playback (e.g. `CallDetail`
  jumping from a timed transcript turn) must go through that handle.

## CallLens testground (MIT, external clone)

`test_ground/CallLens/` holds a self-hosted clone of `yablokolabs/CallLens`
(conversation intelligence: configurable rubrics, evidence-cited scores, agent
Coach that decides NO_ACTION/COACH/ESCALATE, MCP server). Docker Compose stack
on :3000/:8000. State, licensing notes, UI praise to emulate, and steal-list live
in `test_ground/AGENT_README.md` — read it before touching the testground or
porting its ideas into ViaCall.

## Known landmines — read before you debug

These are real, verified. Fix opportunistically, but don't be surprised by them.

**Security / correctness**
1. ~~`auth.py` / `routes_auth.py` logout never deleted the session~~ — **FIXED**.
   `get_current_user` now uses `Query` for `token` and logout reads the header
   via `auth.session_token_from`.
2. ~~`POST /api/zadarma/webhook` was unauthenticated~~ — **FIXED**. It now
   requires `ZADARMA_WEBHOOK_SECRET` (`X-Webhook-Secret` header, `webhook_secret`
   form field, or `?zd_echo=`). With no secret configured it returns 503.
3. ~~Tag endpoints had no `_check_call_access`~~ — **FIXED**.
4. ~~`GET /api/clients/{id}` had no ownership check~~ — **FIXED**.
5. ~~`/api/stats/*` returned org-wide data to any role~~ — **FIXED**; now
   `admin`/`yonalish` only. Managers must be shown an empty/403 state.
6. ~~Demo seeding was unconditional~~ — **REMOVED**. The seeder script and the
   `_seed_default_users` / `_seed_demo_calls` blocks in `main.py` are gone. The only
   row the app ever bootstraps is the admin from `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
7. ~~CORS was `allow_origins=["*"]`~~ — **FIXED**; now `config.CORS_ORIGINS`
   from the `CORS_ORIGINS` env var (comma-separated, `*` when unset).
8. `api.audioUrl` puts the bearer token in a query string (`api.ts:91`) — leaks into
   logs/history. Unavoidable for `<audio>`, but know it.

**Logic**
9. ~~`_reanalyse_done_calls` re-ran Gemini over the whole DB on every start~~ —
   **FIXED**: one SQL query, capped at 50 per boot.
10. ~~`_match_sip_to_user` did `email LIKE '%<sip>%'` and always returned `None`~~ —
    **FIXED**: `routes_zadarma.py:281` now matches `users.sip_extension` exactly within
    the org, with an email-substring fallback.
11. Zadarma `call_type` is hardcoded `"manager"` (`routes_zadarma.py:249`); client is
    always `None`.
12. `_import_webhook_recording` does an unconditional `time.sleep(45)` per event.
13. Zadarma webhook dedupe is a raw `source_meta LIKE '%id%'` substring match.
14. Zadarma sync sends UTC bounds; Zadarma expects account-local time.
15. ~~YouTube-ingested calls never get processed~~ — **FIXED**: `youtube.py:158` now
    calls `job_queue.enqueue_call_pipeline()`. Same for Zadarma sync/webhook.
16. `transcribe.py:66` hardcodes `language_code = None`, so `calls.language` is always
    NULL from that path even though `live.py` configures `uz-Latn-UZ`/`en-US`.
17. `ManagersAdmin.tsx` calls `api.createClient`/`updateClient` when creating **users**
    (lines 81,84) while delete correctly uses `deleteUser` (171). It also has no role
    guard, and its search filter has an operator-precedence bug (282-287).
18. `ManagersDirections.tsx` casts `User[]` to `Manager[]` (319) so its
    `total_calls`/`avg_score` are `NaN`/undefined.
19. `Users.tsx:39` `ROLES` omits `'yonalish'` — you cannot assign that role in the UI.
20. `Calls.tsx:509-517` — the "slow down polling to 10s" branch is unreachable; it
    polls every 3s forever.
21. `CallDetail.tsx:234-238` — dead "stop polling" block with an empty body.

**Dead code you can delete**
22. `live.py` (old Gemini Live streaming path) is still unreachable — the WebSocket
    endpoint lives in `routes_ico.py`. Do not route new work through `live.py`.
23. `zadarma.py:56` `_request_post` never called. `audio.py:57` `pcm_chunks` never used.
24. `db.list_users_by_role` (`db.py:249`) never called. `db.list_calls(role=...)`
    takes a `role` param it never uses (`db.py:471`).
25. Frontend: 18 API helpers in `api.ts` have zero call sites — tags, YouTube,
    Telegram link, and **the entire Zadarma UI does not exist**.
    `CallTypePieChart.tsx` and `ScoreDistributionChart.tsx` are unused files
    (Analytics reimplements the latter inline).
26. `ManagersList.tsx` / `ManagersDirections.tsx` are ~95% duplicated (~480 lines
    each). `ManagersAdmin.tsx` is a copy-paste of `Clients.tsx`.
27. `/status` Telegram command is advertised in `/help` and `post_init` but never
    registered.
28. `main.py:1018` catch-all `GET /{path}` returns `index.html` for any unmatched
    path, so typo'd API URLs get HTML 200 instead of 404.

## Desktop app (Tauri 2, Linux + Windows) — auto-update

- `src-tauri/` embeds the PyInstaller backend sidecar and, in release builds,
  navigates the webview to the local FastAPI origin so cookies/CSRF/WS share one
  origin. The web/server deployment is unaffected by any of this.
- `tauri-plugin-updater` is registered in the Rust builder. On the frontend,
  `src/components/DesktopUpdater.tsx` is a **no-op unless `isTauri()`** — web builds
  never poll GitHub. On desktop it checks once at startup and then hourly, offers
  a toast with an Install button, then `downloadAndInstall()` + `relaunch()`.
  Windows uses `installMode: passive`.
- Endpoint: `https://github.com/BettrOrign/Suhbatdosh/releases/latest/download/latest.json`.
  Tauri updater signatures are mandatory and cannot be disabled. `pubkey` is in
  `tauri.conf.json`; the matching private key is **not** in the repo — it lives at
  `~/.tauri/suhbatdosh.key` and must be added as the GitHub repo secret
  `TAURI_SIGNING_PRIVATE_KEY` (plus `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`, empty for
  the current key). If that private key is lost, already-shipped installs can
  never receive updates. Set the env var for local `tauri build` too.
- Release tags are `v<version>` and must match the `version` in `tauri.conf.json`.
  `build-desktop.yml` signs artifacts and emits per-OS `latest-linux.json` /
  `latest-windows.json`; `publish-update-manifest` merges them into one
  `latest.json` release asset (it cannot be written by both runners).
- Scripts: `src-tauri/scripts/generate-latest-json.py` and `merge-latest-json.py`
  are desktop-only build tooling; run them with fake `.sig` files when testing.

## Development environment (OpenCode, free inference, agent skills)

Other agents picking up this repo: this is the local setup, not part of the product.

- **OpenCode config**: `~/.config/opencode/opencode.jsonc` defines a `nous` provider
  (`@opencode/ai/providers/openai-compatible`) pointing at
  `http://127.0.0.1:8645/v1` with a dummy bearer (`sk-unused`). Models are
  `nous/hy4-flash`, `nous/step-3.7-flash`, `nous/solar-mini4` — the three
  `:free` (/ $0) rows of the Nous Portal catalog. Do not commit a key there.
- **Where the credentials live**: `hermes proxy start` (Hermes Agent v0.23.3,
  installed at `/opt/hermes-agent`) runs a local OpenAI-compatible passthrough.
  It ignores the client bearer and attaches the real Nous Portal credential from
  `~/.hermes/auth.json`. That token has `expires_in: 3599` — Hermes mints a fresh
  one **every hour** and refreshes on 401, so no API key is needed in OpenCode.
  The proxy is a single point of failure: if it is not running, OpenCode gets a
  connection error. Check with `hermes proxy status`.
- **Direct alternative**: a Nous Portal Free-plan key in `NOUS_PORTAL_API_KEY`
  against `https://inference-api.nousresearch.com/v1` also works with the same
  `:free` model IDs, but requires editing the provider block. Free-plan limits:
  50 RPM / 500k TPM. Portal terms allow training on payloads unless Privacy Mode
  is on — keep Uzbek client-call data in mind.
- **Agent skills**: OpenCode discovers `.opencode/skills/` (project) and
  `~/.config/opencode/skills/` (global); `.agents/skills/` also works. Only each
  skill's name+description is loaded until invoked, so unrelated skills cost
  ~100 tokens each. Skills with `disable-model-invocation: true` are **not**
  advertised to the model — they only load when the user explicitly names them
  (`@handoff`, "use the handoff skill"). Local docs were reviewed and deliberately
  kept minimal; see `skills/` here if present before adding more.
- **Before saying "done"**: run both test suites (backend `uv run pytest`,
  `local-stt` pytest) and `cd frontend && npm run lint && npm run build`.

## Conventions

- Python: module docstrings on route files that mirror the FastAPI `/docs` text
  (see `routes_zadarma.py:1`). Typed signatures. `logger = logging.getLogger("suhbatdosh.<area>")`
  per module. No comments unless the *why* is non-obvious.
- Any new AI prompt goes in `prompts.py` and must request **Uzbek** output.
- New API route → add to the relevant `routes_*.py` (or `api.py` for calls/stats),
  register the router in `main.py`, and add a typed helper to `frontend/src/lib/api.ts`.
- `backend/tests/` now exists (pytest + `TestClient`, temp `DATA_DIR`, no mocks
  beyond monkeypatching Gemini). Add a case there rather than shipping untested.

## Naming note

The repo directory is `ViaCall` but the product is **Suhbatdosh** — every user-facing
string comes from `translations.ts` (`brand.name`). Domains: `suhbatdosh.uz`,
`suhbatdoshai.uz`. Don't get confused by the directory name.