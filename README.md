# knowIA

knowIA es un monorepo en español para consultar documentos mediante chat de IA.
Combina una aplicación Next.js, una API FastAPI, Qdrant, Ollama y GitHub
Copilot. Los documentos se convierten en fragmentos, se buscan por similitud
semántica y se envían como contexto a GitHub Copilot para generar la respuesta.

## Arquitectura

- `frontend/`: interfaz Next.js 16 y App Router.
- `Backend/`: API FastAPI, autenticación OAuth con GitHub y pipeline RAG.
- Qdrant: almacena los embeddings y realiza la búsqueda vectorial.
- Ollama: genera embeddings locales con `nomic-embed-text`.
- GitHub Copilot SDK: genera las respuestas mediante el token del usuario.
- LangGraph: coordina el flujo consultor, escritor y diseñador para el chat
  WebSocket.

Los archivos Markdown de `Backend/data/` se pueden ingerir automáticamente al
iniciar la API si Qdrant no tiene colecciones. También se pueden cargar
documentos desde la interfaz o mediante `POST /documentos/`.

### Últimas contribuciones

- **Automatización de actas de sesiones**: el flujo captura commits, autores,
  ramas y archivos modificados mediante hooks de Git y genera un acta Markdown
  para Obsidian sin bloquear `git commit` ni `git push`.
- **Generación en segundo plano**: el borrador de la sesión se crea durante
  `git push` y un proceso Python independiente intenta redactar el acta con
  GitHub Copilot CLI. El resultado se guarda automáticamente en la bóveda local
  de Obsidian.
- **Agente especializado**: se genera la definición
  `.github/agents/acta-obsidian.agent.md`, con reglas para frontmatter YAML,
  wikilinks y trazabilidad de archivos, ramas y autores.
- **Diseñador de diagramas estabilizado**: el grafo usa salida estructurada
  para Mermaid y puede degradar a una respuesta textual si el diagrama no se
  puede generar.
- **Auditoría y flujo LangGraph**: la arquitectura del chat RAG quedó
  documentada junto con las responsabilidades de clasificación, condensación,
  recuperación, redacción y diseño.

## Requisitos

- Windows, Linux o macOS.
- Python 3.12 recomendado.
- Node.js 20.9 o superior.
- Docker Desktop o Docker Engine con Compose.
- Ollama.
- GitHub Copilot accesible para la cuenta que iniciará sesión.
- GitHub Copilot CLI disponible como `copilot` o configurado con
  `COPILOT_CLI_PATH`.

### Instalar GitHub Copilot CLI desde la consola

La opción recomendada en Windows, Linux y macOS es instalar el paquete oficial
mediante npm:

```powershell
npm install -g @github/copilot
copilot --version
```

Ejecuta Copilot por primera vez y sigue las instrucciones de autenticación que
aparezcan en la terminal:

```powershell
copilot
```

Si prefieres iniciar sesión desde GitHub CLI, instala `gh`, autentícate y agrega
la extensión de Copilot:

```powershell
gh auth login
gh extension install github/gh-copilot
gh copilot -- -h
```

El worker de actas reconoce automáticamente las rutas siguientes:

```text
copilot
gh copilot
code chat
```

No necesitas copiar un token de Copilot al archivo `.env`. Para el chat RAG, la
sesión de Copilot SDK utiliza el OAuth de la GitHub App configurada más abajo.
Para generar actas locales, el worker usa la autenticación de la consola que
haya iniciado sesión en Copilot o GitHub CLI.

Instala Ollama y descarga el modelo de embeddings que usa knowIA:

```powershell
ollama pull nomic-embed-text
```

## Crear y configurar una GitHub App

knowIA no necesita un token personal almacenado en el servidor. Usa el flujo
OAuth de una GitHub App y guarda el access token temporalmente en una cookie
HttpOnly del navegador.

1. Inicia sesión en GitHub y abre
   `Settings > Developer settings > GitHub Apps > New GitHub App`.
2. Completa los datos básicos:
   - **GitHub App name**: un nombre disponible, por ejemplo `knowIA Local`.
   - **Homepage URL**: `http://localhost:3000`.
   - **Callback URL**:
     `http://localhost:8000/auth/github/callback`.
3. En **Webhook**:
   - desactiva **Active**. Para esta aplicación local no se reciben eventos de
     webhook.
4. En **Permissions** deja permisos adicionales según tus necesidades. El flujo
   actual solo consulta el perfil del usuario y no requiere permisos de
   repositorio para iniciar sesión.
5. En **Where can this GitHub App be installed?** elige la opción que permita
   instalarla en tu cuenta o organización durante las pruebas.
6. Pulsa **Create GitHub App**.
7. En la página de la aplicación copia el **Client ID**.
8. En **Client secrets**, pulsa **Generate a new client secret** y copia el
   secreto inmediatamente.
9. Desde la raíz del repositorio, crea `.env` a partir de `.env.example`:

```powershell
Copy-Item .env.example .env
```

