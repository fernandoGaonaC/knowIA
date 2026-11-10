# 01 — Prerrequisitos y configuración del ambiente

> **Taller:** Construye tu primer agente de IA con Microsoft Agent Framework
> **Este documento se completa ANTES de la sesión.** No lo dejes para el día del taller.
> La sesión práctica dura **1 hora y 10 minutos** y arranca asumiendo que todo lo de aquí ya funciona.

---

## 0. ¿Qué vas a construir? (contexto)

En la sesión construirás un **agente de IA en Python** que:

1. Recibe la ruta de un documento de especificaciones **PM99 en Word (`.docx`)**.
2. Lo lee con una **skill** propia (una *tool* + una guía de conocimiento).
3. Devuelve un **resumen ejecutivo en Markdown**.

Y lo podrás ejecutar de dos formas: **por línea de comandos (CLI)** y **como API REST** consumible desde **Postman**.

Stack:

| Pieza | Tecnología |
|---|---|
| Lenguaje | Python 3.12 |
| Framework de agentes | Microsoft Agent Framework (MAF) |
| Proveedor de LLM | Modelos de GitHub Copilot (vía `agent-framework-github-copilot`) |
| Lectura de Word | `python-docx` |
| API | FastAPI + Uvicorn |
| Cliente de pruebas | Postman |

---

## 1. Tabla resumen del software requerido

Instala **en este orden**. Todos los instaladores indicados funcionan **sin permisos de administrador** (instalación a nivel de usuario).

| # | Software | Versión mínima | URL oficial de descarga | Requiere admin |
|---|---|---|---|---|
| 1 | **Python** | 3.11 (recomendado **3.12.x**) | https://www.python.org/downloads/windows/ | No (marcar "solo para mí") |
| 2 | **Node.js** | 20 LTS (recomendado **22 LTS**) | https://nodejs.org/en/download | No (usar ZIP portable) |
| 3 | **Visual Studio Code** | 1.90+ | https://code.visualstudio.com/download → **User Installer x64** | No |
| 4 | **Extensión Python** para VS Code | última | Desde el Marketplace dentro de VS Code (`ms-python.python`) | No |
| 5 | **GitHub Copilot CLI** | última | `npm install -g @github/copilot` | No |
| 6 | **Postman** | 11+ | https://www.postman.com/downloads/ → **Windows 64-bit** | No |
| 7 | **Git** *(opcional)* | 2.40+ | https://git-scm.com/download/win → *Portable / "Standalone – 64-bit"* | No (portable) |

**Requisito de cuenta:** licencia activa de **GitHub Copilot** (Individual, Business o Enterprise) asociada a tu cuenta de GitHub. Sin esto el agente **no puede llamar al modelo**. Verifica en https://github.com/settings/copilot que dice *"Copilot is active"*.

> 📦 **¿Y el Microsoft Agent Framework?** No se instala como programa: es una librería de Python. Se instala con `pip` en el **paso 8** de este documento, junto con el resto de dependencias del proyecto.

---

## 2. Configuración del proxy corporativo (hazlo PRIMERO)

En la red del banco todo el tráfico saliente pasa por un proxy. Si no lo configuras, `pip` y `npm` fallarán con `ConnectionError`, `ReadTimeoutError` o `ECONNRESET`.

> **Proxy:** `http://10.1.6.3:80` (sin autenticación).
> Si tu área de infraestructura te dio otra dirección, reemplázala en todos los comandos de abajo.

### 2.1 Abrir PowerShell

Presiona `Win`, escribe `PowerShell`, abre **Windows PowerShell** (NO como administrador).

### 2.2 Variables de entorno de usuario (persistentes)

Copia y pega **todo el bloque** de una sola vez:

```powershell
[Environment]::SetEnvironmentVariable("HTTP_PROXY",  "http://10.1.6.3:80", "User")
[Environment]::SetEnvironmentVariable("HTTPS_PROXY", "http://10.1.6.3:80", "User")
[Environment]::SetEnvironmentVariable("NO_PROXY",    "localhost,127.0.0.1,.local,.corp", "User")

# Aplicarlas también a la terminal actual
$env:HTTP_PROXY  = "http://10.1.6.3:80"
$env:HTTPS_PROXY = "http://10.1.6.3:80"
$env:NO_PROXY    = "localhost,127.0.0.1,.local,.corp"

Write-Host "Proxy configurado." -ForegroundColor Green
```

