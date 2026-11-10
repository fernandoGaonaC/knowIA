# 02 — Taller práctico: construye tu agente resumidor de documentos PM99

> **Duración:** 1 hora y 10 minutos
> **Prerrequisito:** haber completado **`01-prerequisitos.md`**. Debes tener `D:\taller-agente` con `.venv`, dependencias instaladas y `python hola_mundo.py` funcionando.
> **Nivel:** cero conocimiento previo de agentes. Todo el código está listo para copiar y pegar.

---

## Agenda y control de tiempo

| Paso | Qué haces | Min | Acumulado |
|---|---|---|---|
| 0 | Verificación express del ambiente | 3 | 0:03 |
| 1 | Estructura de carpetas del proyecto | 4 | 0:07 |
| 2 | La **tool**: leer el documento Word | 12 | 0:19 |
| 3 | La **skill**: `SKILL.md` con las reglas del resumen | 10 | 0:29 |
| 4 | El **agente declarativo** (`.agent.yaml`) y su cargador | 12 | 0:41 |
| 5 | Ejecutar por **CLI** | 10 | 0:51 |
| 6 | Exponerlo como **API** y probar en **Postman** | 15 | 1:06 |
| 7 | *(Opcional si sobra tiempo)* DevUI visual | 4 | 1:10 |

> ⏱️ **Si vamos apretados de tiempo, el paso 7 se omite.** Los pasos 1 a 6 son el mínimo obligatorio.

---

## Antes de empezar: el mapa mental

Un agente de MAF se compone de tres cosas:

```
        ┌──────────────────────────────────────────────┐
        │                  AGENTE                      │
        │  (GitHubCopilotAgent)                        │
        │                                              │
        │  1. INSTRUCTIONS  → quién es y cómo responde │  ← agents/resumidor.agent.yaml
        │  2. SKILL         → conocimiento del dominio │  ← skills/resumen-pm99/SKILL.md
        │  3. TOOLS         → qué puede HACER          │  ← src/tools_word.py
        └──────────────────────────────────────────────┘
                              │
                              ▼
                   Modelo de GitHub Copilot
```

- La **tool** es una función Python normal decorada con `@tool`. El modelo decide **solo** cuándo llamarla.
- La **skill** es un archivo Markdown que se inyecta dentro de las instrucciones: es el "manual" del agente.
- El **agente declarativo** es un YAML: cambiar el comportamiento no exige tocar código Python.

> 🔗 **¿De dónde sale el modelo?** De **tu** licencia de GitHub Copilot. `GitHubCopilotAgent` lanza el CLI `copilot` como subproceso y reutiliza la sesión que autenticaste con `/login` en los prerrequisitos. Por eso en el `.env` solo va el **nombre del modelo** (`GITHUB_COPILOT_MODEL`) y **ningún token**.

---

## Paso 0 — Verificación express (3 min)

1. Abre **Visual Studio Code**.
2. Menú `Archivo` → `Abrir carpeta...` → selecciona **`D:\taller-agente`** → `Seleccionar carpeta`.
3. Abre la terminal integrada: menú `Terminal` → `Nueva terminal` (o `` Ctrl+Ñ ``).
4. En la terminal, ejecuta **una línea a la vez**:

```powershell
.\.venv\Scripts\Activate.ps1
```

```powershell
python -c "import agent_framework, agent_framework_github_copilot, docx, fastapi, yaml; print('LIBRERIAS OK')"
```

```powershell
copilot --version
```

✅ **Vas bien si:** el prompt muestra `(.venv)`, se imprime `LIBRERIAS OK` y `copilot --version` devuelve un número.

5. Confirma que la vinculación con tu cuenta de Copilot sigue viva (usa el archivo del documento de prerrequisitos):

```powershell
python hola_mundo.py
```

✅ **Vas bien si imprime `AMBIENTE OK`.** Esto confirma que el Microsoft Agent Framework está instalado y que tu licencia de GitHub Copilot está respondiendo.

❌ **Si sale `Authentication failed` o `Failed to fetch OAuth user login`:** tu sesión de Copilot expiró o falta el proxy en esta terminal. Ejecuta:

```powershell
$env:HTTP_PROXY="http://10.1.6.3:80"; $env:HTTPS_PROXY="http://10.1.6.3:80"; $env:NO_PROXY="localhost,127.0.0.1,.local,.corp"
copilot            # dentro:  /login    y luego  /exit
```

❌ **Si algo más falla**, avisa YA al instructor. Atajo de emergencia mientras te ayudan:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned   # si Activate.ps1 no corre
pip install -r requirements.txt                                        # si faltan librerías
```

---

## Paso 1 — Estructura de carpetas (4 min)

En la terminal integrada de VS Code, con `(.venv)` activo, pega **todo el bloque** de una sola vez:

```powershell
New-Item -ItemType Directory -Force -Path "src" | Out-Null
New-Item -ItemType Directory -Force -Path "agents" | Out-Null
New-Item -ItemType Directory -Force -Path "skills\resumen-pm99" | Out-Null
New-Item -ItemType Directory -Force -Path "docs" | Out-Null
New-Item -ItemType Directory -Force -Path "salida" | Out-Null
New-Item -ItemType Directory -Force -Path "postman" | Out-Null
Get-ChildItem -Directory | Select-Object Name
```

✅ **Vas bien si ves listadas:** `.venv`, `agents`, `docs`, `postman`, `salida`, `skills`, `src`.

Estructura final que vas a construir:

```
D:\taller-agente\
├── .env                                  ← ya lo creaste en prerrequisitos
├── requirements.txt                      ← ya lo creaste en prerrequisitos
├── hola_mundo.py                         ← ya lo creaste en prerrequisitos
├── agents\
│   └── resumidor.agent.yaml              ← PASO 4
├── skills\
│   └── resumen-pm99\
│       └── SKILL.md                      ← PASO 3
├── docs\
│   └── PM99 - Flexibilización ....docx   ← documento de entrada
├── salida\                               ← aquí caen los resúmenes .md
├── postman\
│   └── Taller-Agente-PM99.postman_collection.json  ← PASO 6
└── src\
    ├── tools_word.py                     ← PASO 2
    ├── agente.py                         ← PASO 4
    ├── cli.py                            ← PASO 5
    ├── api.py                            ← PASO 6
    └── devui.py                          ← PASO 7 (opcional)
