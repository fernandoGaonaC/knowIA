# AGENTS.md — Backend

API FastAPI de knowIA. Se ejecuta en el contenedor `knowia_backend` definido en el `compose.yml` de la raíz, junto a Qdrant, Ollama y el frontend.

## Despliegue

El despliegue completo se hace **desde la raíz del repositorio** con el script idempotente:

Windows (PowerShell):

```powershell
.\scripts\deploy.ps1
```

Linux / macOS / Git Bash:

```bash
bash scripts/deploy.sh
```

El script valida requisitos y `.env`, construye y levanta los contenedores, espera a que el backend esté `healthy` y verifica `http://localhost:8000/`.

Para reconstruir/desplegar solo el backend tras cambios de código:

```powershell
# desde la raíz
docker compose up -d --build backend
docker compose logs -f backend
```

### Cómo funciona el contenedor

- Imagen basada en `python:3.14-slim` (`Backend/Dockerfile`).
- `ENTRYPOINT ["/app/docker-entrypoint.sh"]`: espera hasta 60 s (`QDRANT_WAIT_SECONDS`) a que `QDRANT_URL/readyz` responda y luego ejecuta `exec "$@"`.
- `CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]`.
- Healthcheck del compose: `GET http://localhost:8000/` debe responder 200 (`{"status": "ok"}`).
- Dependencias de arranque en compose: `qdrant` iniciado y `ollama-init` completado con éxito (descarga `nomic-embed-text`).
- Variables relevantes inyectadas por compose (no las dupliques en un `.env` dentro de `Backend/`):
  - `QDRANT_URL=http://qdrant:6333`
  - `OLLAMA_BASE_URL=http://modelo:11434`
  - `BASE_DOCUMENTAL_DIR=/BaseDocumental` (bind mount desde el host)
  - `OBSIDIAN_ACTAS_DIR=/BaseDocumental/desarrollo`
  - `FRONTEND_URL`, `BACKEND_URL`, `REDIRECT_URI`, `FRONTEND_AUTH_REDIRECT`, `CORS_ORIGINS`, `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET`, `QDRANT_API_KEY`
- Volúmenes: `backend_data` → `/app/data`, `backend_logs` → `/app/logs`, y el bind mount `${BASE_DOCUMENTAL_DIR:-../BaseDocumental}` → `/BaseDocumental`.

### Reglas y advertencias

- **No conviertas `docker-entrypoint.sh` a CRLF.** Debe usar LF; `.gitattributes` (`*.sh text eol=lf`) y el `sed` del `Dockerfile` lo protegen. Si el entrypoint tiene CRLF, el contenedor falla con `exec /app/docker-entrypoint.sh: no such file or directory`.
- La configuración se lee del `.env` de la raíz del repositorio; no crees `.env` en `Backend/`. Nunca imprimas ni commitees secretos.
- Si un cambio requiere nuevas dependencias, actualiza `requirements.txt` manteniendo los pines exactos `==`.
- Tras cambios de código, reconstruye la imagen del backend (o ejecuta el script de despliegue) antes de dar el despliegue por bueno.
- El chat usa el token GitHub del usuario autenticado con el Copilot SDK (`github-copilot-sdk`), con `use_logged_in_user=False`; el runtime del CLI se pre-descarga en el build (`python -m copilot download-runtime || true`).
- El backend escribe SQLite y documentos en `/app/data` y logs en `/app/logs`; no borres esos volúmenes en un despliegue normal.

## Desarrollo y pruebas locales

```powershell
cd Backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m uvicorn app.main:app --reload

python -m unittest discover -s tests
python -m unittest discover -s tests -p "test_chat_orquestador.py"
```

Sin Docker en el host necesitas Qdrant (`http://localhost:6333`) y Ollama (`http://localhost:11434`) con `nomic-embed-text` usando los valores del `.env` raíz.

Arquitectura y convenciones detalladas: [`.github/copilot-instructions.md`](../.github/copilot-instructions.md) y [`README.md`](../README.md).