> ⚠️ Las variables `"User"` **solo aplican a terminales nuevas**. Por eso también las seteamos en la sesión actual.

### 2.3 Regla crítica: NO usar proxy para `localhost`

El día del taller levantarás una API en `http://127.0.0.1:8100`. En este entorno:

- **`Invoke-RestMethod` / `Invoke-WebRequest` NO respetan `NO_PROXY`.** Si los usas sin `-NoProxy`, el proxy devuelve **403** aunque la URL sea `127.0.0.1`.
- Usa siempre una de estas dos formas:

```powershell
curl.exe --noproxy "*" http://127.0.0.1:8100/api/health
# o
Invoke-RestMethod -NoProxy http://127.0.0.1:8100/api/health
```

- En **Postman**: `Settings` → `Proxy` → activa **"Add a custom proxy configuration"** y en el campo **"Proxy Bypass"** escribe `localhost,127.0.0.1`. También desactiva `Settings` → `General` → **SSL certificate verification**.

---

## 3. Instalar Python 3.12

### 3.1 Descargar

1. Abre https://www.python.org/downloads/windows/
2. En **"Stable Releases"**, busca **Python 3.12.x** (la más reciente 3.12).
3. Descarga **"Windows installer (64-bit)"** → archivo `python-3.12.x-amd64.exe`.

### 3.2 Instalar

1. Ejecuta el `.exe` descargado.
2. En la primera pantalla **marca la casilla ✅ `Add python.exe to PATH`** (abajo del todo). Es el error más común olvidarla.
3. **NO marques** "Install for all users" (eso pediría admin).
4. Clic en **`Install Now`**.
5. Al terminar, si aparece el botón **`Disable path length limit`**, haz clic en él.
6. Cierra el instalador.

### 3.3 Verificar

**Cierra PowerShell y abre una terminal NUEVA** (para que tome el PATH). Ejecuta:

```powershell
python --version
pip --version
```

✅ **Vas bien si ves algo como:**
```
Python 3.12.7
pip 24.2 from C:\Users\<tu-usuario>\AppData\Local\Programs\Python\Python312\Lib\site-packages\pip (python 3.12)
```

❌ **Si ves `Python no se encontró` o se abre la Microsoft Store:**
Windows tiene un alias falso de Python. Desactívalo:
`Configuración` → `Aplicaciones` → `Configuración avanzada de la aplicación` → `Alias de ejecución de aplicaciones` → **apaga** `python.exe` y `python3.exe`. Luego cierra y abre PowerShell otra vez.

❌ **Si dice `python no se reconoce como un comando`:** no marcaste "Add python.exe to PATH". Vuelve a ejecutar el instalador → `Modify` → `Next` → marca `Add Python to environment variables` → `Install`.

### 3.4 Configurar el proxy en pip

```powershell
pip config set global.proxy http://10.1.6.3:80
pip config set global.trusted-host "pypi.org files.pythonhosted.org pypi.python.org"
pip config list
```

✅ **Vas bien si ves:**
```
global.proxy='http://10.1.6.3:80'
global.trusted-host='pypi.org files.pythonhosted.org pypi.python.org'
```

Prueba real de conectividad:

```powershell
pip download --no-deps --dest $env:TEMP\piptest requests
```

✅ Debe terminar con `Saved C:\Users\...\Temp\piptest\requests-...whl`.
❌ Si falla con timeout, revisa la dirección del proxy con tu área de infraestructura.

---

## 4. Instalar Node.js 22 LTS (sin admin)

Node.js es necesario porque el proveedor de LLM usa el **GitHub Copilot CLI**, que se distribuye por `npm`.

### 4.1 Opción A — Instalador MSI (si tu equipo lo permite)

1. Abre https://nodejs.org/en/download
2. Selecciona: **Windows**, **x64**, **npm**, versión **LTS**.
3. Descarga el `.msi` y ejecútalo. Acepta todo con `Next` → `Install`.

### 4.2 Opción B — ZIP portable (100% sin admin, recomendado si el MSI te pide credenciales)

