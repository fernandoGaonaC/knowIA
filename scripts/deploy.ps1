#Requires -Version 5.1
<#
.SYNOPSIS
    Despliegue idempotente de knowIA con Docker Compose (Windows/PowerShell).

.DESCRIPTION
    Valida requisitos y .env, prepara BASE_DOCUMENTAL_DIR, construye y levanta
    todos los servicios, espera a que estén saludables y ejecuta smoke tests.
    Si algo falla, imprime el estado de los contenedores y sus logs.

.PARAMETER SkipBuild
    No reconstruye las imágenes (útil si solo cambian variables de entorno).

.PARAMETER Pull
    Descarga las imágenes base (qdrant/ollama) antes de levantar los servicios.

.PARAMETER TimeoutSeconds
    Segundos máximos de espera a que los servicios estén saludables (300 por defecto).
#>
[CmdletBinding()]
param(
    [switch]$SkipBuild,
    [switch]$Pull,
    [int]$TimeoutSeconds = 300
)

$ErrorActionPreference = 'Continue'
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = (Resolve-Path (Join-Path $ScriptDir '..')).Path
Set-Location -LiteralPath $Root

function Write-Step([string]$Message) {
    Write-Host "`n==> $Message" -ForegroundColor Cyan
}

function Write-Ok([string]$Message) {
    Write-Host "  OK  $Message" -ForegroundColor Green
}

function Write-Note([string]$Message) {
    Write-Host "  AVISO  $Message" -ForegroundColor Yellow
}

function Stop-Deploy([string]$Message) {
    Write-Host "`nERROR: $Message" -ForegroundColor Red
    exit 1
}

function Get-DotEnv {
    param([string]$Path)

    $values = @{}
    foreach ($raw in Get-Content -LiteralPath $Path -Encoding UTF8) {
        $line = $raw.Trim()
        if (-not $line -or $line.StartsWith('#')) { continue }
        if ($line.StartsWith('export ')) { $line = $line.Substring(7).Trim() }
        $idx = $line.IndexOf('=')
        if ($idx -lt 1) { continue }
        $key = $line.Substring(0, $idx).Trim()
        $value = $line.Substring($idx + 1).Trim()
        if ($value.Length -ge 2 -and (
                ($value.StartsWith('"') -and $value.EndsWith('"')) -or
                ($value.StartsWith("'") -and $value.EndsWith("'"))
            )) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        $values[$key] = $value
    }
    return $values
}

function Get-ComposeContainerId {
    param([string]$Service)

    $lines = @(& docker compose ps -a -q $Service 2>$null)
    if ($LASTEXITCODE -ne 0 -or $lines.Count -eq 0) { return $null }
    return ([string]$lines[0]).Trim()
}

function Get-ContainerState {
    param([string]$Service)

    $id = Get-ComposeContainerId -Service $Service
    if (-not $id) { return 'missing|none|none' }
    $lines = @(& docker inspect --format '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}|{{.State.ExitCode}}' $id 2>$null)
    if ($LASTEXITCODE -ne 0 -or $lines.Count -eq 0) { return 'missing|none|none' }
    return ([string]$lines[0]).Trim()
}

function Test-HttpEndpoint {
    param(
        [string]$Url,
        [string]$ExpectedText
    )

    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
        if ($response.StatusCode -ne 200) { return $false }
        if ($ExpectedText -and ($response.Content -notmatch $ExpectedText)) { return $false }
        return $true
    } catch {
        return $false
    }
}

function Show-Diagnostics {
    Write-Host "`n--- docker compose ps ---" -ForegroundColor Yellow
    & docker compose ps -a
    foreach ($service in @('ollama-init', 'backend', 'frontend')) {
        $id = Get-ComposeContainerId -Service $service
        if ($id) {
            Write-Host "`n--- logs: $service (últimas 60 líneas) ---" -ForegroundColor Yellow
            & docker compose logs --no-color --tail=60 $service
        }
    }
}

