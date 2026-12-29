#!/usr/bin/env bash
# Despliegue idempotente de knowIA con Docker Compose (Linux / macOS / Git Bash).
# Uso: bash scripts/deploy.sh [--skip-build] [--pull] [--timeout SEGUNDOS]
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SKIP_BUILD=0
PULL=0
TIMEOUT_SECONDS="${DEPLOY_TIMEOUT_SECONDS:-300}"

while [ "$#" -gt 0 ]; do
  case "$1" in
    --skip-build)
      SKIP_BUILD=1
      shift
      ;;
    --pull)
      PULL=1
      shift
      ;;
    --timeout)
      [ "$#" -ge 2 ] || { printf 'ERROR: --timeout requiere un valor en segundos.\n' >&2; exit 1; }
      TIMEOUT_SECONDS="$2"
      shift 2
      ;;
    -h|--help)
      printf 'Uso: %s [--skip-build] [--pull] [--timeout SEGUNDOS]\n' "$0"
      exit 0
      ;;
    *)
      printf 'ERROR: opción desconocida: %s\n' "$1" >&2
      exit 1
      ;;
  esac
done

step() { printf '\n==> %s\n' "$1"; }
ok() { printf '  OK  %s\n' "$1"; }
note() { printf '  AVISO  %s\n' "$1"; }
fail() { printf '\nERROR: %s\n' "$1" >&2; exit 1; }

trim() {
  local value="$1"
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  printf '%s' "$value"
}

# Lee una variable de .env sin ejecutar el archivo ni imprimir valores.
env_value() {
  local key="$1" default="${2:-}" line value
  [ -f .env ] || { printf '%s' "$default"; return; }
  line="$(grep -E "^[[:space:]]*(export[[:space:]]+)?${key}[[:space:]]*=" .env | tail -n 1 || true)"
  if [ -z "$line" ]; then
    printf '%s' "$default"
    return
  fi
  value="${line#*=}"
  value="${value%$'\r'}"
  value="$(trim "$value")"
  case "$value" in
    \"*\") value="${value#\"}"; value="${value%\"}" ;;
    \'*\') value="${value#\'}"; value="${value%\'}" ;;
  esac
  printf '%s' "$value"
}

container_state() {
  local service="$1" id
  id="$(docker compose ps -a -q "$service" 2>/dev/null | head -n 1 || true)"
  [ -n "$id" ] || { printf 'missing|none|none'; return; }
  docker inspect --format '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}|{{.State.ExitCode}}' "$id" 2>/dev/null \
    || printf 'missing|none|none'
}

http_check() {
  local url="$1" pattern="${2:-}" body
  command -v curl >/dev/null 2>&1 || fail 'curl no está disponible para ejecutar los smoke tests.'
  body="$(curl -fsS --max-time 5 "$url" 2>/dev/null)" || return 1
  if [ -n "$pattern" ]; then
    printf '%s' "$body" | grep -q -- "$pattern" || return 1
  fi
  return 0
}

show_diagnostics() {
  printf '\n--- docker compose ps ---\n' >&2
  docker compose ps -a >&2 || true
  local service id
  for service in ollama-init backend frontend; do
    id="$(docker compose ps -a -q "$service" 2>/dev/null | head -n 1 || true)"
    if [ -n "$id" ]; then
      printf '\n--- logs: %s (últimas 60 líneas) ---\n' "$service" >&2
      docker compose logs --no-color --tail=60 "$service" >&2 || true
    fi
  done
}

step 'Comprobando requisitos'
command -v docker >/dev/null 2>&1 || fail 'Docker no está instalado o no está en el PATH.'
docker info >/dev/null 2>&1 || fail 'Docker daemon no está en ejecución. Inicia Docker Desktop.'
docker compose version >/dev/null 2>&1 || fail 'El plugin docker compose (v2) no está disponible.'
ok 'Docker y Docker Compose disponibles'

step 'Validando .env'
[ -f .env ] || fail 'No existe .env en la raíz del repositorio. Copia .env.example a .env y completa GITHUB_APP_CLIENT_ID y GITHUB_APP_CLIENT_SECRET.'
invalid=""
for key in GITHUB_APP_CLIENT_ID GITHUB_APP_CLIENT_SECRET; do
  value="$(env_value "$key" "")"
  case "$value" in
    ""|TU_*|*"<"*|changeme*|your_*) invalid="$invalid $key" ;;
  esac
done
if [ -n "$invalid" ]; then
  fail "Faltan variables obligatorias en .env (o tienen valor de ejemplo):$invalid. Complétalas antes de desplegar."
fi
ok 'Variables obligatorias de .env presentes'

