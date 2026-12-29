# Copilot Instructions

knowIA is a Spanish-language AI chatbox monorepo. The frontend and backend are separate applications; `compose.yml` defines their shared local services.

## Build, test, and lint

Run frontend commands from `frontend/`:

```sh
npm run dev
npm run build
npm run lint
npx eslint app/chat/page.tsx
```

The last command lints one file; substitute the path to the file being changed.

Run the API from `Backend/` after installing its pinned dependencies with `pip install -r requirements.txt`:

```sh
python -m uvicorn app.main:app --reload
python -m unittest discover -s tests
python -m unittest discover -s tests -p test_chat_orquestador.py
```

Start local infrastructure from the repository root with `docker compose up -d qdrant`. The repository-root `.env` supplies backend, frontend, and Compose settings; never commit or print its values.

## Deployment

Deploy the complete stack from the repository root with the idempotent script:

```powershell
.\scripts\deploy.ps1   # Windows/PowerShell
```

```sh
bash scripts/deploy.sh    # Linux/macOS/Git Bash
```

The script checks Docker/Compose, validates `.env` (requires `GITHUB_APP_CLIENT_ID` and `GITHUB_APP_CLIENT_SECRET`), prepares `BASE_DOCUMENTAL_DIR`, runs `docker compose up -d --remove-orphans --build`, waits for healthy services, and smoke-tests `http://localhost:8000/`, `http://localhost:3000/`, `http://localhost:6333/readyz`, and Ollama's `nomic-embed-text` model. On failure it prints container status and logs and exits non-zero. Treat its exit code as authoritative; do not bypass the script or run `docker compose down -v` without explicit user confirmation. See `AGENTS.md` (root, `Backend/AGENTS.md`, `frontend/AGENTS.md`) for details.

The Copilot SDK path needs the GitHub Copilot CLI available (`copilot --version`); install `@github/copilot` or point `COPILOT_CLI_PATH` at the binary. Local embeddings still need Ollama with `nomic-embed-text`.

## Architecture

- `Backend/app/main.py` mounts the user, document, and chat routers and configures local frontend CORS. Routers in `app/api/` translate HTTP/WebSocket requests to service calls; business operations live mainly under `app/service/`.
- Document uploads go through `service/Documentos.py`: MarkItDown extracts text from supported files, `service/chunker.py` splits it, `rag/embeddings.py` creates local Ollama embeddings, and `service/vector_store.py` stores chunks in Qdrant. Collections are separated by normalized area, embedding model, and vector dimension.
- Both `POST /chat` and `/chat/ws` in `api/chat.py` delegate to `app/services/consulta.py` (`consultar` / `consultar_stream`), which invokes the single LangGraph flow in `app/agents/orquestador/`. The consultor node retrieves relevant chunks from Qdrant deterministically, and the graph routes the grounded answer through the clasificador, condensador, escritor (LCEL chain) and diseñador Mermaid nodes according to the response type. The flow uses the custom `ChatGitHubCopilot` model (`app/core/config_local.py`), backed by the GitHub Copilot SDK; `POST /chat` preserves `session_id` for conversation continuity.
- Collaborator records use SQLite in `service/usuarios.py`; API schemas and models are in `app/schemas/` and `app/models/`.
- `frontend/app/` contains Next.js App Router route shells. Feature UI lives in `src/presentation/`, use cases in `src/application/`, feature contracts/types in `src/domain/`, and HTTP/WebSocket adapters in `src/infrastructure/`. `src/composition.ts` wires use cases to adapters.

## Repository-specific conventions

- Backend identifiers and user-facing messages are predominantly Spanish. Preserve the existing domain vocabulary and route conventions when extending features.
- Keep FastAPI routes thin and put document processing, storage, and other use-case logic in the service layer. Translate expected external-service failures into the existing domain/HTTP error patterns.
- Keep the frontend boundaries intact: presentation calls application use cases, which depend on domain contracts; infrastructure implements those contracts and is wired in `src/composition.ts`.
- Backend and frontend configuration is loaded from the repository-root `.env`; frontend API calls use `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`). GitHub Models and Qdrant endpoints/models are configurable through that shared environment.
- `Backend/requirements.txt` pins dependencies with `==`; preserve exact pins when changing that manifest.
- Before changing frontend code, read the relevant guide under `frontend/node_modules/next/dist/docs/`. Next.js 16 has breaking changes, and `frontend/AGENTS.md` is generated again by `next dev`; retain its generated guidance block.