```powershell
# 1) Crear carpeta destino
New-Item -ItemType Directory -Force -Path "$env:LOCALAPPDATA\nodejs" | Out-Null

# 2) Descargar el ZIP LTS (ajusta el número de versión al LTS vigente en nodejs.org)
$ver = "v22.14.0"
$url = "https://nodejs.org/dist/$ver/node-$ver-win-x64.zip"
Invoke-WebRequest -Uri $url -OutFile "$env:TEMP\node.zip"

# 3) Descomprimir
Expand-Archive -Path "$env:TEMP\node.zip" -DestinationPath "$env:LOCALAPPDATA\nodejs" -Force

# 4) Agregar al PATH del usuario
$nodeDir = "$env:LOCALAPPDATA\nodejs\node-$ver-win-x64"
$actual  = [Environment]::GetEnvironmentVariable("Path", "User")
[Environment]::SetEnvironmentVariable("Path", "$actual;$nodeDir", "User")
$env:Path = "$env:Path;$nodeDir"

Write-Host "Node instalado en $nodeDir" -ForegroundColor Green
```

### 4.3 Verificar

Abre una **terminal nueva**:

```powershell
node --version
npm --version
```

✅ **Vas bien si ves:** `v22.14.0` y `10.9.2` (o similares, Node ≥ 20).

### 4.4 Configurar el proxy en npm

```powershell
npm config set proxy http://10.1.6.3:80
npm config set https-proxy http://10.1.6.3:80
npm config set strict-ssl false
npm config set fetch-timeout 300000
npm config set fetch-retries 5
npm config list
```

---

## 5. Vincular tu cuenta de GitHub Copilot (el proveedor del modelo)

### 5.0 Cómo se conecta tu agente con el modelo (léelo, es importante)

Este taller **no usa API keys ni endpoints de Azure OpenAI**. El modelo se consume con **tu propia licencia de GitHub Copilot**, a través de esta cadena:

```
  Tu código Python
        │
        ▼
  GitHubCopilotAgent            ← clase del paquete `agent-framework-github-copilot`
        │  (lanza el CLI como subproceso y habla por JSON-RPC)
        ▼
  CLI `copilot`  (@github/copilot)
        │  usa el token OAuth que quedó guardado al hacer /login
        ▼
  Tu cuenta de GitHub + licencia de Copilot
        │
        ▼
  Modelo (gpt-5.4-mini, gpt-4.1, claude-sonnet-4.5, …)
```

Consecuencias prácticas:

- **La vinculación se hace UNA vez por máquina**, con `copilot` → `/login`. Queda guardada en tu perfil de Windows (`%LOCALAPPDATA%\github-copilot`), no en el proyecto.
- **En el `.env` del proyecto NO va ningún secreto**, solo el *nombre* del modelo. Nunca subas tokens al repositorio.
- Cada participante usa **su propia licencia y su propia cuota**. El consumo se factura a su asignación de Copilot.
- Si `copilot -p "..."` funciona en tu terminal, tu agente en Python también funcionará: usan exactamente la misma sesión.

### 5.1 Instalar el CLI

```powershell
npm install -g @github/copilot
```

> ⏱️ Por el proxy puede tardar **3–5 minutos**. Si falla con `ECONNRESET`, **reintenta el mismo comando** una o dos veces; suele funcionar al segundo intento.

### 5.2 Verificar la instalación

```powershell
copilot --version
```

✅ **Vas bien si ves** un número de versión (ej. `0.0.35`).

❌ **Si dice `copilot no se reconoce`:** la carpeta global de npm no está en el PATH. Ejecútalo así:

```powershell
npm config get prefix          # normalmente C:\Users\<tu-usuario>\AppData\Roaming\npm
$npmPrefix = npm config get prefix
$actual = [Environment]::GetEnvironmentVariable("Path", "User")
[Environment]::SetEnvironmentVariable("Path", "$actual;$npmPrefix", "User")
$env:Path = "$env:Path;$npmPrefix"
```
Cierra y abre la terminal, y vuelve a probar `copilot --version`.

### 5.3 Autenticar con tu cuenta de GitHub

```powershell
copilot
```

Se abre la sesión interactiva del CLI. Dentro de ella escribe:

```
/login
```

1. Te mostrará un **código de 8 caracteres** (ej. `A1B2-C3D4`) y una URL (`https://github.com/login/device`).
2. Copia el código.
3. Abre esa URL en el navegador, inicia sesión con tu cuenta corporativa de GitHub y pega el código.
4. Autoriza la aplicación.
5. Vuelve a la terminal: debe decir que la sesión quedó iniciada.

