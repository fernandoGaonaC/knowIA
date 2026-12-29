# AGENTS.md — knowIA

Guía para agentes de IA que trabajen o desplieguen este repositorio. knowIA es un monorepo con dos aplicaciones (`Backend/` en FastAPI y `frontend/` en Next.js) y un `compose.yml` en la raíz que orquesta el despliegue completo: Qdrant, Ollama, la inicialización del modelo de embeddings, el backend y el frontend.

## Despliegue automático

Para desplegar o actualizar todo el proyecto, ejecuta **desde la raíz del repositorio**:

Windows (PowerShell):

```powershell
.\scripts\deploy.ps1
```

Linux / macOS / Git Bash:

```bash
bash scripts/deploy.sh
```

Opciones disponibles en ambos scripts:

- `-SkipBuild` / `--skip-build`: no reconstruye las imágenes (útil si solo cambiaron variables de entorno).
- `-Pull` / `--pull`: descarga las imágenes base (`qdrant`, `ollama`) antes de levantar.
- `-TimeoutSeconds N` / `--timeout N`: segundos máximos de espera de salud (por defecto 300; también `DEPLOY_TIMEOUT_SECONDS` en Bash).

El script es idempotente y ejecuta el flujo completo:

1. Comprueba que Docker y Docker Compose v2 estén disponibles y que el daemon esté activo.
2. Valida que exista `.env` en la raíz y que `GITHUB_APP_CLIENT_ID` y `GITHUB_APP_CLIENT_SECRET` tengan un valor real (nunca imprime valores).
3. Crea `BASE_DOCUMENTAL_DIR` (`../BaseDocumental` por defecto) y su subcarpeta `desarrollo/` si no existen.
4. Ejecuta `docker compose up -d --remove-orphans --build`.
5. Espera a que `qdrant` esté `running`, `ollama-init` termine con código 0 y `modelo`, `backend` y `frontend` estén `healthy`.
6. Ejecuta smoke tests:
   - `http://localhost:8000/` → HTTP 200 con JSON de estado.
   - `http://localhost:3000/` → HTTP 200.
   - `http://localhost:6333/readyz` → HTTP 200.
   - `http://localhost:11434/api/tags` → contiene el modelo `nomic-embed-text`.
7. Si algo falla, muestra `docker compose ps` y los logs de los servicios y termina con código distinto de 0.

### Reglas para el agente que despliega

- Usa el script de despliegue; no ejecutes `docker compose up` a mano salvo para depuración puntual.
- Comprueba el código de salida del script. Si falla, lee los logs que imprime antes de reintentar.
- Nunca imprimas, muestres ni commitees el contenido de `.env` ni secretos. No inventes credenciales.
- Si falta `.env`, indícalo al usuario y pide que lo cree desde `.env.example` y complete los secretos; no lo crees con valores inventados.
- No ejecutes `docker compose down -v` ni borres volúmenes sin confirmación explícita del usuario (`qdrant_data`, `ollama_data`, `backend_data`, `backend_logs` contienen datos persistentes).
- No cambies `compose.yml` ni los puertos para "hacer que funcione" sin avisar; primero diagnostica con `docker compose ps` y `docker compose logs`.
- Después de un despliegue exitoso, informa de las URLs verificadas y de cualquier advertencia (por ejemplo, variables opcionales ausentes).

### Requisitos previos

- Docker Desktop / Docker Engine en ejecución con Docker Compose v2.
- Archivo `.env` en la raíz (plantilla en `.env.example`).
  - Obligatorias: `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET`.
  - Recomendadas: `FRONTEND_URL`, `BACKEND_URL`, `REDIRECT_URI`, `NEXT_PUBLIC_API_URL`, `QDRANT_API_KEY`, `BASE_DOCUMENTAL_DIR`.
- Puertos libres: `3000` (frontend), `8000` (backend), `6333` y `6334` (Qdrant), `11434` (Ollama).
- Conexión a Internet la primera vez (build de imágenes y descarga del modelo `nomic-embed-text`).

### Operación y diagnóstico

```powershell
docker compose ps                      # estado y salud de los contenedores
docker compose logs -f backend frontend
docker compose stop                    # detener sin borrar contenedores
docker compose down                    # bajar conservando volúmenes
```

Para reconstruir solo un servicio tras cambiar su código:

```powershell
docker compose up -d --build backend
docker compose up -d --build frontend
```

### Notas críticas

- `Backend/docker-entrypoint.sh` debe conservar finales de línea LF. `.gitattributes` fuerza `*.sh eol=lf` y `Backend/Dockerfile` normaliza CRLF en el build; no reviertas esos cambios.
- `NEXT_PUBLIC_API_URL` se inyecta como build arg en la imagen del frontend: si cambia, reconstruye el frontend (el script lo hace si no usas `--skip-build`/`-SkipBuild`).
- `API_URL=http://backend:8000` es la URL interna servidor Next.js → backend dentro de la red de Docker; no la cambies por `localhost`.
- El backend usa la red interna de Docker para Qdrant (`http://qdrant:6333`) y Ollama (`http://modelo:11434`). `QDRANT_URL` y `OLLAMA_BASE_URL` del `.env` son para ejecución local sin contenedores.
- Volúmenes persistentes: `qdrant_data`, `ollama_data`, `backend_data` (`/app/data`), `backend_logs` (`/app/logs`). `BASE_DOCUMENTAL_DIR` se monta en `/BaseDocumental` y las actas de Obsidian se leen en `/BaseDocumental/desarrollo`.
- El login usa GitHub OAuth (`GITHUB_APP_*`); el chat usa el token del usuario autenticado con Copilot SDK (el runtime se pre-descarga en la imagen del backend).

## Desarrollo local

- Backend: instrucciones y convenciones en [`Backend/AGENTS.md`](Backend/AGENTS.md).
- Frontend: instrucciones y convenciones en [`frontend/AGENTS.md`](frontend/AGENTS.md).
- Reglas generales adicionales para Copilot: [`.github/copilot-instructions.md`](.github/copilot-instructions.md).
- Configuración del proyecto y uso: [`README.md`](README.md).

Pruebas rápidas:

```powershell
# Backend (desde Backend/)
python -m unittest discover -s tests
python -m unittest discover -s tests -p "test_chat_orquestador.py"

# Frontend (desde frontend/)
npm run lint
npm run build
```