Completa los valores de la GitHub App y configura las URLs necesarias:

```dotenv
GITHUB_APP_CLIENT_ID="TU_CLIENT_ID"
GITHUB_APP_CLIENT_SECRET="TU_CLIENT_SECRET"

FRONTEND_URL="http://localhost:3000"
BACKEND_URL="http://localhost:8000"
REDIRECT_URI="http://localhost:8000/auth/github/callback"
FRONTEND_AUTH_REDIRECT="/"
CORS_ORIGINS=""

NEXT_PUBLIC_API_URL="http://localhost:8000"
API_URL="http://localhost:8000"
QDRANT_URL="http://localhost:6333"
QDRANT_API_KEY=""
BASE_DOCUMENTAL_DIR="../BaseDocumental"
OLLAMA_BASE_URL="http://localhost:11434"
OBSIDIAN_ACTAS_DIR=""
```

No confirmes `.env` en Git. El archivo está excluido mediante `.gitignore`.
Backend, frontend y Docker Compose leen la configuración desde este archivo de
la raíz. `BASE_DOCUMENTAL_DIR` acepta una ruta absoluta o una ruta relativa a la
raíz del repositorio.

Para publicar knowIA en otro dominio, reemplaza las URLs públicas de
`FRONTEND_URL`, `BACKEND_URL` y `REDIRECT_URI`, y registra exactamente el mismo
callback público en la GitHub App. Si agregas dominios frontend adicionales,
separalos por comas en `CORS_ORIGINS`.

## Instalación local

### Despliegue completo con Docker

Para construir y levantar todo el proyecto (Qdrant, Ollama, backend y frontend) con
validación de `.env`, espera de salud y smoke tests, ejecuta desde la raíz:

```powershell
.\scripts\deploy.ps1
```

En Linux/macOS/Git Bash: `bash scripts/deploy.sh`. Si prefieres usar Docker Compose
directamente, inicia Qdrant y Ollama con:

```powershell
docker compose up -d
docker compose ps
```

Comprueba las APIs locales:

- Ollama: `http://localhost:11434`
- Qdrant: `http://localhost:6333/dashboard`

### Backend

```powershell
cd Backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

La API queda disponible en `http://localhost:8000`.

Al arrancar, FastAPI valida Qdrant y puede ingerir los archivos Markdown de
`Backend/data/`. Puedes consultar el estado en `http://localhost:8000/docs`.

### Frontend

En otra terminal:

```powershell
cd frontend
npm install
npm run dev
```

Abre `http://localhost:3000`. Si cambian las direcciones, actualiza
`NEXT_PUBLIC_API_URL` y `API_URL` en el `.env` de la raíz.

`NEXT_PUBLIC_API_URL` se usa en las llamadas del navegador.
`API_URL` permite que el servidor de Next.js valide la sesión sin exponer el
token al navegador. No crees archivos `.env` separados dentro de `frontend/` o
`Backend/`.

## Generar actas de sesiones de codificación

El repositorio incluye `cell.sh`, un instalador que automatiza la generación de
actas desde la actividad real de Git. Está pensado para sesiones de desarrollo
documentadas en Obsidian y no publica información en servicios externos.

### Instalación

1. Instala GitHub Copilot CLI:

```powershell
npm install -g @github/copilot
copilot --version
```

2. Inicia sesión ejecutando `copilot` y completando el flujo que muestra la
   terminal.
3. En Git Bash, desde la raíz del repositorio, ejecuta:

```bash
./cell.sh
```

También puedes instalar GitHub CLI y su extensión como alternativa:

```powershell
gh auth login
gh extension install github/gh-copilot
```

La instalación es idempotente y crea o actualiza:

- `.git/hooks/post-commit`: registra cada commit en el buffer.
- `.git/hooks/pre-push`: prepara el borrador antes de publicar.
- `.github/agents/acta-obsidian.agent.md`: define las reglas del agente.
- `preparar_acta.py`: genera el borrador y el worker en segundo plano.

Por defecto, los documentos se guardan fuera del repositorio en:

```text
~/Obsidian_Dev_Logs/<nombre-del-proyecto>/Sesiones_Pendientes/
../BaseDocumental/desarrollo/   (actas finales)
```

Puedes cambiar la raíz con `OBSIDIAN_DEV_LOGS_ROOT` antes de ejecutar el
instalador.

### Flujo en segundo plano

```text
git commit
  -> post-commit captura hash, fecha, autor, rama, archivos y mensaje
  -> git push
  -> pre-push crea un borrador Markdown
  -> se lanza preparar_acta.py
  -> prepara el prompt con el agente acta-obsidian
  -> arranca un worker separado
  -> intenta copilot
  -> intenta gh copilot
  -> como alternativa intenta code chat
  -> guarda el acta final en ../BaseDocumental/desarrollo/
  -> elimina el borrador si la generación terminó correctamente
```