```

### Confirma que el documento PM99 está en su sitio

```powershell
Get-ChildItem .\docs\*.docx | Select-Object Name, Length
```

✅ **Vas bien si aparece** `PM99 - Flexibilización Políticas de Libranza.docx`.
❌ **Si la carpeta está vacía:** ve al **Anexo A** al final de este documento y genera el PM99 de ejemplo (toma 1 minuto).

---

## Paso 2 — La TOOL: leer el documento Word (12 min)

### 2.1 ¿Qué es una tool?

Es una función Python que el **modelo puede invocar por su cuenta**. Tú no la llamas: describes qué hace, y el LLM decide cuándo usarla. Esto se llama *function calling*.

Tres cosas importan:
- **`name`**: el identificador que ve el modelo.
- **`description`**: la explicación que lee el modelo para decidir si la usa. **Es la parte más importante.**
- **Los tipos `Annotated`**: MAF los convierte automáticamente en el esquema JSON de los parámetros.

### 2.2 Crear el archivo

En VS Code, clic derecho sobre la carpeta **`src`** en el explorador de la izquierda → **`Nuevo archivo...`** → nómbralo **`tools_word.py`** y presiona Enter.

Pega este contenido completo:

```python
"""
Tool de MAF para leer documentos de especificaciones PM99 en formato Word (.docx).

El modelo la invoca automáticamente cuando necesita el contenido de un documento.
"""
from pathlib import Path
from typing import Annotated

from agent_framework import tool
from docx import Document

# Límite de seguridad para no desbordar la ventana de contexto del modelo.
MAX_CARACTERES = 60_000


@tool(
    name="leer_documento_word",
    description=(
        "Lee un documento de especificaciones PM99 en formato Word (.docx) y "
        "devuelve TODO su contenido como texto plano: títulos, párrafos y tablas. "
        "Úsala SIEMPRE antes de resumir o responder sobre un documento. "
        "No inventes contenido: si necesitas datos del documento, llama a esta tool."
    ),
)
def leer_documento_word(
    ruta: Annotated[str, "Ruta completa del archivo .docx que se debe leer"],
) -> str:
    """Extrae el texto de un .docx y lo devuelve estructurado."""
    archivo = Path(ruta.strip().strip('"').strip("'")).expanduser()

    # --- Validaciones ---
    if not archivo.exists():
        return f"ERROR: no existe el archivo '{archivo}'."
    if archivo.suffix.lower() != ".docx":
        return (
            f"ERROR: solo se admiten archivos .docx (se recibió '{archivo.suffix}'). "
            "Si el archivo es .doc, ábrelo en Word y guárdalo como .docx."
        )

    try:
        documento = Document(str(archivo))
    except Exception as error:
        return f"ERROR abriendo el documento: {error}"

    partes: list[str] = [f"DOCUMENTO: {archivo.name}", ""]

    # --- Párrafos (marcando los títulos con [H1], [H2], ...) ---
    for parrafo in documento.paragraphs:
        texto = parrafo.text.strip()
        if not texto:
            continue
        estilo = (parrafo.style.name or "").lower()
        if estilo.startswith(("heading", "titulo", "título")):
            digitos = "".join(c for c in estilo if c.isdigit())
            nivel = int(digitos) if digitos else 1
            partes.append(f"[H{nivel}] {texto}")
        else:
            partes.append(texto)

    # --- Tablas (muy importantes en un PM99: parámetros, control de cambios, etc.) ---
    for indice, tabla in enumerate(documento.tables, start=1):
        partes.append("")
        partes.append(f"[TABLA {indice}]")
        for fila in tabla.rows:
            celdas = [celda.text.strip().replace("\n", " ") for celda in fila.cells]
            partes.append(" | ".join(celdas))

    texto_final = "\n".join(partes)

    if len(texto_final) > MAX_CARACTERES:
        texto_final = (
            texto_final[:MAX_CARACTERES]
            + "\n\n[... documento truncado por longitud; se omitió el final ...]"
        )

    return texto_final
```

Guarda con `Ctrl+S`.

### 2.3 Punto de verificación

Prueba la tool **sin el agente**, llamando directamente a la función que envuelve:

```powershell
python -c "import sys; sys.path.insert(0,'src'); from tools_word import leer_documento_word; import glob; ruta=glob.glob('docs/*.docx')[0]; texto=leer_documento_word.func(ruta); print(texto[:800])"
```

✅ **Vas bien si ves** las primeras líneas del documento, algo como:
```
DOCUMENTO: PM99 - Flexibilización Políticas de Libranza.docx

