# Suhbatdosh — AI operations service for call centres

Suhbatdosh is a full-stack AI service for training centres and call centres.
Recorded-call analysis was the first task; the platform is built to host several
tasks under one organization account, staff/client directory, dashboard and
notification layer.

## Features

- **Call analytics** — transcription, scorecards, coaching points, evidence quotes
- **Live voice operator** — real-time Gemini Live voice sessions (`ico/`)
- **Telegram** — bot UI, inquiry reading, digests, alert delivery
- **Clients & admissions** — lead extraction, pipeline stages, test scheduling
- **Rubrics & escalation** — configurable scoring, AI-routed problem alerts
- **Desktop app** — Linux/Windows Tauri builds with GitHub-based auto-update
- **Multi-tenant roles** — admin, supervisor (`yonalish`), manager, receptionist

## Tech Stack

- **Frontend:** React + TypeScript + Vite + Tailwind CSS + shadcn/ui
- **Backend:** FastAPI + Python (Gemini API, SQLite)
- **Database:** SQLite
- **Other:** Gemini AI, yt-dlp, ffmpeg

## Quick Start

### Prerequisites

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Node.js 18+ and npm
- ffmpeg

### Installation

```bash
# Clone the repository
git clone <repo-url>
cd Suhbatdosh

# Copy environment template and configure secrets
cp backend/.env.example backend/.env
# Edit backend/.env with your API keys

# Ensure run.sh is executable
chmod +x run.sh

# Start both frontend and backend
./run.sh
```

### Access

- **Frontend (dev):** http://localhost:5173
- **Backend API:** http://localhost:8123
- **API Docs:** http://localhost:8123/docs

### First Login

No account exists until you set one. Add to `backend/.env` before first run:

```
ADMIN_EMAIL=you@yourcompany.com
ADMIN_PASSWORD=<a strong password>
```

That admin is created once, on an empty database. The app never seeds demo
accounts, demo clients or demo calls — every record is real.

## Project Structure

```
Suhbatdosh/
├── backend/          # FastAPI backend application
│   ├── app/          # Python source code
│   ├── pyproject.toml
│   └── uv.lock
├── frontend/         # React + Vite frontend
│   ├── src/          # TypeScript source code
│   ├── components.json
│   └── package.json
├── data/             # SQLite DB and audio artifacts (gitignored)
├── logs/             # Application logs (gitignored)
├── run.sh            # One-command launcher
└── .env              # Environment variables (gitignored)
```

## Running

```bash
# Start on localhost only
./run.sh

# Start accessible on LAN
./run.sh --netLAN

# Stop servers
./run.sh --stop
```

## Desktop app & auto-update

`src-tauri/` builds Linux (AppImage/deb) and Windows (NSIS/MSI) installers that
bundle a PyInstaller copy of the backend. The web/server deployment does not use
the updater.

Desktop builds check GitHub Releases for a new version once at startup and then
hourly, and offer an "Install & restart" prompt. For this to work:

1. Generate a signing keypair once:
   `cargo tauri signer generate -w ~/.tauri/suhbatdosh.key`
   (the public key goes into `src-tauri/tauri.conf.json`; never commit the private key).
2. Add repo secrets `TAURI_SIGNING_PRIVATE_KEY` (private key content) and
   `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` (empty if the key has no password).
3. Tag a commit `v<version>` matching `src-tauri/tauri.conf.json` and push it.
   The desktop workflow signs the installers, publishes them, and generates a
   single `latest.json` manifest that the app reads.

Local `tauri build` also needs `TAURI_SIGNING_PRIVATE_KEY` in the environment.
If the private key is lost, users of already-installed builds cannot be updated.

## License

MIT