Verifica el estado y sal:

```
/user
/exit
```

✅ **Vas bien si `/user` muestra tu usuario de GitHub y que Copilot está activo.**

❌ **Si dice que no tienes acceso a Copilot:** tu cuenta no tiene la licencia asignada. Escribe a tu administrador de GitHub Enterprise **antes del taller**.

### 5.4 Elegir y anotar tu modelo

Los modelos disponibles dependen de lo que tu organización habilitó. Averigua los tuyos:

```powershell
copilot
```

Dentro de la sesión escribe:

```
/model
```

Aparece la lista de modelos habilitados para **tu** cuenta. **Anota el nombre exacto de uno** (por ejemplo `gpt-5.4-mini`, `gpt-4.1` o `claude-sonnet-4.5`); lo vas a escribir en el archivo `.env` en el punto 8.7.

Sal con:

```
/exit
```

> 📌 **Este es el único punto donde "eliges" el modelo.** El nombre que anotes es el que enlaza tu código Python con el modelo que tu licencia tiene permitido usar. Si escribes un nombre que no está en esa lista, el agente fallará con `model not found`.

### 5.5 Prueba de la vinculación (auth + modelo)

```powershell
copilot -p "Responde solo con la palabra OK"
```

✅ **Vas bien si la respuesta contiene `OK`.** Esto confirma en una sola línea: red + proxy + autenticación + licencia + modelo funcionando.

❌ **Si sale `Authentication failed` o `Failed to fetch OAuth user login: fetch failed`:**
1. Verifica que las variables de proxy estén en **esta** terminal: `echo $env:HTTPS_PROXY` (debe mostrar `http://10.1.6.3:80`). Si sale vacío, repite el punto 2.2 y abre una terminal nueva.
2. Si el proxy está bien, la sesión expiró: `copilot` → `/login` otra vez.

### 5.6 ¿Dónde queda guardada la sesión?

- En tu perfil de usuario de Windows: `%LOCALAPPDATA%\github-copilot`.
- **Es por máquina y por usuario.** Si cambias de equipo, repite el `/login`.
- Si el token expira (típicamente tras varios días sin uso), simplemente vuelve a ejecutar `copilot` → `/login`.
- Para cerrar sesión: `copilot` → `/logout`.

> 🔒 **Nunca** copies el contenido de esa carpeta, ni la pegues en el proyecto, ni la compartas: contiene tu token de acceso personal a GitHub.

---

## 6. Instalar Visual Studio Code

### 6.1 Descargar e instalar

1. Abre https://code.visualstudio.com/download
2. En **Windows**, haz clic en la flecha del botón azul y elige **"User Installer" → "x64"**
   *(el "User Installer" no requiere administrador; el "System Installer" sí).*
3. Ejecuta el `.exe`, acepta el acuerdo, `Next` en todo.
4. En la pantalla de "Tareas adicionales", **marca**:
   - ✅ `Agregar la acción "Abrir con Code" al menú contextual de archivo`
   - ✅ `Agregar la acción "Abrir con Code" al menú contextual de directorio`
   - ✅ `Agregar a PATH`
5. `Install` → `Finish`.

### 6.2 Verificar

```powershell
code --version
```

✅ **Vas bien si ves** tres líneas (versión, commit, arquitectura).

### 6.3 Instalar la extensión de Python

```powershell
code --install-extension ms-python.python
```

✅ **Vas bien si termina con** `Extension 'ms-python.python' was successfully installed.`

*(Alternativa manual: abre VS Code → icono de extensiones en la barra izquierda o `Ctrl+Shift+X` → busca `Python` de Microsoft → `Install`.)*

---

## 7. Instalar Postman

1. Abre https://www.postman.com/downloads/
2. Descarga **Windows 64-bit** (se instala en tu perfil de usuario, sin admin).
3. Ejecuta el instalador. Al abrir Postman puedes usar **"Continue without an account"** — no necesitas cuenta para el taller.
4. **Configura el bypass del proxy** (crítico, ver punto 2.3):
   - Engranaje ⚙️ arriba a la derecha → `Settings`
   - Pestaña `Proxy` → activa **"Add a custom proxy configuration"** → en **"Proxy Bypass"** escribe: `localhost,127.0.0.1`
   - Pestaña `General` → desactiva **"SSL certificate verification"**

