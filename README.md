# Aawaz — AI-Powered Civic Intelligence Platform for Nepal

Aawaz connects citizens across Nepal's 753 municipalities with local wards and municipal departments. Citizens can report issues via Nepali voice, text, or photos (including offline via IndexedDB + Service Worker), verify neighbourhood reports, and earn Local Heroes XP, while municipal officers triage, map, deduplicate, and resolve incidents.

## Architecture

- **Backend (`backend/`)**: Python 3.12 + **FastAPI** + **Uvicorn**, backed by **SQLite** (`backend/var/aawaz.db`), Pillow image processing (WebP re-encoding + 64-bit dHash), OCHA polygon GPS resolution, and optional Deepgram / Azure Translator / OpenAI-compatible LLM integrations.
- **Frontend (`frontend/`)**: Zero-build static SPA using **HTML, CSS, and vanilla ES-module JavaScript** (`frontend/index.html`, `frontend/static/css/styles.css`, `frontend/static/js/`), self-hosted Leaflet + fonts, and `frontend/sw.js` for offline support.

## Environment Variables

Copy `.env.example` to `.env` if you want to configure external providers:

- `MUNICIPAL_ADMIN_USER` / `MUNICIPAL_ADMIN_PASS`: Municipal Control Panel credentials (defaults to `admin123` / `admin`).
- `DEV_AUTH`: Enables development quick sign-in accounts (`true` in development).
- `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `GOOGLE_REDIRECT_URI`: Optional Google OAuth 2.0 citizen login.
- `AI_API_KEY` / `AI_BASE_URL` / `AI_MODEL` / `AI_VISION_MODEL`: Optional OpenAI-compatible LLM & vision refinement (deterministic English/Nepali rule classification always runs offline/without keys).
- `DEEPGRAM_API_KEY`: Optional Deepgram Nova-3 Nepali (`ne`) speech-to-text.
- `AZURE_TRANSLATOR_KEY` / `AZURE_TRANSLATOR_REGION`: Optional Azure AI Translator for Nepali → English translation.

## Quick Start

```bash
pip install -r requirements.txt
python -m backend.db.seed --demo
python -m backend.main
```

Open **`http://localhost:4000`** (or `http://127.0.0.1:5500/frontend/index.html` via VS Code Live Server while `python -m backend.main` is running).

- **Unified Login Portal**: One sign-in form for citizens and municipal officers using username/email + password, or **Continue with Google**.
- **Built-in accounts**:
  - Test citizen: username `test`, password `test123` → opens the citizen dashboard.
  - Municipal access: username `admin123`, password `admin` → opens the municipal dashboard.
- **Demo accounts** (password `aawaz123` for all): `citizen@aawaz.demo` (citizen), `admin@aawaz.demo` (municipal admin), `officer@aawaz.demo` (municipal officer). Seed with `python -m backend.db.seed --demo` if needed.
- **Public pages**: Explore reports, report details, and the Local Heroes leaderboard can be browsed without signing in; sign-in is requested only when reporting or verifying.

## Tests

```bash
python -m pytest -v
```