try {
    Write-Step 'Comprobando requisitos'
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Stop-Deploy 'Docker no está instalado o no está en el PATH.'
    }
    & docker info *> $null
    if ($LASTEXITCODE -ne 0) {
        Stop-Deploy 'Docker daemon no está en ejecución. Inicia Docker Desktop.'
    }
    & docker compose version *> $null
    if ($LASTEXITCODE -ne 0) {
        Stop-Deploy 'El plugin docker compose (v2) no está disponible.'
    }
    Write-Ok 'Docker y Docker Compose disponibles'

    Write-Step 'Validando .env'
    $envPath = Join-Path $Root '.env'
    if (-not (Test-Path -LiteralPath $envPath)) {
        Stop-Deploy 'No existe .env en la raíz del repositorio. Copia .env.example a .env y completa GITHUB_APP_CLIENT_ID y GITHUB_APP_CLIENT_SECRET.'
    }
    $envValues = Get-DotEnv -Path $envPath
    $invalid = @()
    foreach ($key in @('GITHUB_APP_CLIENT_ID', 'GITHUB_APP_CLIENT_SECRET')) {
        $value = ''
        if ($envValues.ContainsKey($key)) { $value = [string]$envValues[$key] }
        if ([string]::IsNullOrWhiteSpace($value) -or $value -match '^(TU_|<.*>|changeme|your_)') {
            $invalid += $key
        }
    }
    if ($invalid.Count -gt 0) {
        Stop-Deploy ("Faltan variables obligatorias en .env (o tienen valor de ejemplo): " + ($invalid -join ', ') + '. Complétalas antes de desplegar.')
    }
    Write-Ok 'Variables obligatorias de .env presentes'

    Write-Step 'Preparando directorio documental'
    $baseDocRaw = '../BaseDocumental'
    if ($envValues.ContainsKey('BASE_DOCUMENTAL_DIR') -and -not [string]::IsNullOrWhiteSpace([string]$envValues['BASE_DOCUMENTAL_DIR'])) {
        $baseDocRaw = ([string]$envValues['BASE_DOCUMENTAL_DIR']).Trim()
    }
    if ([System.IO.Path]::IsPathRooted($baseDocRaw)) {
        $baseDoc = [System.IO.Path]::GetFullPath($baseDocRaw)
    } else {
        $baseDoc = [System.IO.Path]::GetFullPath((Join-Path $Root $baseDocRaw))
    }
    if (-not (Test-Path -LiteralPath $baseDoc)) {
        New-Item -ItemType Directory -Path $baseDoc -Force | Out-Null
        Write-Note "Se creó el directorio BASE_DOCUMENTAL_DIR: $baseDoc"
    }
    $actasDir = Join-Path $baseDoc 'desarrollo'
    if (-not (Test-Path -LiteralPath $actasDir)) {
        New-Item -ItemType Directory -Path $actasDir -Force | Out-Null
    }
    Write-Ok "Base documental: $baseDoc"

    if ($Pull) {
        Write-Step 'Descargando imágenes base'
        & docker compose pull
        if ($LASTEXITCODE -ne 0) {
            Stop-Deploy 'Falló docker compose pull.'
        }
    }

    Write-Step 'Construyendo y levantando servicios'
    $upArgs = @('compose', 'up', '-d', '--remove-orphans')
    if (-not $SkipBuild) { $upArgs += '--build' }
    & docker @upArgs
    if ($LASTEXITCODE -ne 0) {
        Show-Diagnostics
        Stop-Deploy 'Falló docker compose up.'
    }
    Write-Ok 'Contenedores creados/iniciados'

    Write-Step "Esperando servicios saludables (máx. ${TimeoutSeconds}s)"
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    $ready = $false
    while ((Get-Date) -lt $deadline) {
        $allOk = $true
        foreach ($svc in @('qdrant', 'modelo', 'ollama-init', 'backend', 'frontend')) {
            $state = Get-ContainerState -Service $svc
            $parts = $state.Split('|')
            $status = $parts[0]
            $health = $parts[1]
            $exitCode = $parts[2]
            switch ($svc) {
                'qdrant' {
                    if ($status -ne 'running') { $allOk = $false }
                }
                'ollama-init' {
                    if (-not ($status -eq 'exited' -and $exitCode -eq '0')) { $allOk = $false }
                }
                default {
                    if ($status -ne 'running' -or $health -ne 'healthy') { $allOk = $false }
                }
            }
        }
        if ($allOk) {
            $ready = $true
            break
        }
        Start-Sleep -Seconds 3
    }
    if (-not $ready) {
        Show-Diagnostics
        Stop-Deploy "Los servicios no alcanzaron estado saludable en ${TimeoutSeconds}s."
    }
    Write-Ok 'Contenedores saludables'

    Write-Step 'Verificando endpoints (smoke tests)'
    $checks = @(
        @{ Name = 'Backend'; Url = 'http://localhost:8000/'; Pattern = '"status"' },
        @{ Name = 'Frontend'; Url = 'http://localhost:3000/'; Pattern = $null },
        @{ Name = 'Qdrant'; Url = 'http://localhost:6333/readyz'; Pattern = $null },
        @{ Name = 'Ollama (modelo)'; Url = 'http://localhost:11434/api/tags'; Pattern = 'nomic-embed-text' }
    )
    foreach ($check in $checks) {
        if (-not (Test-HttpEndpoint -Url $check.Url -ExpectedText $check.Pattern)) {
            Show-Diagnostics
            Stop-Deploy ("Falló la verificación de " + $check.Name + " (" + $check.Url + ').')
        }
        Write-Ok ($check.Name + ': ' + $check.Url)
    }

    Write-Host "`nDespliegue completado correctamente." -ForegroundColor Green
    Write-Host '  Frontend: http://localhost:3000'
    Write-Host '  Backend:  http://localhost:8000/docs'
    Write-Host '  Qdrant:   http://localhost:6333/dashboard'
    Write-Host '  Logs:     docker compose logs -f backend frontend'
} catch {
    Write-Host "`nERROR inesperado: $($_.Exception.Message)" -ForegroundColor Red
    Show-Diagnostics
    exit 1
}