✅ **Vas bien si** Postman abre y muestra la pantalla de workspaces.

---

## 8. Crear el proyecto del taller y validar TODO junto ("Hola Mundo")

Este es el paso más importante: comprueba de punta a punta que Python, las librerías, el proxy y el modelo de Copilot funcionan **juntos**.
Además deja la carpeta lista para el día del taller, lo que nos ahorra ~10 minutos de sesión.

### 8.1 Crear la carpeta del proyecto

Abre PowerShell y ejecuta:

```powershell
New-Item -ItemType Directory -Force -Path "D:\taller-agente" | Out-Null
Set-Location "D:\taller-agente"
Get-Location
```

✅ **Vas bien si la terminal muestra** `D:\taller-agente`.

> Si tu equipo **no tiene disco `D:`**, usa `C:\taller-agente` y reemplaza `D:` por `C:` en todos los comandos de aquí y del documento 02.

### 8.2 Abrir la carpeta en VS Code

```powershell
code .
```

Se abre VS Code con la carpeta `TALLER-AGENTE` en el explorador de la izquierda. Si aparece un aviso de "¿Confías en los autores?", elige **"Sí, confío en los autores"**.

**A partir de aquí trabaja en la terminal integrada de VS Code:**
Menú `Terminal` → `Nueva terminal` (o `` Ctrl+Ñ ``). Se abrirá abajo, ya posicionada en `D:\taller-agente`.

### 8.3 Crear el entorno virtual

```powershell
python -m venv .venv
```

Actívalo:

```powershell
.\.venv\Scripts\Activate.ps1
```

✅ **Vas bien si el prompt de la terminal ahora empieza con** `(.venv)`:
```
(.venv) PS D:\taller-agente>
```

❌ **Si sale `No se puede cargar el archivo ... Activate.ps1 ... está deshabilitada la ejecución de scripts`:**

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```
Responde `S` (Sí) y vuelve a ejecutar `.\.venv\Scripts\Activate.ps1`.

### 8.4 Crear `requirements.txt` (aquí se declara el **Microsoft Agent Framework**)

En VS Code: menú `Archivo` → `Nuevo archivo de texto` → `Ctrl+S` → guárdalo en `D:\taller-agente` con el nombre **`requirements.txt`**.

Pega este contenido exacto:

```text
# Taller — Agente resumidor de documentos PM99

# Microsoft Agent Framework + proveedor GitHub Copilot
agent-framework==1.11.0
agent-framework-github-copilot
agent-framework-devui

# Lectura de documentos Word
python-docx>=1.1.2

# Configuración
python-dotenv>=1.0
pyyaml>=6.0

# API REST
fastapi>=0.115.0
uvicorn[standard]>=0.30.0
pydantic>=2.0
```

Guarda con `Ctrl+S`.

### 8.5 Instalar las dependencias (incluido el Microsoft Agent Framework)

En la terminal integrada (con `(.venv)` activo):

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> ⏱️ Tarda **3–6 minutos** por el proxy. Es normal ver muchas líneas `Downloading ...`.

**Esto es lo que instala el framework de agentes:**

| Paquete | Qué aporta |
|---|---|
| `agent-framework` | El **Microsoft Agent Framework** (núcleo): agentes, tools, workflows, telemetría |
| `agent-framework-github-copilot` | El **proveedor de LLM**: la clase `GitHubCopilotAgent` que habla con el CLI de Copilot |
| `agent-framework-devui` | La interfaz web de desarrollo (paso opcional del taller) |

✅ **Vas bien si termina con** `Successfully installed agent-framework-1.11.0 ... agent-framework-github-copilot-... ... python-docx-1.x.x ... fastapi-0.1xx.x ...`

❌ **Si falla con `ReadTimeoutError` o `ProxyError`:** revisa el punto 3.4 y reinténtalo. Puedes ampliar el timeout:
```powershell
pip install -r requirements.txt --timeout 120 --retries 10
```

### 8.6 Verificar que el Microsoft Agent Framework quedó instalado

```powershell
python -c "import agent_framework, agent_framework_github_copilot, docx, fastapi, yaml; print('LIBRERIAS OK')"
```

✅ **Vas bien si imprime:** `LIBRERIAS OK`

Para ver las versiones exactas instaladas:

```powershell
pip show agent-framework agent-framework-github-copilot | Select-String "Name|Version"
```

✅ Debe listar `agent-framework 1.11.0` y `agent-framework-github-copilot` con su versión.

### 8.7 Crear el archivo `.env` con **tu** modelo

Crea un archivo llamado **`.env`** (con el punto al inicio) en `D:\taller-agente` y escribe el modelo que **anotaste en el punto 5.4**:

```text
GITHUB_COPILOT_MODEL=gpt-5.4-mini
```

> 🔗 **Esta línea es la que une tu código con tu licencia de Copilot.** No lleva token ni contraseña: la identidad ya quedó resuelta con el `/login` del punto 5.3. Aquí solo dices *qué modelo* quieres usar.
>
> Si el nombre no coincide con uno de los que te mostró `/model`, obtendrás el error `model not found`. Alternativas frecuentes: `gpt-4.1`, `claude-sonnet-4.5`.

### 8.8 El "Hola Mundo" del agente (prueba definitiva de la vinculación)

Este script es la prueba de que **el Microsoft Agent Framework está instalado Y vinculado a tu cuenta de Copilot**: crea un agente real y le pide una respuesta al modelo.

Crea un archivo llamado **`hola_mundo.py`** en `D:\taller-agente` y pega:

```python
"""Verificación de ambiente: crea un agente mínimo y le pide una respuesta."""
import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from agent_framework_github_copilot import GitHubCopilotAgent

