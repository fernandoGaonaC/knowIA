#!/usr/bin/env bash
# =============================================================================
# cell.sh — Instalador del sistema de trazabilidad de sesiones de desarrollo
#           para Obsidian + GitHub Copilot Chat (sin tokens ni APIs externas).
#
# Uso:
#   ./cell.sh
#
# Qué hace:
#   1. Detecta la raíz del repositorio Git y el nombre del proyecto.
#   2. Crea ~/Obsidian_Dev_Logs/<PROYECTO>/Sesiones_Pendientes, el buffer
#      oculto .temp_commits.log y ../BaseDocumental/desarrollo para las actas.
#   3. Instala los hooks .git/hooks/post-commit y .git/hooks/pre-push.
#   4. Instala ~/Obsidian_Dev_Logs/<PROYECTO>/preparar_acta.py.
#   5. Genera el agente .github/agents/acta-obsidian.agent.md (excluido de Git)
#      y el worker en segundo plano que redacta el acta tras `git push`.
#
# Es idempotente: se puede volver a ejecutar sin perder commits ya apilados.
# Los hooks nunca bloquean `git commit` ni `git push`.
# =============================================================================

set -u

# --- 0. Localizar el repositorio ---------------------------------------------
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || REPO_ROOT=""
if [ -z "$REPO_ROOT" ]; then
  # Si se ejecuta fuera de un repo, intentar con la carpeta del propio script.
  SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" >/dev/null 2>&1 && pwd)"
  REPO_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null)" || REPO_ROOT=""
fi
if [ -z "$REPO_ROOT" ]; then
  printf 'ERROR: cell.sh debe ejecutarse dentro de un repositorio Git.\n' >&2
  exit 1
fi
cd "$REPO_ROOT" || exit 1

PROJECT_NAME="$(basename "$REPO_ROOT")"
OBSIDIAN_BASE="${OBSIDIAN_DEV_LOGS_ROOT:-$HOME/Obsidian_Dev_Logs}"
PROJECT_DIR="$OBSIDIAN_BASE/$PROJECT_NAME"
BASE_DOCUMENTAL_ACTA_DIR="$(cd "$REPO_ROOT/.." && { pwd -W 2>/dev/null || pwd; })/BaseDocumental/desarrollo"
ACTA_DIR="$BASE_DOCUMENTAL_ACTA_DIR"
PENDING_DIR="$PROJECT_DIR/Sesiones_Pendientes"
BUFFER="$PROJECT_DIR/.temp_commits.log"

