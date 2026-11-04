# Copilot Instructions

knowIA is an AI-agent chatbox system (Spanish-language project). It is an early-stage monorepo: a FastAPI backend and a Next.js frontend, intended to be run together via `compose.yml`.

## Layout

- `Backend/` — Python FastAPI service. Only `requirements.txt` exists so far (FastAPI, Pydantic 2, Uvicorn, OpenTelemetry API); no app code, tests, or linter config yet. `Backend/.venv` is a local virtualenv (Python 3.14) — don't edit or search inside it.
- `frontend/` — Next.js 16 (App Router, `app/` directory), React 19, TypeScript, Tailwind CSS 4.
- `compose.yml`, `Backend/Dockerfile` — currently empty placeholders; `frontend/Dockerfile` also exists.

## Commands

Frontend (run from `frontend/`):

```
npm run dev      # dev server
npm run build
npm run lint     # eslint (flat config in eslint.config.mjs)
```

No test runner is configured yet.

Backend (run from `Backend/`):

```
python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload     # once an app module exists; adjust to the actual entrypoint
```

## Conventions

- **Next.js version warning:** `frontend/AGENTS.md` states this Next.js version has breaking changes versus common training data. Read the relevant guide in `frontend/node_modules/next/dist/docs/` before writing frontend code, and heed deprecation notices. `next dev` re-adds that AGENTS.md block automatically; commit it rather than removing it.
- `requirements.txt` uses fully pinned (`==`) versions, including transitive dependencies; keep it pinned.