load_dotenv(Path(__file__).resolve().parent / ".env")

MODELO = os.getenv("GITHUB_COPILOT_MODEL", "gpt-5.4-mini")

async def main() -> None:
    print(f"Creando agente con el modelo: {MODELO}")
    async with GitHubCopilotAgent(
        name="AgenteVerificacion",
        instructions="Eres un asistente de verificación. Responde en español, en una sola frase corta.",
        default_options={"model": MODELO, "timeout": 120},
    ) as agente:
        respuesta = await agente.run(
            "Di exactamente: 'Ambiente listo para el taller de agentes.'"
        )
        print("\n--- RESPUESTA DEL MODELO ---")
        print(respuesta)
        print("---------------------------\n")
        print("AMBIENTE OK")

if __name__ == "__main__":
    asyncio.run(main())
```

Ejecútalo:

```powershell
python hola_mundo.py
```

✅ **Vas bien si ves algo como:**
```
Creando agente con el modelo: gpt-5.4-mini

--- RESPUESTA DEL MODELO ---
Ambiente listo para el taller de agentes.
---------------------------

AMBIENTE OK
```

**🎉 Si llegaste aquí, tu ambiente está 100% listo.**

#### Solución de errores comunes en este paso

| Error que ves | Causa | Qué hacer |
|---|---|---|
| `ModuleNotFoundError: No module named 'agent_framework_github_copilot'` | El venv no está activo o falló la instalación | Ejecuta `.\.venv\Scripts\Activate.ps1` y repite `pip install -r requirements.txt` |
| `copilot CLI not found` / `ENOENT copilot` | Falta el CLI o no está en el PATH | Repite el punto 5.1 y 5.2 |
| `Not authenticated` / `401` / `Unauthorized` | No hiciste `/login` o expiró | Ejecuta `copilot`, luego `/login` (punto 5.3) |
| `403 Forbidden` o timeout largo | Proxy mal configurado | Revisa el punto 2.2 y **abre una terminal nueva** |
| `model ... not found` / `invalid model` | El modelo del `.env` no está habilitado | Abre `copilot` → `/model` → usa uno de los listados y actualiza `.env` |
| Se queda "colgado" más de 2 minutos | Proxy lento o primera llamada del CLI | Espera hasta 3 min la primera vez; si sigue, `Ctrl+C` y reintenta |

### 8.9 Copiar el documento PM99 de ejemplo

El instructor te compartirá el archivo **`PM99 - Flexibilización Políticas de Libranza.docx`**.

```powershell
New-Item -ItemType Directory -Force -Path "D:\taller-agente\docs" | Out-Null
```

Copia el `.docx` dentro de `D:\taller-agente\docs\`.

Verifica:

```powershell
Get-ChildItem "D:\taller-agente\docs\*.docx" | Select-Object Name, Length
```

✅ **Vas bien si aparece el archivo listado con un tamaño mayor a 0.**

> ℹ️ Si no alcanzas a recibir el archivo, no te preocupes: el documento **02-taller.md** incluye en el Anexo A un script para generar un PM99 de ejemplo.

---

## 9. Checklist final — marca todo antes de la sesión

Ejecuta este bloque completo en una **terminal nueva** dentro de `D:\taller-agente`; te dice de un solo golpe qué falta:

```powershell
Set-Location "D:\taller-agente"
.\.venv\Scripts\Activate.ps1