Control de cambios
Proyecto
Definiciones:
Que es un Fondo: es una entidad o mecanismo financiero que respalda a personas o empresas...
```

(más abajo, en el mismo texto, aparecerán los bloques `[TABLA 1]`, `[TABLA 2]`, … con las filas separadas por ` | `).

❌ **`IndexError: list index out of range`** → no hay ningún `.docx` en `docs\`. Ve al Anexo A.
❌ **`ModuleNotFoundError: No module named 'docx'`** → falta la librería: `pip install python-docx`.
❌ **`AttributeError: 'FunctionTool' object has no attribute 'func'`** → estás en otra versión de MAF; prueba con `leer_documento_word.invoke(...)` o simplemente sigue al paso 3, la validación real la haremos con el agente.

---

## Paso 3 — La SKILL: el manual del agente (10 min)

### 3.1 ¿Qué es una skill?

Es un archivo `SKILL.md` con el **conocimiento del dominio** y el **formato de salida esperado**. Se inyecta dentro de las instrucciones del agente al crearlo. Ventaja: cualquier persona de negocio puede ajustarlo sin saber Python.

### 3.2 Crear el archivo

Clic derecho sobre la carpeta **`skills\resumen-pm99`** → `Nuevo archivo...` → **`SKILL.md`**.

Pega el contenido completo:

````markdown
---
name: resumen-pm99
description: Guía para leer documentos PM99 de especificaciones y producir un resumen ejecutivo en Markdown
---

# Skill: Resumen de documentos PM99

## Qué es un PM99

Un **PM99** es el documento formal de **especificación de requerimientos** del banco.
Lo redacta el área solicitante junto con el líder técnico, y es el insumo con el que
las fábricas de software estiman y construyen.

## Estructura típica de un PM99

Un PM99 suele contener, en este orden, algunas o todas estas secciones:

1. **Control de cambios** — tabla con versión, fecha, descripción de la necesidad y autor.
2. **Datos del proyecto** — vicepresidencia, área solicitante, gerente de proyecto (líder de negocio), líder técnico, business partner.
3. **Definiciones** — glosario de términos del negocio usados en el documento.
4. **Resumen ejecutivo del proyecto** — la necesidad de negocio en uno o dos párrafos.
5. **Objetivos del proyecto** — resultados medibles esperados.
6. **Alcance del proyecto** — qué SÍ entra y qué NO entra; productos, segmentos, canales y aplicativos impactados.
7. **Otros proyectos relacionados** — dependencias con otras iniciativas.
8. **Supuestos** y **Restricciones**.
9. **Mapa de procesos** — el corazón del documento. Detalla, proceso por proceso y etapa por etapa
   (Campañas, Vinculación, Gestión Integral de Oferta, Oferta Informada, Radica Solicitud,
   Verificación, Análisis, Visación, Legalización/Desembolso, Activación de Producto, etc.),
   los cambios requeridos en cada aplicativo.
10. **Anexos** — tablas de parámetros, formatos, pantallas de referencia.

> En el texto extraído verás marcas `[H1]`, `[H2]`… para los títulos y bloques `[TABLA n]`
> con las filas separadas por ` | `. Úsalas para reconstruir la jerarquía y las tablas.

## Cómo debes trabajar

1. **Primero llama a la tool `leer_documento_word`** con la ruta que te dieron. Nunca resumas sin leer.
2. Identifica las secciones descritas arriba. Si alguna no existe en el documento, **omítela** en el resumen; no la inventes.
3. Presta atención especial a:
   - Los **aplicativos impactados** (SB12, Starforce, STAR4U, Bank Master, SAG, SAP, Adminfo, Simulador, Provisionador…).
   - Las **reglas de negocio parametrizables** (rangos, porcentajes, perfiles, plazos).
   - Las **integraciones con terceros**.
   - Lo que el documento dice **explícitamente que NO está en alcance**.
4. Conserva las cifras exactas (porcentajes, plazos, montos, perfiles). **No redondees ni aproximes.**
5. Si un dato no aparece en el documento, escribe `No especificado en el documento`.

## Formato de salida OBLIGATORIO

Responde **únicamente con Markdown**, sin texto introductorio ni despedidas, con esta plantilla:

```
# Resumen ejecutivo — <título del documento>

## 1. Identificación
| Campo | Valor |
|---|---|
| Documento | ... |
| Versión | ... |
| Vicepresidencia | ... |
| Área solicitante | ... |
| Líder de negocio | ... |
| Líder técnico | ... |

## 2. Necesidad de negocio
<2 a 4 frases>

## 3. Objetivos
- ...

## 4. Alcance
### Incluye
- ...
### No incluye
- ...

## 5. Aplicativos y sistemas impactados
| Aplicativo | Impacto principal |
|---|---|
| ... | ... |

## 6. Reglas de negocio clave
- ...

## 7. Procesos y etapas afectadas
| Proceso | Etapa | Cambio requerido |
|---|---|---|
| ... | ... | ... |

## 8. Integraciones con terceros
- ...

## 9. Supuestos y restricciones
- **Supuestos:** ...
- **Restricciones:** ...

## 10. Riesgos y puntos por aclarar
- ...
```

## Reglas duras

- Responde **siempre en español**.
- **No inventes** información que no esté en el documento.
- Máximo **2 páginas** de resumen (aprox. 900 palabras).
- La sección 10 la deduces tú a partir de ambigüedades, "TBD" o definiciones pendientes que encuentres.
- No incluyas explicaciones sobre tu propio proceso ni menciones que usaste una herramienta.
````

Guarda con `Ctrl+S`.

✅ **Punto de verificación:** el archivo `skills\resumen-pm99\SKILL.md` existe y en el explorador de VS Code se ve el ícono de Markdown.

---

## Paso 4 — El AGENTE declarativo y su cargador (12 min)

### 4.1 El archivo YAML del agente

Clic derecho sobre la carpeta **`agents`** → `Nuevo archivo...` → **`resumidor.agent.yaml`**.

```yaml
name: ResumidorPM99
description: Lee documentos de especificaciones PM99 en Word y genera un resumen ejecutivo en Markdown
type: specialist
model: gpt-5.4-mini
skill: resumen-pm99
instructions: |
  Eres un analista funcional senior del banco, experto en leer documentos de
  especificacion PM99 y sintetizarlos para comites de arquitectura y fabricas
  de software.

  PROTOCOLO OBLIGATORIO:
  1. El usuario te dara la RUTA de un archivo .docx.
  2. Llama SIEMPRE primero a la tool 'leer_documento_word' con esa ruta.
     Nunca respondas sin haber leido el documento.
  3. Si la tool devuelve un texto que empieza con 'ERROR', reportalo de forma
     clara al usuario y no continues.
  4. Con el contenido obtenido, construye el resumen siguiendo EXACTAMENTE la
     plantilla de la guia de la skill.

  Respondes en espanol, en Markdown puro, sin saludos ni despedidas y sin
  explicar tu proceso interno.