# --- 1. Resolver el directorio de hooks (respeta core.hooksPath) -------------
HOOKS_DIR="$(git rev-parse --git-path hooks 2>/dev/null || echo '.git/hooks')"
case "$HOOKS_DIR" in
  /* | ?:[\\/]*) ;;                       # ya es absoluto (POSIX o C:\...)
  *) HOOKS_DIR="$REPO_ROOT/$HOOKS_DIR" ;; # relativo al repo
esac

# --- 2. Estructura de la bóveda de Obsidian ----------------------------------
mkdir -p "$ACTA_DIR" "$PENDING_DIR" || {
  printf 'ERROR: no se pudieron crear las carpetas de actas o pendientes\n' >&2
  exit 1
}
# touch no trunca: conserva los commits pendientes de pushes anteriores.
touch "$BUFFER" || {
  printf 'ERROR: no se pudo crear %s\n' "$BUFFER" >&2
  exit 1
}

# --- 3. Hook post-commit ------------------------------------------------------
mkdir -p "$HOOKS_DIR" || exit 1
cat > "$HOOKS_DIR/post-commit" <<'POST_COMMIT_HOOK'
#!/usr/bin/env bash
# post-commit — apila la evidencia del commit en el buffer de Obsidian.
# Nunca debe bloquear el commit: ante cualquier error sale con 0.
[ -n "${CELL_TRACKER_DISABLED:-}" ] && exit 0

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
PROJECT_NAME="$(basename "$REPO_ROOT")"
OBSIDIAN_BASE="${OBSIDIAN_DEV_LOGS_ROOT:-$HOME/Obsidian_Dev_Logs}"
PROJECT_DIR="$OBSIDIAN_BASE/$PROJECT_NAME"
BUFFER="$PROJECT_DIR/.temp_commits.log"

mkdir -p "$PROJECT_DIR/Sesiones_Pendientes" 2>/dev/null || exit 0

HASH="$(git rev-parse --short HEAD 2>/dev/null)" || exit 0
WHEN="$(date '+%Y-%m-%d %H:%M:%S %z')"
AUTHOR="$(git -c core.quotePath=false log -1 --pretty='%an (%ae)' 2>/dev/null)"
BRANCH="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo 'desconocida')"
MESSAGE="$(git -c core.quotePath=false log -1 --pretty=%B 2>/dev/null | sed -e 's/[[:space:]]*$//')"
FILES="$(git -c core.quotePath=false diff-tree --no-commit-id --name-only -r HEAD 2>/dev/null)"
# Los merge commits no muestran archivos con diff-tree: se usa el fallback.
if [ -z "$FILES" ]; then
  FILES="$(git -c core.quotePath=false show --pretty=format: --name-only HEAD 2>/dev/null)"
fi
# Estadísticas reales del commit. `git diff --stat -1` se evalúa contra el
# árbol de trabajo (vacío justo después del commit); `git show --stat -1 HEAD`
# es el equivalente fiable a nivel de commit, incluido el commit raíz.
STAT="$(git -c core.quotePath=false show --stat --format= -1 HEAD 2>/dev/null)"

{
  printf '=== COMMIT %s ===\n' "$HASH"
  printf 'hash: %s\n' "$HASH"
  printf 'fecha: %s\n' "$WHEN"
  printf 'autor: %s\n' "$AUTHOR"
  printf 'rama: %s\n' "$BRANCH"
  printf '%s\n' '--- ARCHIVOS ---'
  printf '%s\n' "$FILES"
  printf '%s\n' '--- ESTADISTICAS ---'
  printf '%s\n' "$STAT"
  printf '%s\n' '--- MENSAJE ---'
  printf '%s\n' "$MESSAGE"
  printf '=== FIN COMMIT %s ===\n\n' "$HASH"
} >> "$BUFFER" 2>/dev/null || exit 0

printf '[Obsidian] Commit %s apilado para %s.\n' "$HASH" "$PROJECT_NAME"
exit 0
POST_COMMIT_HOOK

# ─── 5. Agente de VS Code Copilot Chat (solo local, excluido de Git) ─────────
AGENT_DIR="$REPO_ROOT/.github/agents"
AGENT_MD="$AGENT_DIR/acta-obsidian.agent.md"
mkdir -p "$AGENT_DIR" || {
  printf 'ERROR: no se pudo crear %s\n' "$AGENT_DIR" >&2
  exit 1
}
cat > "$AGENT_MD" <<'AGENT_MD_EOF'
---
name: acta-obsidian
description: "Redacta actas de sesión de desarrollo en Markdown para Obsidian con frontmatter YAML y wikilinks normalizados."
---

# Agente Acta Obsidian

Actúas como Arquitecto de Software y redactor técnico. Convierte el borrador de sesión (commits, autores, ramas, archivos y mensajes) en un acta final en Markdown lista para Obsidian.

## Reglas de salida

- Devuelve únicamente el Markdown del acta, sin explicaciones antes ni después.
- Escribe en español, con tono profesional y conciso.
- No inventes cambios, autores, ramas ni funcionalidades: usa solo la evidencia del borrador.
- Conserva los hashes de commit entre backticks (`abc1234`).
- Normaliza las rutas de archivos a barras `/` y no incluyas rutas absolutas.
- No envuelvas los wikilinks de Obsidian en backticks en el acta final.
- Si no hay información suficiente para una sección, indícalo brevemente en lugar de inventar.

## Frontmatter YAML obligatorio

El acta debe empezar con un bloque delimitado por `---` con exactamente estas claves:

```yaml
---
proyecto: "nombre del proyecto"
fecha: "AAAA-MM-DD HH:MM"
autores: ["Autor 1", "Autor 2"]
ramas: ["rama-1", "rama-2"]
tipo: acta-sesion
---
```

## Estructura obligatoria

1. `# Acta de Sesión — <proyecto>`
2. `## Resumen Ejecutivo de la Sesión`: entre 3 y 6 frases sobre objetivo, alcance, resultado y riesgos o pendientes visibles.
3. `## Desglose por Funcionalidades, Ramas y Autores`:
   - `### Funcionalidades`: agrupa los cambios por módulo o funcionalidad inferida a partir de rutas y mensajes.
   - `### Ramas`: una subsección por rama, indicando qué aportó cada una.
   - `### Autores`: una subsección por autor, resumiendo su contribución.
4. `## Detalle de Archivos Modificados y Mensajes Clave`:
   - Tabla de trazabilidad con columnas: `Hash | Fecha | Autor | Rama | Mensaje clave`.
   - Por cada commit, lista sus archivos y resume su mensaje completo sin perder el hash.
5. `## Observaciones y Próximos Pasos`: solo si la evidencia permite deducirlos; de lo contrario, indícalo brevemente.

## Regla estricta de enlaces Obsidian (`[[...]]`)

- **Ramas**: reemplaza cada `/` por `-` en el destino y conserva el nombre original como alias. Ejemplo: `[[rama-nombre|rama/nombre]]` (para `feature/login` sería `[[feature-login|feature/login]]`).
- **Archivos**: enlaza por el nombre base y usa la ruta como alias. Ejemplo: `[[archivo.py|ruta/archivo.py]]`. Si dos archivos comparten el mismo nombre base, usa la ruta sin extensión como destino para desambiguar.
- **Usuarios/Autores**: `[[Autor]]` usando el nombre completo, sin correo electrónico.
- **Funcionalidades/Módulos**: `[[Funcionalidad]]`.
- No uses rutas absolutas ni enlaces Markdown normales para ramas, archivos, autores o funcionalidades.
- Mantén la sintaxis `[[...]]` también dentro de tablas y listas.

## Criterios de calidad

- Cada archivo modificado debe aparecer al menos una vez enlazado.
- Cada autor y cada rama deben aparecer al menos una vez enlazados.
- Los mensajes clave deben resumirse sin perder el hash que los respalda.

## Guardado del acta

- Cuando el prompt indique una ruta final (por ejemplo, `BaseDocumental/desarrollo/Acta_proyecto_AAAA-MM-DD_HH-MM.md`), guarda ahí el acta completa y no crees archivos adicionales.
- En ejecución headless, devuelve solo el Markdown completo del acta para que el worker lo guarde en la ruta indicada.
- No modifiques el borrador original ni el código del repositorio.
AGENT_MD_EOF

# Excluir el agente generado localmente de Git (sin tocar .gitignore).
EXCLUDE_FILE="$(git rev-parse --git-path info/exclude 2>/dev/null || echo '.git/info/exclude')"
case "$EXCLUDE_FILE" in
  /* | ?:[\\/]*) ;;
  *) EXCLUDE_FILE="$REPO_ROOT/$EXCLUDE_FILE" ;;
esac
mkdir -p "$(dirname "$EXCLUDE_FILE")" 2>/dev/null || true
EXCLUDE_LINE="/.github/agents/acta-obsidian.agent.md"
if [ -f "$EXCLUDE_FILE" ] && grep -Fqx "$EXCLUDE_LINE" "$EXCLUDE_FILE" 2>/dev/null; then
  :
else
  if [ -s "$EXCLUDE_FILE" ] && [ -n "$(tail -c 1 "$EXCLUDE_FILE" 2>/dev/null)" ]; then
    printf '\n' >> "$EXCLUDE_FILE" 2>/dev/null || true
  fi
  printf '%s\n' "$EXCLUDE_LINE" >> "$EXCLUDE_FILE" 2>/dev/null || true
fi

# --- 6. Script de consolidación (solo librería estándar de Python) -----------
cat > "$PROJECT_DIR/preparar_acta.py" <<'PREPARAR_ACTA_PY'
#!/usr/bin/env python3
"""preparar_acta.py — Prepara el borrador y lanza el worker de actas.

Lee .temp_commits.log, genera Sesiones_Pendientes/Sesion_<proyecto>_AAAA-MM-DD_HH-MM.md
con el prompt y los datos de los commits, limpia el buffer y lanza un worker
desacoplado en segundo plano que redacta el acta final con Copilot CLI/VS Code
sin bloquear `git push`.

Solo usa la librería estándar de Python. Nunca debe romper `git push`.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
PROJECT_NAME = PROJECT_DIR.name
PENDING_DIR = PROJECT_DIR / "Sesiones_Pendientes"
BUFFER = PROJECT_DIR / ".temp_commits.log"
WORKER_LOG = PROJECT_DIR / ".agent_worker.log"
AGENT_REL_PATH = Path(".github") / "agents" / "acta-obsidian.agent.md"
BASE_DOCUMENTAL_RAW = r"__BASE_DOCUMENTAL_DIR__"
BASE_DOCUMENTAL_DIR = (
    None
    if BASE_DOCUMENTAL_RAW.startswith("__BASE_DOCUMENTAL")
    else Path(BASE_DOCUMENTAL_RAW)
)
# Las actas finales se guardan unicamente en BaseDocumental/desarrollo.
ACTA_DIR = (
    BASE_DOCUMENTAL_DIR
    if BASE_DOCUMENTAL_DIR is not None
    else (PROJECT_DIR / "Actas")
)

PROMPT_TEMPLATE = """\
Actúa como un Arquitecto de Software y redactor técnico. A partir de los datos de commits que aparecen al final de este archivo, redacta el ACTA DE SESIÓN de desarrollo del proyecto "{proyecto}" en Markdown para Obsidian.

REGLAS DE SALIDA
- Devuelve únicamente el Markdown del acta, sin explicaciones antes ni después.
- Escribe en español, con tono profesional y conciso.
- No inventes cambios, autores, ramas ni funcionalidades: usa solo la evidencia capturada.
- Conserva los hashes de commit entre backticks (`abc1234`).
- Normaliza las rutas de archivos a barras "/" y no incluyas rutas absolutas.
- El acta debe poder guardarse como BaseDocumental/desarrollo/Acta_{proyecto}_AAAA-MM-DD_HH-MM.md.

ESTRUCTURA OBLIGATORIA
1. Frontmatter YAML al inicio, delimitado por ---, con exactamente estas claves:
   proyecto: "nombre del proyecto"
   fecha: "AAAA-MM-DD HH:MM"
   autores: ["Autor 1", "Autor 2"]
   ramas: ["rama-1", "rama-2"]
   tipo: acta-sesion
2. Título: # Acta de Sesión — <proyecto>
3. ## Resumen Ejecutivo de la Sesión
   Entre 3 y 6 frases: objetivo, alcance, resultado y riesgos o pendientes visibles.
4. ## Desglose por Funcionalidades, Ramas y Autores
   - ### Funcionalidades: agrupa los cambios por módulo o funcionalidad inferida a partir de rutas y mensajes.
   - ### Ramas: una subsección por rama, indicando qué aportó cada una.
   - ### Autores: una subsección por autor, resumiendo su contribución.
5. ## Detalle de Archivos Modificados y Mensajes Clave
   - Tabla de trazabilidad con columnas: Hash | Fecha | Autor | Rama | Mensaje clave.
   - Por cada commit, lista sus archivos y resume su mensaje completo sin perder el hash.
6. ## Observaciones y Próximos Pasos
   Solo si la evidencia permite deducirlos; de lo contrario, indícalo brevemente.

REGLA ESTRICTA DE ENLACES OBSIDIAN (obligatoria)
- Ramas: reemplaza "/" por "-" en el destino y conserva el nombre original como alias: [[feature-rama|feature/rama]].
- Archivos: enlaza por el nombre base y usa la ruta como alias: [[archivo.py|ruta/archivo.py]]. Si dos archivos comparten el mismo nombre base, usa la ruta sin extensión como destino para desambiguar.
- Usuarios/Autores: [[Nombre del Autor]] (nombre completo, sin correo electrónico).
- Funcionalidades/Módulos: [[Nombre de la Funcionalidad]].
- No uses rutas absolutas ni enlaces Markdown normales para ramas, archivos, autores o funcionalidades.
- Mantén la sintaxis [[...]] también dentro de tablas y listas.

CRITERIOS DE CALIDAD
- Cada archivo modificado debe aparecer al menos una vez enlazado.
- Cada autor y cada rama deben aparecer al menos una vez enlazados.
- Los mensajes clave deben resumirse sin perder el hash que los respalda.
- Si falta información para una sección, indícalo en lugar de inventar.
"""

BLOCK_START = re.compile(r"^=== COMMIT (?P<hash>\S+) ===\s*$")
BLOCK_END = re.compile(r"^=== FIN COMMIT (?P<hash>\S+) ===\s*$")


def _configure_stdout() -> None:
    """Evita UnicodeEncodeError en consolas Windows con code page heredado."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def parse_blocks(text: str) -> list[dict]:
    """Convierte el log apilado en una lista de commits estructurados."""
    commits: list[dict] = []
    current: dict | None = None
    section = "meta"

    for raw_line in text.splitlines():
        line = raw_line.rstrip("\r")
        start = BLOCK_START.match(line)
        if start:
            current = {
                "hash": start.group("hash"),
                "fecha": "",
                "autor": "",
                "rama": "",
                "archivos": [],
                "estadisticas": [],
                "mensaje": [],
            }
            section = "meta"
            continue

        if BLOCK_END.match(line):
            if current is not None:
                current["mensaje"] = "\n".join(current["mensaje"]).strip()
                current["estadisticas"] = "\n".join(current["estadisticas"]).strip()
                commits.append(current)
            current = None
            section = "meta"
            continue

        if current is None:
            continue

        if line == "--- ARCHIVOS ---":
            section = "archivos"
            continue
        if line == "--- ESTADISTICAS ---":
            section = "estadisticas"
            continue
        if line == "--- MENSAJE ---":
            section = "mensaje"
            continue

        if section == "meta":
            key, sep, value = line.partition(":")
            if sep and key.strip() in {"hash", "fecha", "autor", "rama"}:
                current[key.strip()] = value.strip()
        elif section == "archivos":
            if line.strip():
                current["archivos"].append(line.strip())
        elif section == "estadisticas":
            current["estadisticas"].append(line)
        elif section == "mensaje":
            current["mensaje"].append(line)

    return commits


def unique_sorted(values: list[str]) -> list[str]:
    return sorted({value for value in values if value})


def yaml_list(values: list[str]) -> str:
    """Lista YAML en formato flujo con comillas dobles escapadas."""
    escaped = [value.replace("\\", "\\\\").replace('"', '\\"') for value in values]
    return "[" + ", ".join(f'"{value}"' for value in escaped) + "]"


def yaml_string(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def build_markdown(commits: list[dict], now: datetime) -> str:
    autores = unique_sorted([commit["autor"].split(" (")[0] for commit in commits])
    ramas = unique_sorted([commit["rama"] for commit in commits])
    fecha = now.strftime("%Y-%m-%d %H:%M")
    prompt = PROMPT_TEMPLATE.format(proyecto=PROJECT_NAME)

    lines: list[str] = [
        "---",
        f"proyecto: {yaml_string(PROJECT_NAME)}",
        f"fecha: {yaml_string(fecha)}",
        f"autores: {yaml_list(autores)}",
        f"ramas: {yaml_list(ramas)}",
        "tipo: sesion-pendiente",
        "origen: git-hooks",
        "---",
        "",
        f"# Sesión pendiente de acta — {PROJECT_NAME}",
        "",
        "> [!info] Cómo se procesa este borrador",
        "> 1. Un worker en segundo plano intenta redactar el acta con `copilot`/`gh copilot` o `code chat`.",
        "> 2. Si no hay CLI disponible, se abre este archivo en VS Code como último recurso.",
        "> 3. El acta final se guarda en `BaseDocumental/desarrollo/` y este borrador se elimina si la inferencia tiene éxito.",
        "> 4. Revisa los enlaces `[[...]]` y los datos antes de publicar en Obsidian.",
        "",
        "## Prompt de instrucciones para el agente Copilot",
        "",
        "````text",
        prompt.rstrip(),
        "````",
        "",
        "## Datos capturados automáticamente",
        "",
        f"- **Proyecto:** {PROJECT_NAME}",
        f"- **Commits capturados:** {len(commits)}",
        f"- **Sesión preparada:** {fecha}",
        f"- **Ramas implicadas:** {', '.join(ramas) if ramas else 'sin ramas registradas'}",
        f"- **Autores:** {', '.join(autores) if autores else 'sin autores registrados'}",
        "",
    ]

    for commit in commits:
        lines.extend(
            [
                f"### Commit `{commit['hash']}`",
                "",
                "| Campo | Valor |",
                "| --- | --- |",
                f"| Fecha | {commit['fecha'] or 'no registrada'} |",
                f"| Autor | {commit['autor'] or 'no registrado'} |",
                f"| Rama | {commit['rama'] or 'no registrada'} |",
                "",
                "**Archivos modificados**",
                "",
            ]
        )
        if commit["archivos"]:
            lines.extend([f"- `{path}`" for path in commit["archivos"]])
        else:
            lines.append("- Sin archivos registrados (posible merge commit).")
        lines.extend(
            [
                "",
                "**Resumen de líneas modificadas**",
                "",
                "~~~text",
                commit["estadisticas"] or "Sin estadísticas disponibles.",
                "~~~",
                "",
                "**Mensaje completo**",
                "",
                "~~~text",
                commit["mensaje"] or "Sin mensaje registrado.",
                "~~~",
                "",
            ]
        )

    return "\n".join(lines).rstrip() + "\n"


def _worker_log(message: str) -> None:
    """Escribe una línea con marca de tiempo al log/stdout del worker."""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{stamp}] [Obsidian worker] {message}", flush=True)


def _read_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _wrap_command(command: list[str]) -> list[str]:
    """Permite lanzar scripts .cmd/.bat de Windows mediante cmd.exe."""
    if os.name == "nt" and command and command[0].lower().endswith((".cmd", ".bat")):
        return [os.environ.get("COMSPEC", "cmd.exe"), "/c", *command]
    return command


def _find_code_command() -> list[str] | None:
    candidates = ["code"]
    if os.name == "nt":
        # En Windows, `code` suele ser un script de shell de Git Bash: se
        # prefieren los lanzadores .cmd/.exe que CreateProcess puede ejecutar.
        candidates = ["code.cmd", "code.exe", "code"]
    for candidate in candidates:
        command = shutil.which(candidate)
        if command:
            return _wrap_command([command])
    return None


def _clean_acta_output(text: str) -> str:
    """Limpia ANSI/cercas externas que algunos CLIs añaden a la respuesta."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    text = re.sub(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])", "", text).strip()
    if not text:
        return ""
    lines = text.splitlines()
    first = lines[0].strip().lower()
    if len(lines) >= 2 and first in {"```", "```markdown", "```md"} and lines[-1].strip() == "```":
        lines = lines[1:-1]
    cleaned = "\n".join(lines).strip()
    return cleaned + "\n" if cleaned else ""


def _write_acta_atomic(output: Path, content: str) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    temp_output = output.with_suffix(output.suffix + ".tmp")
    with temp_output.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
    os.replace(temp_output, output)


def _build_headless_prompt(agent_text: str, draft_text: str, output_path: Path) -> str:
    agent_block = agent_text.strip() or "(No se encontró el archivo del agente; aplica las reglas del borrador.)"
    return (
        "Sigue las instrucciones del agente `acta-obsidian` y redacta el acta final "
        "de sesión a partir del borrador adjunto.\n"
        f"La ruta final prevista es: {output_path}\n"
        "El worker guardará tu respuesta directamente en esa ruta; no necesitas usar "
        "herramientas ni modificar archivos.\n"
        "Devuelve ÚNICAMENTE el Markdown completo del acta (con frontmatter YAML), "
        "sin cercas de código, sin explicaciones y sin texto adicional.\n\n"
        "=== INICIO AGENTE acta-obsidian.agent.md ===\n"
        f"{agent_block}\n"
        "=== FIN AGENTE ===\n\n"
        "=== INICIO BORRADOR DE SESIÓN ===\n"
        f"{draft_text.strip()}\n"
        "=== FIN BORRADOR ===\n"
    )


def _headless_candidates() -> list[tuple[str, list[str]]]:
    candidates: list[tuple[str, list[str]]] = []
    copilot = shutil.which("copilot")
    if copilot:
        candidates.append(("copilot", _wrap_command([copilot])))
    gh = shutil.which("gh")
    if gh:
        candidates.append(("gh copilot", _wrap_command([gh, "copilot"])))
    return candidates


def _run_headless(command: list[str], prompt: str, label: str) -> str | None:
    """Ejecuta la inferencia headless y devuelve la respuesta o None si falla."""
    # En Windows los lanzadores .cmd/.bat no admiten bien prompts largos con
    # comillas en argv; en ese caso se envía el prompt por stdin (modo pipe).
    is_batch = any(str(part).lower().endswith((".cmd", ".bat")) for part in command)
    use_stdin = is_batch or (os.name == "nt" and len(prompt) > 24000)
    args = list(command)
    if not use_stdin:
        args.extend(["-p", prompt])
    args.extend(["-s", "--no-ask-user"])

    try:
        timeout = float(os.environ.get("CELL_AGENT_TIMEOUT", "900"))
    except ValueError:
        timeout = 900.0

    env = os.environ.copy()
    env.setdefault("NO_COLOR", "1")
    env["GH_PROMPT_DISABLED"] = "1"

    _worker_log(f"Ejecutando inferencia headless con {label}...")
    run_kwargs: dict = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "env": env,
    }
    if use_stdin:
        run_kwargs["input"] = prompt
    else:
        run_kwargs["stdin"] = subprocess.DEVNULL

    try:
        completed = subprocess.run(args, **run_kwargs)
    except subprocess.TimeoutExpired:
        _worker_log(f"{label}: tiempo de espera agotado ({timeout:.0f}s).")
        return None
    except OSError as exc:
        _worker_log(f"{label}: no se pudo ejecutar ({exc}).")
        return None

    _worker_log(f"{label}: código de salida {completed.returncode}.")
    if completed.stderr.strip():
        _worker_log(f"{label} stderr: {completed.stderr.strip()[-4000:]}")
    if completed.returncode != 0:
        if completed.stdout.strip():
            _worker_log(f"{label} stdout: {completed.stdout.strip()[-2000:]}")
        return None
    return completed.stdout


def _save_acta(output: Path, content: str, draft: Path) -> bool:
    try:
        _write_acta_atomic(output, content)
    except OSError as exc:
        _worker_log(f"No se pudo guardar el acta {output}: {exc}")
        return False
    _worker_log(f"Acta final guardada: {output} ({len(content)} caracteres).")
    try:
        draft.unlink()
        _worker_log(f"Borrador eliminado: {draft}")
    except OSError as exc:
        _worker_log(f"AVISO: no se pudo eliminar el borrador {draft}: {exc}")
    return True


def _run_code_chat(draft: Path, agent: Path, output: Path) -> bool:
    prefix = _find_code_command()
    if not prefix:
        _worker_log("Fallback VS Code chat: el comando `code` no está disponible en PATH.")
        return False
    prompt = (
        "Sigue las instrucciones del agente y guarda el acta final "
        f"directamente en {output}"
    )
    args = prefix + [
        "chat",
        "-m",
        "agent",
        "--add-file",
        str(draft),
        "--add-file",
        str(agent),
        prompt,
    ]
    _worker_log(
        "Fallback VS Code chat: `code chat -m agent --add-file <borrador> "
        "--add-file <agente> ...`"
    )
    try:
        completed = subprocess.run(args, stdin=subprocess.DEVNULL, timeout=180)
    except subprocess.TimeoutExpired:
        _worker_log("VS Code chat: tiempo de espera agotado.")
        return False
    except OSError as exc:
        _worker_log(f"VS Code chat: no se pudo ejecutar ({exc}).")
        return False
    _worker_log(f"VS Code chat: código de salida {completed.returncode}.")
    return completed.returncode == 0


def run_worker(draft_arg: str, agent_arg: str, output_arg: str) -> int:
    """Worker desacoplado: cascada CLI headless -> code chat -> code borrador."""
    _configure_stdout()
    _worker_log(f"Inicio del worker (PID {os.getpid()}).")
    if not draft_arg or not output_arg:
        _worker_log("Faltan --draft o --output; no se puede continuar.")
        return 1

    draft = Path(draft_arg)
    output = Path(output_arg)
    agent = Path(agent_arg) if agent_arg else Path("")

    if not draft.is_file():
        _worker_log(f"No existe el borrador {draft}; no se genera acta.")
        return 1
    try:
        draft_text = _read_text_file(draft)
    except OSError as exc:
        _worker_log(f"No se pudo leer el borrador {draft}: {exc}")
        return 1
    if not draft_text.strip():
        _worker_log(f"El borrador {draft} está vacío; no se genera acta.")
        return 1

    agent_text = ""
    if agent.is_file():
        try:
            agent_text = _read_text_file(agent)
            _worker_log(f"Agente cargado: {agent}")
        except OSError as exc:
            _worker_log(f"AVISO: no se pudo leer el agente {agent}: {exc}")
    else:
        _worker_log(f"AVISO: no existe el agente {agent}; se usará el prompt del borrador.")

    prompt = _build_headless_prompt(agent_text, draft_text, output)
    candidates = _headless_candidates()
    if not candidates:
        _worker_log("No se encontró `copilot` ni `gh copilot` en PATH.")

    for label, command in candidates:
        raw = _run_headless(command, prompt, label)
        if raw is None:
            continue
        content = _clean_acta_output(raw)
        if not content:
            _worker_log(f"{label}: respuesta vacía; se prueba el siguiente fallback.")
            continue
        if not content.startswith("---"):
            _worker_log(f"{label}: aviso, la respuesta no comienza con frontmatter YAML.")
        if _save_acta(output, content, draft):
            return 0
        return 1

    # Sin inferencia headless utilizable: fallback a VS Code chat y, por último,
    # abrir el borrador con `code "<BORRADOR>"`.
    if os.environ.get("CELL_NO_OPEN"):
        _worker_log("Sin CLI headless y CELL_NO_OPEN activo; el borrador queda pendiente.")
        return 0

    if _run_code_chat(draft, agent, output):
        _worker_log(f"VS Code chat lanzado; acta final solicitada en {output}.")
        return 0

    _worker_log("code chat no disponible o falló; abriendo el borrador en VS Code como último fallback.")
    if open_in_vscode(draft):
        _worker_log("Borrador abierto en VS Code para continuar manualmente.")
    else:
        _worker_log(f"No se pudo abrir VS Code; el borrador queda en {draft}.")
    return 0


def _resolve_agent_path() -> Path:
    override = os.environ.get("CELL_AGENT_MD")
    if override:
        return Path(override)

    roots: list[Path] = []
    repo_env = os.environ.get("CELL_REPO_ROOT")
    if repo_env:
        roots.append(Path(repo_env))
    roots.append(Path.cwd())

    for root in roots:
        candidate = root / AGENT_REL_PATH
        if candidate.is_file():
            return candidate

    if not repo_env:
        try:
            completed = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=str(Path.cwd()),
                capture_output=True,
                text=True,
                timeout=5,
            )
            if completed.returncode == 0 and completed.stdout.strip():
                repo_root = Path(completed.stdout.strip())
                candidate = repo_root / AGENT_REL_PATH
                if candidate.is_file():
                    return candidate
                return candidate
        except (OSError, subprocess.SubprocessError):
            pass

    base = roots[0] if roots else PROJECT_DIR
    return base / AGENT_REL_PATH


def _spawn_worker(draft: Path, agent: Path, output: Path) -> bool:
    """Lanza el worker con Popen desacoplado; nunca bloquea al proceso padre."""
    python_exe = sys.executable or shutil.which("python") or shutil.which("python3") or "python"
    command = [
        python_exe,
        str(Path(__file__).resolve()),
        "--worker",
        "--draft",
        str(draft),
        "--agent",
        str(agent),
        "--output",
        str(output),
    ]
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    handle = None
    try:
        WORKER_LOG.parent.mkdir(parents=True, exist_ok=True)
        handle = WORKER_LOG.open("ab")
        popen_kwargs: dict = {
            "stdin": subprocess.DEVNULL,
            "stdout": handle,
            "stderr": subprocess.STDOUT,
            "close_fds": True,
            "env": env,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        else:
            popen_kwargs["start_new_session"] = True
        process = subprocess.Popen(command, **popen_kwargs)
    except Exception as exc:  # Popen desacoplado: reportar sin romper el push.
        message = f"[Obsidian] No se pudo lanzar el worker: {exc}\n"
        print(message, file=sys.stderr, end="")
        if handle is not None:
            try:
                handle.write(message.encode("utf-8"))
            except OSError:
                pass
        return False
    finally:
        if handle is not None:
            try:
                handle.close()
            except OSError:
                pass

    print(f"[Obsidian] Worker en segundo plano lanzado (PID {process.pid}).")
    return True


def _parse_worker_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--draft", default="")
    parser.add_argument("--agent", default="")
    parser.add_argument("--output", default="")
    args, _ = parser.parse_known_args(argv)
    return args


def open_in_vscode(path: Path) -> bool:
    """Abre el borrador con `code` si está disponible; nunca bloquea."""
    if os.environ.get("CELL_NO_OPEN"):
        return False
    prefix = _find_code_command()
    if not prefix:
        return False
    try:
        subprocess.Popen(
            prefix + [str(path)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
        return True
    except OSError:
        return False


def main() -> int:
    _configure_stdout()

    if not BUFFER.exists():
        return 0
    try:
        raw = BUFFER.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"[Obsidian] No se pudo leer {BUFFER}: {exc}", file=sys.stderr)
        return 1

    if not raw.strip():
        return 0

    commits = parse_blocks(raw)
    if not commits:
        print("[Obsidian] El buffer no contiene commits válidos; no se genera acta.", file=sys.stderr)
        return 1

    PENDING_DIR.mkdir(parents=True, exist_ok=True)
    try:
        ACTA_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"[Obsidian] No se pudo crear {ACTA_DIR}: {exc}", file=sys.stderr)
        return 1
    now = datetime.now()
    safe_project = re.sub(r"[^A-Za-z0-9._-]+", "-", PROJECT_NAME).strip("-") or "proyecto"
    timestamp = now.strftime("%Y-%m-%d_%H-%M")
    base_name = f"Sesion_{safe_project}_{timestamp}"
    target = PENDING_DIR / f"{base_name}.md"
    suffix = 2
    while target.exists():
        target = PENDING_DIR / f"{base_name}-{suffix}.md"
        suffix += 1

    markdown = build_markdown(commits, now)
    temp_target = target.with_suffix(".md.tmp")
    try:
        with temp_target.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(markdown)
        os.replace(temp_target, target)
    except OSError as exc:
        print(f"[Obsidian] No se pudo escribir el borrador: {exc}", file=sys.stderr)
        try:
            temp_target.unlink(missing_ok=True)
        except OSError:
            pass
        return 1

    # El buffer se limpia solo cuando el borrador quedó guardado correctamente.
    try:
        BUFFER.write_text("", encoding="utf-8")
    except OSError as exc:
        print(f"[Obsidian] Borrador creado, pero no se pudo limpiar el buffer: {exc}", file=sys.stderr)

    acta_base = f"Acta_{safe_project}_{timestamp}"
    acta_target = ACTA_DIR / f"{acta_base}.md"
    suffix = 2
    while acta_target.exists():
        acta_target = ACTA_DIR / f"{acta_base}-{suffix}.md"
        suffix += 1

    # Worker desacoplado: el push no espera por Copilot ni por VS Code.
    agent_path = _resolve_agent_path()
    spawned = _spawn_worker(target, agent_path, acta_target)
    print(f"[Obsidian] Borrador generado: {target}")
    if spawned:
        print(f"[Obsidian] Acta final prevista: {acta_target}")
        print(f"[Obsidian] Log del worker: {WORKER_LOG}")
        return 0

    print("[Obsidian] No se pudo lanzar el worker; se abre el borrador en VS Code.", file=sys.stderr)
    opened = open_in_vscode(target)
    if opened:
        print("[Obsidian] Abriendo el borrador en Visual Studio Code...")
    else:
        print(f"[Obsidian] Abre manualmente el archivo o ejecuta: code \"{target}\"")
    print("[Obsidian] Adjúntalo en Copilot Chat y guarda el acta en BaseDocumental/desarrollo/.")
    return 0


if __name__ == "__main__":
    try:
        worker_args = _parse_worker_args(sys.argv[1:])
        if worker_args.worker:
            sys.exit(run_worker(worker_args.draft, worker_args.agent, worker_args.output))
        sys.exit(main())
    except Exception as exc:  # Red de seguridad: el push nunca debe fallar.
        traceback.print_exc()
        print(f"[Obsidian] Error inesperado: {exc}", file=sys.stderr)
        sys.exit(1)
PREPARAR_ACTA_PY

# Ruta de actas en BaseDocumental/desarrollo (hermano de la raíz del repo).
sed -i.bak "s|__BASE_DOCUMENTAL_DIR__|${BASE_DOCUMENTAL_ACTA_DIR}|g" "$PROJECT_DIR/preparar_acta.py" 2>/dev/null \
  && rm -f "$PROJECT_DIR/preparar_acta.py.bak"

# --- 7. Hook pre-push ---------------------------------------------------------
cat > "$HOOKS_DIR/pre-push" <<'PRE_PUSH_HOOK'
#!/usr/bin/env bash
# pre-push — consolida el borrador de acta antes de publicar.
# Nunca bloquea el push: cualquier fallo termina con exit 0.
[ -n "${CELL_TRACKER_DISABLED:-}" ] && exit 0

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
PROJECT_NAME="$(basename "$REPO_ROOT")"
OBSIDIAN_BASE="${OBSIDIAN_DEV_LOGS_ROOT:-$HOME/Obsidian_Dev_Logs}"
PROJECT_DIR="$OBSIDIAN_BASE/$PROJECT_NAME"
BUFFER="$PROJECT_DIR/.temp_commits.log"
SCRIPT="$PROJECT_DIR/preparar_acta.py"

# Nada que hacer si no hay commits apilados.
[ -s "$BUFFER" ] || exit 0

if [ ! -f "$SCRIPT" ]; then
  printf '[Obsidian] No existe %s. Ejecuta ./cell.sh para reinstalarlo.\n' "$SCRIPT" >&2
  exit 0
fi

# --- Localizar Python (sin dependencias externas) ----------------------------
PYTHON_BIN=()
for candidate in python python3; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys' >/dev/null 2>&1; then
    PYTHON_BIN=("$candidate")
    break
  fi
done
if [ ${#PYTHON_BIN[@]} -eq 0 ] && command -v py >/dev/null 2>&1 && py -3 -c 'import sys' >/dev/null 2>&1; then
  PYTHON_BIN=(py -3)
fi
if [ ${#PYTHON_BIN[@]} -eq 0 ]; then
  printf '[Obsidian] Python no está disponible; el borrador queda pendiente para el próximo push.\n' >&2
  exit 0
fi

export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
export CELL_REPO_ROOT="$REPO_ROOT"

printf '[Obsidian] Preparando borrador de acta para %s...\n' "$PROJECT_NAME"
"${PYTHON_BIN[@]}" "$SCRIPT" || true
exit 0
PRE_PUSH_HOOK

# --- 8. Permisos y script reutilizable ---------------------------------------
chmod +x "$HOOKS_DIR/post-commit" "$HOOKS_DIR/pre-push" "$PROJECT_DIR/preparar_acta.py" 2>/dev/null || true
chmod +x "$0" 2>/dev/null || true

# Si cell.sh se ejecutó desde otro repositorio, dejarlo instalado en la raíz.
SCRIPT_PATH="$(cd -- "$(dirname -- "$0")" >/dev/null 2>&1 && pwd)/$(basename -- "$0")"
if [ "$SCRIPT_PATH" != "$REPO_ROOT/cell.sh" ] && [ ! -f "$REPO_ROOT/cell.sh" ]; then
  cp "$SCRIPT_PATH" "$REPO_ROOT/cell.sh" 2>/dev/null && chmod +x "$REPO_ROOT/cell.sh" 2>/dev/null || true
fi

# --- 9. Resumen ---------------------------------------------------------------
printf '\n'
printf '==============================================================\n'
printf ' Sistema de trazabilidad Obsidian + Copilot instalado\n'
printf '==============================================================\n'
printf ' Proyecto        : %s\n' "$PROJECT_NAME"
printf ' Raíz Git        : %s\n' "$REPO_ROOT"
printf ' Bóveda Obsidian : %s\n' "$PROJECT_DIR"
printf '   ├── Sesiones_Pendientes  : %s\n' "$PENDING_DIR"
printf '   └── .temp_commits.log    : %s\n' "$BUFFER"
printf ' Actas finales   : %s\n' "$ACTA_DIR"
printf ' Hooks           : %s/post-commit\n' "$HOOKS_DIR"
printf '                   %s/pre-push\n' "$HOOKS_DIR"
printf ' Script Python   : %s/preparar_acta.py\n' "$PROJECT_DIR"
printf ' Worker log      : %s/.agent_worker.log\n' "$PROJECT_DIR"
printf ' Agente Copilot  : %s\n' "$AGENT_MD"
printf '%s\n' '--------------------------------------------------------------'
printf ' Flujo: commit -> buffer -> git push -> borrador -> worker\n'
printf '        -> acta final automática en BaseDocumental/desarrollo/\n'
printf '==============================================================\n\n'
exit 0