step 'Preparando directorio documental'
base_doc_raw="$(env_value BASE_DOCUMENTAL_DIR '../BaseDocumental')"
[ -n "$base_doc_raw" ] || base_doc_raw='../BaseDocumental'
base_doc_abs=""
case "$base_doc_raw" in
  /*)
    base_doc_abs="$base_doc_raw"
    ;;
  [A-Za-z]:[\\/]*|\\\\*)
    if command -v cygpath >/dev/null 2>&1; then
      base_doc_abs="$(cygpath -u "$base_doc_raw")"
    elif command -v python >/dev/null 2>&1; then
      base_doc_abs="$(python -c 'import sys; print(sys.argv[1].replace("\\", "/"))' "$base_doc_raw")"
    fi
    ;;
  *)
    base_doc_abs="$ROOT/$base_doc_raw"
    ;;
esac
if [ -n "$base_doc_abs" ]; then
  if [ ! -d "$base_doc_abs" ]; then
    mkdir -p "$base_doc_abs" || fail "No se pudo crear BASE_DOCUMENTAL_DIR: $base_doc_abs"
    note "Se creó el directorio BASE_DOCUMENTAL_DIR: $base_doc_abs"
  fi
  mkdir -p "$base_doc_abs/desarrollo" || fail "No se pudo crear $base_doc_abs/desarrollo"
  base_doc_abs="$(cd "$base_doc_abs" && pwd)"
  ok "Base documental: $base_doc_abs"
else
  note "BASE_DOCUMENTAL_DIR usa una ruta de Windows ($base_doc_raw); Docker Compose la resolverá. En Windows se recomienda scripts/deploy.ps1."
fi

if [ "$PULL" -eq 1 ]; then
  step 'Descargando imágenes base'
  docker compose pull || fail 'Falló docker compose pull.'
fi

step 'Construyendo y levantando servicios'
up_args=(compose up -d --remove-orphans)
[ "$SKIP_BUILD" -eq 1 ] || up_args+=(--build)
if ! docker "${up_args[@]}"; then
  show_diagnostics
  fail 'Falló docker compose up.'
fi
ok 'Contenedores creados/iniciados'

step "Esperando servicios saludables (máx. ${TIMEOUT_SECONDS}s)"
deadline=$(( $(date +%s) + TIMEOUT_SECONDS ))
ready=0
while [ "$(date +%s)" -lt "$deadline" ]; do
  all_ok=1
  for service in qdrant modelo ollama-init backend frontend; do
    state="$(container_state "$service")"
    status="${state%%|*}"
    rest="${state#*|}"
    health="${rest%%|*}"
    exit_code="${rest##*|}"
    case "$service" in
      qdrant)
        [ "$status" = "running" ] || all_ok=0
        ;;
      ollama-init)
        { [ "$status" = "exited" ] && [ "$exit_code" = "0" ]; } || all_ok=0
        ;;
      *)
        { [ "$status" = "running" ] && [ "$health" = "healthy" ]; } || all_ok=0
        ;;
    esac
  done
  if [ "$all_ok" -eq 1 ]; then
    ready=1
    break
  fi
  sleep 3
done
if [ "$ready" -ne 1 ]; then
  show_diagnostics
  fail "Los servicios no alcanzaron estado saludable en ${TIMEOUT_SECONDS}s."
fi
ok 'Contenedores saludables'

step 'Verificando endpoints (smoke tests)'
if ! http_check 'http://localhost:8000/' '"status"'; then
  show_diagnostics
  fail 'Falló la verificación del Backend (http://localhost:8000/).'
fi
ok 'Backend: http://localhost:8000/'

if ! http_check 'http://localhost:3000/'; then
  show_diagnostics
  fail 'Falló la verificación del Frontend (http://localhost:3000/).'
fi
ok 'Frontend: http://localhost:3000/'

if ! http_check 'http://localhost:6333/readyz'; then
  show_diagnostics
  fail 'Falló la verificación de Qdrant (http://localhost:6333/readyz).'
fi
ok 'Qdrant: http://localhost:6333/readyz'

if ! http_check 'http://localhost:11434/api/tags' 'nomic-embed-text'; then
  show_diagnostics
  fail 'Falló la verificación de Ollama o falta el modelo nomic-embed-text.'
fi
ok 'Ollama: modelo nomic-embed-text disponible'

printf '\nDespliegue completado correctamente.\n'
printf '  Frontend: http://localhost:3000\n'
printf '  Backend:  http://localhost:8000/docs\n'
printf '  Qdrant:   http://localhost:6333/dashboard\n'
printf '  Logs:     docker compose logs -f backend frontend\n'