```

> ℹ️ **¿Por qué YAML?** Porque mañana un analista puede cambiar el tono, el formato o las reglas del agente sin abrir un solo archivo `.py`. Es el mismo patrón que usa la plataforma de agentes del banco.

Guarda con `Ctrl+S`.

### 4.2 El cargador Python

Clic derecho sobre **`src`** → `Nuevo archivo...` → **`agente.py`**.

```python
"""
Cargador del agente declarativo.

Lee agents/<archivo>.agent.yaml, le inyecta el contenido de la skill y le
conecta las tools disponibles.
"""
import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv
from agent_framework_github_copilot import GitHubCopilotAgent

# Permite ejecutar este archivo desde cualquier carpeta
sys.path.insert(0, str(Path(__file__).resolve().parent))

from tools_word import leer_documento_word  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

DIR_AGENTES = RAIZ / "agents"
DIR_SKILLS = RAIZ / "skills"
MODELO_DEFECTO = os.getenv("GITHUB_COPILOT_MODEL", "gpt-5.4-mini")


def _leer_skill(nombre_skill: str) -> str:
    """Devuelve el contenido de skills/<nombre>/SKILL.md sin el frontmatter."""
    ruta = DIR_SKILLS / nombre_skill / "SKILL.md"
    if not ruta.exists():
        print(f"[aviso] No se encontró la skill '{nombre_skill}' en {ruta}")
        return ""
    texto = ruta.read_text(encoding="utf-8")
    if texto.startswith("---"):
        fin = texto.find("---", 3)
        if fin != -1:
            texto = texto[fin + 3:].strip()
    return texto


def _aprobar_permisos(request, context):
    """Auto-aprueba la ejecución de tools.

    Por defecto el runtime de Copilot DENIEGA toda invocación de tools, y el
    modelo reportaría un error falso. Nuestra tool solo LEE un archivo local,
    así que la aprobamos.
    """
    from copilot.session import PermissionDecisionApproveOnce

    return PermissionDecisionApproveOnce()


def construir_instrucciones(spec: dict) -> str:
    """Instrucciones del YAML + contenido de la skill."""
    instrucciones = (spec.get("instructions") or "").strip()
    nombre_skill = spec.get("skill")
    if nombre_skill:
        contenido = _leer_skill(nombre_skill)
        if contenido:
            instrucciones += "\n\n## Guía de la skill\n\n" + contenido
    return instrucciones


def crear_agente(archivo_yaml: str = "resumidor.agent.yaml", modelo: str | None = None):
    """Crea el GitHubCopilotAgent a partir del YAML declarativo."""
    ruta_yaml = DIR_AGENTES / archivo_yaml
    if not ruta_yaml.exists():
        raise FileNotFoundError(f"No existe el archivo de agente: {ruta_yaml}")

    spec = yaml.safe_load(ruta_yaml.read_text(encoding="utf-8")) or {}
    modelo_final = modelo or spec.get("model") or MODELO_DEFECTO

    return GitHubCopilotAgent(
        name=spec.get("name", "AgenteSinNombre"),
        instructions=construir_instrucciones(spec),
        tools=[leer_documento_word],
        default_options={
            "model": modelo_final,
            "timeout": 300,
            "on_permission_request": _aprobar_permisos,
        },
    )


if __name__ == "__main__":
    # Diagnóstico rápido: no llama al modelo, solo arma el agente.
    spec = yaml.safe_load((DIR_AGENTES / "resumidor.agent.yaml").read_text(encoding="utf-8"))
    a = crear_agente()
    print(f"Agente: {a.name}")
    print(f"Modelo: {spec.get('model') or MODELO_DEFECTO}")
    print(f"Tools: {[leer_documento_word.name]}")
    print(f"Longitud de instrucciones: {len(construir_instrucciones(spec))} caracteres")
    print("AGENTE CONSTRUIDO OK")
```

Guarda con `Ctrl+S`.

### 4.3 Punto de verificación

```powershell
python src\agente.py
```

✅ **Vas bien si ves algo como:**
```
Agente: ResumidorPM99
Modelo: gpt-5.4-mini
Tools: ['leer_documento_word']
Longitud de instrucciones: 4423 caracteres
AGENTE CONSTRUIDO OK
```

❌ **`FileNotFoundError: No existe el archivo de agente`** → el YAML quedó guardado en otra carpeta o con otro nombre. Verifica con `Get-ChildItem .\agents`.
❌ **`yaml.scanner.ScannerError`** → el YAML tiene un problema de indentación. Revisa que después de `instructions: |` **todas** las líneas estén indentadas con **2 espacios**.
❌ **`[aviso] No se encontró la skill`** → revisa que la ruta sea exactamente `skills\resumen-pm99\SKILL.md`.

---

## Paso 5 — Ejecutar el agente por CLI (10 min)

### 5.1 Crear `src\cli.py`

Clic derecho sobre **`src`** → `Nuevo archivo...` → **`cli.py`**.

```python
"""
Interfaz de línea de comandos del agente resumidor de PM99.

Uso:
    python src\\cli.py "D:\\taller-agente\\docs\\PM99 - Flexibilizacion Politicas de Libranza.docx"
    python src\\cli.py "...\\PM99.docx" --salida salida\\resumen.md
"""
import argparse
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agente import crear_agente  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent


async def resumir_documento(ruta_docx: str, modelo: str | None = None) -> str:
    """Le pide al agente el resumen del documento indicado."""
    agente = crear_agente(modelo=modelo)
    mensaje = (
        f"Resume el documento PM99 que se encuentra en la siguiente ruta: {ruta_docx}"
    )
    async with agente as sesion:
        respuesta = await sesion.run(mensaje)
    return str(respuesta)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Genera un resumen ejecutivo en Markdown de un documento PM99 (.docx)."
    )
    parser.add_argument("ruta", help="Ruta del archivo .docx a resumir")
    parser.add_argument("-s", "--salida", help="Archivo .md donde guardar el resumen")
    parser.add_argument("-m", "--modelo", help="Modelo a usar (sobreescribe el del YAML)")
    args = parser.parse_args()

    archivo = Path(args.ruta).expanduser()
    if not archivo.exists():
        print(f"ERROR: no existe el archivo '{archivo}'")
        return 1

    print(f"Documento : {archivo.name}")
    print("Procesando... (la primera llamada puede tardar hasta 2 minutos)\n")

    inicio = time.perf_counter()
    resumen = asyncio.run(resumir_documento(str(archivo.resolve()), args.modelo))
    duracion = time.perf_counter() - inicio

    print("=" * 70)
    print(resumen)
    print("=" * 70)
    print(f"\nTiempo: {duracion:.1f} s")

    if args.salida:
        destino = Path(args.salida)
        if not destino.is_absolute():
            destino = RAIZ / destino
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(resumen, encoding="utf-8")
        print(f"Resumen guardado en: {destino}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

Guarda con `Ctrl+S`.

### 5.2 ¡Ejecutar! 🚀

Primero captura la ruta del documento en una variable (así evitas problemas con los espacios y las tildes del nombre):

```powershell
$doc = (Get-ChildItem .\docs\*.docx | Select-Object -First 1).FullName
$doc
```

Ahora ejecuta el agente:

```powershell
python src\cli.py "$doc"
```

> ⏱️ **Paciencia:** la primera ejecución puede tardar **60 a 120 segundos**. El agente está: (1) arrancando el CLI de Copilot, (2) leyendo el documento con tu tool, (3) generando el resumen.

✅ **Vas bien si ves algo como:**

```
Documento : PM99 - Flexibilización Políticas de Libranza.docx
Procesando... (la primera llamada puede tardar hasta 2 minutos)

======================================================================
# Resumen ejecutivo — PM99 Flexibilización Políticas de Libranza

## 1. Identificación
| Campo | Valor |
|---|---|
| Documento | PM99 - Flexibilización Políticas de Libranza |
| Versión | 1.0 |
| Vicepresidencia | Vicepresidencia de Riesgo |
| Área solicitante | Gerencia de Políticas y Aseguramiento |
...
======================================================================

Tiempo: 74.3 s
```

**🎉 ¡Tu agente ya funciona!** Acabas de ver el ciclo completo: el modelo decidió por sí solo llamar a tu tool `leer_documento_word`, leyó el `.docx` y aplicó el formato de tu skill.

### 5.3 Guardar el resultado en un archivo

```powershell
python src\cli.py "$doc" --salida salida\resumen-pm99.md
```

Luego, en el explorador de VS Code, abre `salida\resumen-pm99.md` y presiona `Ctrl+Shift+V` para ver la **vista previa** del Markdown renderizado.

### 5.4 Solución de problemas del paso 5

| Error | Causa | Solución |
|---|---|---|
| `permission denied` al llamar la tool | Falta el `on_permission_request` | Revisa que `_aprobar_permisos` esté en `default_options` de `agente.py` |
| El resumen sale genérico o inventado | El modelo no llamó a la tool | Verifica el `description` de la tool y el punto 2 del `instructions` del YAML |
| `TimeoutError` | Documento muy grande o red lenta | Sube `"timeout": 300` a `600` en `agente.py` |
| `model not found` | El modelo del `.env` no está habilitado | `copilot` → `/model` → elige otro y actualiza `.env` |
| Tildes se ven como `Ã³` | Codificación de la consola | `chcp 65001` antes de ejecutar |
| `ModuleNotFoundError: agente` | Ejecutaste desde otra carpeta | Ubícate en `D:\taller-agente` (`Set-Location D:\taller-agente`) |

---

## Paso 6 — Exponerlo como API y probarlo en Postman (15 min)

### 6.1 Crear `src\api.py`

Clic derecho sobre **`src`** → `Nuevo archivo...` → **`api.py`**.

```python
"""
API REST del agente resumidor de PM99.

Levantar:  python src\\api.py
Base URL:  http://127.0.0.1:8100
"""
import os
import sys
import time
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agente import crear_agente, MODELO_DEFECTO  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent

# Carpeta permitida para leer documentos. Impide que un cliente pida
# cualquier archivo del disco (path traversal / lectura arbitraria).
BASE_DOCUMENTOS = Path(os.getenv("BASE_DOCUMENTOS", str(RAIZ / "docs"))).resolve()

app = FastAPI(
    title="Agente Resumidor PM99",
    description="Genera resúmenes ejecutivos en Markdown de documentos de especificación PM99.",
    version="1.0.0",
)


class PeticionResumen(BaseModel):
    ruta: str = Field(
        ...,
        description="Ruta del archivo .docx dentro de la carpeta de documentos permitida",
        examples=["D:/taller-agente/docs/PM99 - Flexibilización Políticas de Libranza.docx"],
    )
    modelo: str | None = Field(
        default=None, description="Modelo a usar. Si se omite, usa el del agente."
    )


class RespuestaResumen(BaseModel):
    archivo: str
    modelo: str
    ms: int
    resumen_markdown: str


def _validar_ruta(ruta: str) -> Path:
    """Valida que la ruta exista, sea .docx y esté dentro de BASE_DOCUMENTOS."""
    try:
        archivo = Path(ruta.strip().strip('"')).expanduser().resolve()
    except (OSError, ValueError):
        raise HTTPException(status_code=400, detail="Ruta inválida.")

    if not archivo.is_relative_to(BASE_DOCUMENTOS):
        raise HTTPException(
            status_code=400,
            detail=f"La ruta debe estar dentro de la carpeta permitida: {BASE_DOCUMENTOS}",
        )
    if archivo.suffix.lower() != ".docx":
        raise HTTPException(status_code=400, detail="Solo se admiten archivos .docx.")
    if not archivo.is_file():
        raise HTTPException(status_code=404, detail=f"No se encontró el archivo: {archivo.name}")
    return archivo


@app.get("/api/health", summary="Estado del servicio")
def health() -> dict:
    return {
        "estado": "ok",
        "agente": "ResumidorPM99",
        "modelo": MODELO_DEFECTO,
        "carpeta_documentos": str(BASE_DOCUMENTOS),
    }


@app.get("/api/documentos", summary="Lista los documentos disponibles")
def listar_documentos() -> dict:
    archivos = sorted(p.name for p in BASE_DOCUMENTOS.glob("*.docx"))
    return {"carpeta": str(BASE_DOCUMENTOS), "total": len(archivos), "documentos": archivos}


@app.post("/api/resumir", response_model=RespuestaResumen, summary="Resume un documento PM99")
async def resumir(peticion: PeticionResumen) -> RespuestaResumen:
    archivo = _validar_ruta(peticion.ruta)

    inicio = time.perf_counter()
    agente = crear_agente(modelo=peticion.modelo)
    try:
        async with agente as sesion:
            respuesta = await sesion.run(
                f"Resume el documento PM99 que se encuentra en la siguiente ruta: {archivo}"
            )
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"Error invocando al agente: {error}")

    return RespuestaResumen(
        archivo=archivo.name,
        modelo=peticion.modelo or MODELO_DEFECTO,
        ms=int((time.perf_counter() - inicio) * 1000),
        resumen_markdown=str(respuesta),
    )


if __name__ == "__main__":
    print(f"Carpeta de documentos permitida: {BASE_DOCUMENTOS}")
    print("API en http://127.0.0.1:8100  |  Documentación: http://127.0.0.1:8100/docs")
    uvicorn.run(app, host="127.0.0.1", port=8100, log_level="info")
```

Guarda con `Ctrl+S`.

> 🔒 **Nota de seguridad (importante):** la API recibe una ruta del cliente. Sin la función `_validar_ruta`, cualquiera podría pedir `C:\Windows\System32\...` o `..\..\.env`. Por eso restringimos la lectura a la carpeta `docs\`. Nunca expongas un endpoint que abra rutas arbitrarias del servidor.

### 6.2 Levantar la API

⚠️ **Necesitas DOS terminales**: una para la API (queda ocupada) y otra para probar.

En la terminal actual:

```powershell
python src\api.py
```

✅ **Vas bien si ves:**
```
Carpeta de documentos permitida: D:\taller-agente\docs
API en http://127.0.0.1:8100  |  Documentación: http://127.0.0.1:8100/docs
INFO:     Started server process [12345]
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8100 (Press CTRL+C to quit)
```

**Deja esa terminal corriendo.** Abre una **segunda terminal** en VS Code con el botón `+` del panel de terminales (o `` Ctrl+Shift+Ñ ``), y actívale el venv:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 6.3 Prueba rápida desde la terminal

⚠️ **Recuerda la regla del proxy:** en esta red, `Invoke-RestMethod` sin `-NoProxy` devuelve **403** aunque la URL sea `127.0.0.1`. Usa `curl.exe --noproxy "*"`.

```powershell
curl.exe --noproxy "*" http://127.0.0.1:8100/api/health
```

✅ **Vas bien si ves:**
```json
{"estado":"ok","agente":"ResumidorPM99","modelo":"gpt-5.4-mini","carpeta_documentos":"D:\\taller-agente\\docs"}
```

```powershell
curl.exe --noproxy "*" http://127.0.0.1:8100/api/documentos
```

✅ Debe listar tu `.docx`. **Copia el nombre exacto**, lo necesitas en Postman.

❌ **Si el `health` no responde:** revisa que la primera terminal siga mostrando `Uvicorn running`.
❌ **Si da `403 Forbidden`:** olvidaste `--noproxy "*"`.

### 6.4 Probar desde Postman

#### Opción A — Importar la colección (rápido)

1. Crea el archivo `postman\Taller-Agente-PM99.postman_collection.json` en VS Code y pega:

```json
{
  "info": {
    "name": "Taller - Agente Resumidor PM99",
    "description": "Colección para probar la API del agente resumidor de documentos PM99.",
    "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
  },
  "variable": [
    { "key": "baseUrl", "value": "http://127.0.0.1:8100" },
    { "key": "rutaDocumento", "value": "D:/taller-agente/docs/PM99 - Flexibilización Políticas de Libranza.docx" }
  ],
  "item": [
    {
      "name": "1. Health",
      "request": {
        "method": "GET",
        "header": [],
        "url": { "raw": "{{baseUrl}}/api/health", "host": ["{{baseUrl}}"], "path": ["api", "health"] }
      }
    },
    {
      "name": "2. Listar documentos",
      "request": {
        "method": "GET",
        "header": [],
        "url": { "raw": "{{baseUrl}}/api/documentos", "host": ["{{baseUrl}}"], "path": ["api", "documentos"] }
      }
    },
    {
      "name": "3. Resumir documento PM99",
      "request": {
        "method": "POST",
        "header": [{ "key": "Content-Type", "value": "application/json" }],
        "body": {
          "mode": "raw",
          "raw": "{\n  \"ruta\": \"{{rutaDocumento}}\"\n}",
          "options": { "raw": { "language": "json" } }
        },
        "url": { "raw": "{{baseUrl}}/api/resumir", "host": ["{{baseUrl}}"], "path": ["api", "resumir"] }
      }
    }
  ]
}
```

2. Abre **Postman** → botón **`Import`** (arriba a la izquierda) → pestaña **`File`** → selecciona `D:\taller-agente\postman\Taller-Agente-PM99.postman_collection.json` → **`Import`**.
3. En el panel izquierdo verás la colección **"Taller - Agente Resumidor PM99"** con 3 requests.
4. Clic en la colección → pestaña **`Variables`** → ajusta `rutaDocumento` con el **nombre exacto** de tu archivo (el que te devolvió `/api/documentos`) → **`Save`** (`Ctrl+S`).

#### Opción B — Crear el request a mano

1. Postman → **`New`** → **`HTTP`**.
2. Cambia el método de `GET` a **`POST`**.
3. En la URL escribe: `http://127.0.0.1:8100/api/resumir`
4. Pestaña **`Body`** → selecciona **`raw`** → en el desplegable de la derecha elige **`JSON`**.
5. Pega este cuerpo (**ajusta el nombre del archivo al tuyo**):

```json
{
  "ruta": "D:/taller-agente/docs/PM99 - Flexibilización Políticas de Libranza.docx"
}
```

> 💡 Usa **barras normales `/`**. Si prefieres barras invertidas, debes escaparlas: `D:\\taller-agente\\docs\\...`

6. Clic en **`Send`**.

### 6.5 Resultado esperado en Postman

> ⏱️ El request tarda **60–120 segundos**. Si Postman corta antes, ve a `Settings` → `General` → **`Request timeout in ms`** → ponlo en `300000`.

✅ **Vas bien si en la parte inferior ves `Status: 200 OK`** y un cuerpo así:

```json
{
  "archivo": "PM99 - Flexibilización Políticas de Libranza.docx",
  "modelo": "gpt-5.4-mini",
  "ms": 78412,
  "resumen_markdown": "# Resumen ejecutivo — PM99 Flexibilización Políticas de Libranza\n\n## 1. Identificación\n| Campo | Valor |\n|---|---|\n| Documento | ... |\n\n## 2. Necesidad de negocio\nEl banco define la apertura de condiciones en plazo y comportamiento de pago para clientes del portafolio de libranza...\n"
}
```

> 💡 Para leer el Markdown cómodo: en el panel de respuesta de Postman haz clic en el valor de `resumen_markdown` y usa la vista **`Raw`**, o copia el texto a un archivo `.md` en VS Code.

### 6.6 Prueba de errores (valida tus validaciones)

En Postman, cambia el body a una ruta prohibida y envía:

```json
{ "ruta": "C:/Windows/win.ini" }
```

✅ **Vas bien si responde `400 Bad Request`** con el mensaje `La ruta debe estar dentro de la carpeta permitida: ...`.

Ahora prueba un archivo inexistente:

```json
{ "ruta": "D:/taller-agente/docs/no-existe.docx" }
```

✅ **Debe responder `404 Not Found`.**

### 6.7 Bonus gratis: documentación interactiva

Abre en el navegador: **http://127.0.0.1:8100/docs**

FastAPI generó automáticamente una interfaz Swagger donde puedes probar los endpoints sin Postman. Haz clic en `POST /api/resumir` → `Try it out` → pega el JSON → `Execute`.

### 6.8 Solución de problemas del paso 6

| Error | Causa | Solución |
|---|---|---|
| `Error: connect ECONNREFUSED 127.0.0.1:8100` en Postman | La API no está corriendo | Vuelve a la primera terminal y ejecuta `python src\api.py` |
| `403 Forbidden` con un HTML del proxy | Postman está usando el proxy | `Settings` → `Proxy` → Proxy Bypass: `localhost,127.0.0.1` |
| `[Errno 10048] address already in use` | El puerto 8100 está ocupado | Cambia a `8101` en `api.py` y en Postman, o cierra el proceso anterior con `Ctrl+C` |
| `422 Unprocessable Entity` | El JSON del body está mal | Revisa que el campo se llame `ruta` y que el Body sea `raw` + `JSON` |
| El request se corta a los 30 s | Timeout de Postman | `Settings` → `General` → `Request timeout in ms` = `300000` |

---

## Paso 7 — *(Opcional)* DevUI: probar el agente visualmente (4 min)

> ⏭️ **Solo si sobra tiempo.** Todo lo obligatorio ya quedó cubierto en los pasos 1 a 6.

MAF trae una interfaz web de desarrollo para conversar con el agente y **ver qué tools invoca en cada turno**.

Crea **`src\devui.py`**:

```python
"""DevUI de MAF: interfaz web para probar el agente. http://127.0.0.1:8080"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent_framework_devui import serve  # noqa: E402
from agente import crear_agente  # noqa: E402

resumidor = crear_agente()

if __name__ == "__main__":
    print("DevUI en http://127.0.0.1:8080")
    serve(
        entities=[resumidor],
        host="127.0.0.1",
        port=8080,
        auto_open=False,
        ui_enabled=True,
        auth_enabled=False,
    )
```

Detén la API con `Ctrl+C` (o usa una tercera terminal) y ejecuta:

```powershell
python src\devui.py
```

Abre **http://127.0.0.1:8080** en el navegador, selecciona el agente `ResumidorPM99` y escribe:

```
Resume el documento PM99 que está en D:/taller-agente/docs/PM99 - Flexibilización Políticas de Libranza.docx
```

✅ En el panel de la conversación verás la llamada a `leer_documento_word`, sus parámetros y el resultado antes de la respuesta final.

---

## Cierre — qué construiste

En 70 minutos armaste un agente de IA completo y productivo:

| Concepto | Archivo | Para qué sirve |
|---|---|---|
| **Tool** (*function calling*) | `src\tools_word.py` | Le da al modelo la capacidad de leer archivos `.docx` |
| **Skill** (conocimiento) | `skills\resumen-pm99\SKILL.md` | Define el dominio PM99 y el formato exacto de salida |
| **Agente declarativo** | `agents\resumidor.agent.yaml` | Comportamiento configurable sin tocar Python |
| **Cargador** | `src\agente.py` | Ensambla YAML + skill + tools en un `GitHubCopilotAgent` |
| **CLI** | `src\cli.py` | Ejecución por consola y automatizable en procesos batch |
| **API REST** | `src\api.py` | Integración con cualquier sistema del banco |
| **Colección** | `postman\*.json` | Pruebas reproducibles del contrato de la API |

### Ideas para seguir practicando

1. Agrega una tool `guardar_markdown(contenido, ruta)` para que el propio agente escriba el archivo.
2. Crea un segundo agente `ValidadorPM99` que revise si al documento le faltan secciones obligatorias.
3. Cambia el `SKILL.md` para producir historias de usuario en lugar de un resumen, y observa cómo cambia la salida **sin tocar una línea de Python**.
4. Añade streaming a la API con `run_stream` para ver el resumen aparecer palabra por palabra.
5. Orquesta varios agentes con los *workflows* de MAF (secuencial, concurrente, handoff).

---

## Anexo A — Generar un PM99 de ejemplo (si no tienes el `.docx`)

Crea el archivo `crear_pm99_ejemplo.py` en `D:\taller-agente` y pega:

```python
"""Genera un documento PM99 de ejemplo para el taller."""
from pathlib import Path
from docx import Document

DESTINO = Path(__file__).resolve().parent / "docs" / "PM99 - Ejemplo Taller.docx"
DESTINO.parent.mkdir(parents=True, exist_ok=True)

doc = Document()
doc.add_heading("PM99 - Flexibilización Políticas de Libranza", level=0)

doc.add_heading("Control de cambios", level=1)
t = doc.add_table(rows=2, cols=4)
t.style = "Table Grid"
for i, v in enumerate(["Versión", "Fecha", "Descripción de la necesidad", "Autor"]):
    t.rows[0].cells[i].text = v
for i, v in enumerate(["1.0", "2026/07/01", "Primera versión", "Área de Riesgo"]):
    t.rows[1].cells[i].text = v

doc.add_heading("Proyecto", level=1)
t2 = doc.add_table(rows=4, cols=2)
t2.style = "Table Grid"
datos = [
    ("Vicepresidencia", "Vicepresidencia de Riesgo"),
    ("Área solicitante", "Gerencia de Políticas y Aseguramiento"),
    ("Gerente de proyecto (Líder de negocio)", "Giovanny Bautista"),
    ("Líder Técnico", "Gian Carlo Chamucero"),
]
for fila, (k, v) in zip(t2.rows, datos):
    fila.cells[0].text, fila.cells[1].text = k, v

doc.add_heading("Resumen ejecutivo del proyecto", level=1)
doc.add_paragraph(
    "El banco define la apertura de condiciones en plazo y comportamiento de pago para "
    "clientes del portafolio de libranza, bajo un modelo de riesgo-rentabilidad, incluyendo "
    "un fondo de garantías parametrizable para mitigar la pérdida esperada de un segmento "
    "de clientes hoy no atendidos. Aplica al segmento oficial, activos y pensionados."
)

doc.add_heading("Objetivos del proyecto", level=1)
for o in [
    "Atender un 10% adicional de colocación en libranza mitigando el riesgo con un fondo de garantías.",
    "Implementar la inclusión del fondo de forma paramétrica en todo el flujo de solicitud y obligación.",
]:
    doc.add_paragraph(o, style="List Bullet")

doc.add_heading("Alcance del proyecto", level=1)
for a in [
    "Parametrización y administración de fondos de garantías para el portafolio de Libranza.",
    "Aplica a Libre inversión, recogesaldo, compra de cartera, preaprobados y preofertados.",
    "Aplicativos impactados: SB12, Starforce, STAR4U, Bank Master, SAG, SAP, Adminfo, Simulador.",
    "Integración con el Fondo Nacional de Garantías para creación y reclamación de la garantía.",
    "No incluye otros portafolios ni perfiles no autorizados.",
]:
    doc.add_paragraph(a, style="List Bullet")

doc.add_heading("Supuestos", level=1)
doc.add_paragraph(
    "La definición de los grupos de convenios y perfiles viables es la condición principal "
    "de la implementación; los convenios deben poder cambiarse según la necesidad."
)

doc.add_heading("Restricciones", level=1)
doc.add_paragraph(
    "La administración del fondo debe asegurar la transmisión de la información, los recursos y su control."
)

doc.add_heading("Mapa de procesos", level=1)
doc.add_heading("Gestión Integral de Oferta - Etapa Oferta Informada", level=2)
doc.add_paragraph(
    "Se requiere calcular la oferta según Plazo y Perfil, permitiendo escoger crédito con "
    "Fondo de Garantía o sin él. Los convenios se agrupan en 6 grupos; los porcentajes se "
    "parametrizan por perfil (AAA, AA, A, BAA, BBB) y por rangos de plazo: hasta 60 meses, "
    "61-72, 73-84, 85-96, 97-108, 109-120 y así hasta 180 meses."
)
doc.add_heading("Etapa Radica Solicitud", level=2)
doc.add_paragraph(
    "Si la solicitud fue aceptada con fondo, se habilita la sección 'Firma de Fondo' para "
    "firma física, digital u OTC, y se integra con el fondo de garantías para generar la "
    "garantía en estado pendiente de desembolso."
)

doc.save(str(DESTINO))
print(f"Documento creado: {DESTINO}")
```

Ejecútalo:

```powershell
python crear_pm99_ejemplo.py
Get-ChildItem .\docs\*.docx | Select-Object Name
```

✅ Debe aparecer `PM99 - Ejemplo Taller.docx` en `docs\`.

---

## Anexo B — Hoja de comandos rápida

```powershell
# Ubicarse y activar el entorno
Set-Location D:\taller-agente
.\.venv\Scripts\Activate.ps1

# Diagnóstico del agente (sin llamar al modelo)
python src\agente.py

# Ejecutar por CLI
$doc = (Get-ChildItem .\docs\*.docx | Select-Object -First 1).FullName
python src\cli.py "$doc"
python src\cli.py "$doc" --salida salida\resumen.md

# Levantar la API
python src\api.py

# Probar la API (en OTRA terminal, siempre con --noproxy)
curl.exe --noproxy "*" http://127.0.0.1:8100/api/health
curl.exe --noproxy "*" http://127.0.0.1:8100/api/documentos

# DevUI (opcional)
python src\devui.py

# Ver modelos disponibles de Copilot
copilot          # y dentro:  /model     /user     /exit
```