Write-Host "`n=== CHECKLIST DE PRERREQUISITOS ===" -ForegroundColor Cyan
python --version
node --version
npm --version
code --version | Select-Object -First 1
copilot --version
Write-Host "--- Microsoft Agent Framework ---"
pip show agent-framework agent-framework-github-copilot | Select-String "^Name:|^Version:"
python -c "import agent_framework, agent_framework_github_copilot, docx, fastapi, yaml; print('librerias: OK')"
Write-Host "--- Vinculacion con GitHub Copilot ---"
if ($env:HTTPS_PROXY) { Write-Host "proxy: $env:HTTPS_PROXY" } else { Write-Host "proxy: NO CONFIGURADO" -ForegroundColor Red }
if (Test-Path "$env:LOCALAPPDATA\github-copilot") { Write-Host "sesion copilot: OK" } else { Write-Host "sesion copilot: FALTA (ejecuta copilot y /login)" -ForegroundColor Red }
copilot -p "Responde solo con la palabra OK"
Write-Host "--- Proyecto ---"
if (Test-Path ".\.env") { Get-Content ".\.env" } else { Write-Host ".env: FALTA" -ForegroundColor Red }
if (Get-ChildItem ".\docs\*.docx" -ErrorAction SilentlyContinue) { Write-Host "documento PM99: OK" } else { Write-Host "documento PM99: FALTA" -ForegroundColor Yellow }
Write-Host "===================================`n" -ForegroundColor Cyan
```

| # | Requisito | Cómo lo compruebas | ✔ |
|---|---|---|---|
| 1 | Proxy configurado (variables de entorno, pip y npm) | `echo $env:HTTPS_PROXY` | ☐ |
| 2 | Python 3.11 o superior | `python --version` | ☐ |
| 3 | Node.js v20 o superior | `node --version` | ☐ |
| 4 | GitHub Copilot CLI instalado | `copilot --version` | ☐ |
| 5 | **Cuenta de Copilot vinculada** | `copilot` → `/user` muestra tu usuario | ☐ |
| 6 | **Modelo identificado y anotado** | `copilot` → `/model` | ☐ |
| 7 | **El modelo responde** | `copilot -p "Responde solo con la palabra OK"` | ☐ |
| 8 | VS Code instalado + extensión Python | `code --version` | ☐ |
| 9 | Postman instalado y con bypass de proxy para `127.0.0.1` | Settings → Proxy | ☐ |
| 10 | Carpeta `D:\taller-agente` con `.venv` activo | el prompt muestra `(.venv)` | ☐ |
| 11 | **Microsoft Agent Framework instalado** | `pip show agent-framework` → `Version: 1.11.0` | ☐ |
| 12 | **Agente + modelo funcionando de punta a punta** | `python hola_mundo.py` → **AMBIENTE OK** | ☐ |
| 13 | `docs\PM99 - ....docx` copiado | `Get-ChildItem .\docs\*.docx` | ☐ |

> ⚠️ Los puntos **5, 6, 7, 11 y 12** son los que garantizan que el framework de agentes está instalado y correctamente vinculado a **tu** licencia de GitHub Copilot. Si el 12 pasa, todo lo demás pasó.

---

## 10. Enlaces de referencia

- Microsoft Agent Framework — https://github.com/microsoft/agent-framework
- Documentación de MAF — https://learn.microsoft.com/agent-framework/
- GitHub Copilot CLI — https://docs.github.com/en/copilot/how-tos/set-up/install-copilot-cli
- python-docx — https://python-docx.readthedocs.io/
- FastAPI — https://fastapi.tiangolo.com/
- Postman — https://learning.postman.com/docs/getting-started/introduction/

---

**¿Algo no funcionó?** Escríbele al instructor **antes** de la sesión con: el comando que ejecutaste, el error completo y una captura. No llegues al taller con el ambiente a medias — no habrá tiempo para instalar.