El worker se ejecuta con `DETACHED_PROCESS` en Windows o
`start_new_session` en sistemas Unix. No espera al proceso de `git push`, no
usa APIs externas propias de knowIA y no detiene el flujo de Git si falla.

### Autenticación y ejecución headless

El worker ejecuta Copilot con `-p`, `-s` y `--no-ask-user` cuando el ejecutable
admite ese modo. El prompt se pasa por `stdin` en Windows o cuando supera el
tamaño seguro de argumentos.

Para controlar el tiempo máximo de generación:

```powershell
$env:CELL_AGENT_TIMEOUT="900"
```

Para impedir que VS Code abra archivos como último recurso:

```powershell
$env:CELL_NO_OPEN="1"
```

Para desactivar temporalmente los hooks en una operación concreta:

```powershell
$env:CELL_TRACKER_DISABLED="1"
git push
```

El log de ejecución es
`~/Obsidian_Dev_Logs/<nombre-del-proyecto>/.agent_worker.log`. Revisa ese archivo
si la CLI no está disponible, caducó la autenticación o el worker no creó el
acta.

Si no puede ejecutarse ninguna CLI, el sistema conserva el borrador en
`Sesiones_Pendientes/`. Puedes adjuntarlo manualmente a Copilot Chat en VS Code
o abrirlo con el último recurso de `code chat`.

## Inicio de sesión

1. Abre `http://localhost:3000/login`.
2. Pulsa el botón de inicio de sesión con GitHub.
3. Autoriza la GitHub App en GitHub.
4. GitHub vuelve al callback de FastAPI.
5. El backend crea una cookie `gh_session_token` HttpOnly y redirige al frontend.

Las rutas protegidas rechazan solicitudes sin esa sesión. La aplicación no
devuelve el access token al JavaScript del navegador.

## Uso

Desde la interfaz puedes:

- iniciar sesión con GitHub;
- subir documentos e indicar su área;
- consultar documentos mediante chat HTTP o WebSocket;
- consultar la colección de documentos y el grafo RAG;
- cerrar la sesión.

Las áreas permiten separar colecciones por dominio. Las extensiones admitidas
dependen de MarkItDown y incluyen documentos Markdown, texto, PDF y otros
formatos procesables por el servicio de carga.

## Pruebas

Desde `Backend/`:

```powershell
python -m unittest discover -s tests
python -m unittest discover -s tests -p "test_chat_orquestador.py"
```

Desde `frontend/`:

```powershell
npm run lint
npm run build
```

## Configuración RAG

Los valores principales están en `Backend/config.yaml`:

- `chunk_size`, `chunk_overlap` y `max_chars`: segmentación del texto.
- `model` y `base_url` de embeddings: modelo y servidor Ollama.
- `top_k`, `score_threshold`, `por_coleccion` y `max_por_documento`:
  recuperación de contexto.
- `model` y `timeout` de LLM: modelo y espera de Copilot.

Las variables equivalentes de entorno tienen precedencia sobre este archivo.
Consulta el código de configuración antes de agregar variables nuevas.

## Comandos útiles

```powershell
# Infraestructura
docker compose up -d
docker compose stop
docker compose down

# Backend
cd Backend
python -m uvicorn app.main:app --reload

# Frontend
cd frontend
npm run dev
npm run build
npm run lint
```

## Solución de problemas

### `config` al iniciar sesión

`GITHUB_APP_CLIENT_ID` o `GITHUB_APP_CLIENT_SECRET` no están disponibles en
`.env` en la raíz, o el backend se inició desde un directorio distinto.

### `state` al volver de GitHub

Las cookies no coincidieron. Comprueba que frontend y backend usen nombres de
host coherentes y que no mezcles `localhost` con `127.0.0.1`.

### `token` al volver de GitHub

Verifica que el Client Secret pertenezca al mismo registro de la GitHub App
que el Client ID y que el callback registrado sea idéntico a `REDIRECT_URI`.

### Copilot no devuelve respuestas

Confirma que `copilot --version` funcione y que la cuenta tenga acceso a
GitHub Copilot. Si estableces `COPILOT_CLI_PATH`, debe apuntar al ejecutable
real del CLI.

### El worker no genera el acta

Comprueba primero que Copilot responde desde la consola:

```powershell
copilot --version
copilot
```

Si usas GitHub CLI, valida la autenticación y la extensión:

```powershell
gh auth status
gh copilot -- -h
```

Luego revisa el log del proyecto:

```text
~/Obsidian_Dev_Logs/<nombre-del-proyecto>/.agent_worker.log
```

Si el error indica que no se encontró `copilot` o `gh copilot`, añade sus
directorios a `PATH` y vuelve a ejecutar `./cell.sh`.

### Ollama no genera embeddings

Comprueba que Ollama esté ejecutándose y que exista el modelo:

```powershell
ollama list
ollama pull nomic-embed-text
```

### Qdrant no responde

Comprueba el contenedor y el dashboard:

```powershell
docker compose ps
docker compose logs qdrant
```
