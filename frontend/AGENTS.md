<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

## Despliegue con Docker

El frontend forma parte del despliegue orquestado en la raíz del repositorio. Para desplegar o actualizar todo el proyecto ejecuta desde la raíz:

Windows (PowerShell):

```powershell
.\scripts\deploy.ps1
```

Linux / macOS / Git Bash:

```bash
bash scripts/deploy.sh
```

El script construye las imágenes, levanta los servicios, espera a que `knowia_frontend` esté `healthy` y verifica `http://localhost:3000/`.

Notas específicas del frontend:

- `NEXT_PUBLIC_API_URL` se pasa como build arg (`ARG`/`ENV`) al construir la imagen: si cambia su valor en `.env`, hay que reconstruir el frontend (el script de despliegue lo hace si no se usa `--skip-build`/`-SkipBuild`).
- `API_URL=http://backend:8000` es la URL interna que usa el servidor de Next.js para hablar con el backend dentro de la red de Docker; no la cambies por `localhost`.
- `QDRANT_URL=http://qdrant:6333` se usa solo en el servidor.
- No crees archivos `.env` dentro de `frontend/`; la configuración vive en el `.env` de la raíz.
- El `compose.yml` define un healthcheck con `node` haciendo `fetch` a `http://localhost:3000/`; el contenedor escucha en `HOSTNAME=0.0.0.0` y puerto `3000`.
- Para reconstruir solo el frontend tras cambios: `docker compose up -d --build frontend` (desde la raíz).
- Para validar localmente: `npm run lint` y `npm run build` desde `frontend/`.
- Mantén intacto el bloque generado de Next.js que aparece arriba en este archivo.
