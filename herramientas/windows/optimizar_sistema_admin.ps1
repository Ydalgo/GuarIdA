param(
    [string]$RaizRepo = "",
    [switch]$Confirmado,
    [switch]$Revertir
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($RaizRepo)) {
    $RaizRepo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
} else {
    $RaizRepo = (Resolve-Path $RaizRepo).Path
}

$DirBinarios = Join-Path $RaizRepo "binarios"
$DirModelos = Join-Path $RaizRepo "datos\models"
$DirDatos = Join-Path $RaizRepo "datos"
$RutaBackup = Join-Path $DirDatos "backup_os_admin.json"
$RegGraphics = "HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers"
$GuidHighPerf = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"

function Test-EsAdministrador {
    $identidad = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identidad)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Mostrar-AvisoYBeneficios {
    Write-Host ""
    Write-Host "===========================================================================" -ForegroundColor Cyan
    Write-Host "  GUARIDA // OPTIMIZACION UNICA DEL SISTEMA (GPU, DEFENDER Y ENERGIA)" -ForegroundColor Cyan
    Write-Host "===========================================================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "[IMPORTANCIA]" -ForegroundColor Yellow
    Write-Host "  Muy recomendable para el Modo Worker autonomo y sesiones largas con"
    Write-Host "  modelos grandes en GPU/iGPU Vulkan."
    Write-Host ""
    Write-Host "[BENEFICIOS (se aplica UNA sola vez para todos los usuarios)]" -ForegroundColor Green
    Write-Host "  1. TdrDelay=30s y TdrDdiDelay=30s (antes 2s/5s): evita que Windows"
    Write-Host "     reinicie el driver grafico (ErrorDeviceLost en Vulkan) durante"
    Write-Host "     prompts largos."
    Write-Host "  2. Exclusion en Windows Defender para 'binarios\' y 'datos\models\':"
    Write-Host "     acelera la carga y el cambio de modelos GGUF de varios GB."
    Write-Host "  3. Esquema de energia Alto rendimiento disponible: permite que GuarIdA"
    Write-Host "     y el Worker lo activen temporalmente despues sin pedir admin."
    Write-Host ""
    Write-Host "[RIESGOS Y REVERSIBILIDAD]" -ForegroundColor Magenta
    Write-Host "  - Si un kernel GPU se bloquea de verdad, Windows tardara hasta 30s"
    Write-Host "    (en lugar de 2s) en reiniciar la pantalla."
    Write-Host "  - Defender dejara de escanear en tiempo real 'binarios\' y 'datos\models\'."
    Write-Host "    (GuarIdA verifica los binarios por SHA-256 al descargarlos)."
    Write-Host "  - Requiere REINICIAR Windows para que TdrDelay surta efecto."
    Write-Host "  - Se guarda copia previa en 'datos\backup_os_admin.json' y puedes"
    Write-Host "    revertir todo ejecutando este script con -Revertir."
    Write-Host ""
    Write-Host "[POR QUE REQUIERE PRIVILEGIOS ELEVADOS]" -ForegroundColor Cyan
    Write-Host "  Escribir en HKLM, registrar exclusiones de Defender y habilitar planes"
    Write-Host "  globales son cambios de sistema protegidos por UAC. Solo se piden"
    Write-Host "  esta unica vez; despues GuarIdA y el Worker corren como usuario normal."
    Write-Host ""
}

if (-not (Test-EsAdministrador)) {
    if (-not $Confirmado) {
        Mostrar-AvisoYBeneficios
        $accionTxt = if ($Revertir) { "REVERTIR" } else { "APLICAR" }
        $resp = Read-Host "¿Deseas $accionTxt esta configuracion ahora? Se abrira el aviso UAC de Windows [s/N]"
        if ($resp -notmatch "^[sSyY]") {
            Write-Host "[CANCELADO] No se realizaron cambios en el sistema." -ForegroundColor DarkYellow
            exit 0
        }
    }

    $argList = @(
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-File", "`"$PSCommandPath`"",
        "-RaizRepo", "`"$RaizRepo`"",
        "-Confirmado"
    )
    if ($Revertir) {
        $argList += "-Revertir"
    }
    $proc = Start-Process -FilePath "powershell.exe" -ArgumentList $argList -Verb RunAs -Wait -PassThru
    exit $proc.ExitCode
}

if ($Revertir) {
    Write-Host "[REVERTIR] Restaurando configuracion previa del sistema..." -ForegroundColor Yellow
    if (Test-Path $RutaBackup) {
        $bk = Get-Content -Path $RutaBackup -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($prop in @("TdrDelay", "TdrDdiDelay")) {
            $prevVal = $bk.$prop
            if ($null -eq $prevVal) {
                Remove-ItemProperty -Path $RegGraphics -Name $prop -ErrorAction SilentlyContinue
            } else {
                New-ItemProperty -Path $RegGraphics -Name $prop -Value ([int]$prevVal) -PropertyType DWord -Force | Out-Null
            }
        }
    } else {
        Remove-ItemProperty -Path $RegGraphics -Name "TdrDelay" -ErrorAction SilentlyContinue
        Remove-ItemProperty -Path $RegGraphics -Name "TdrDdiDelay" -ErrorAction SilentlyContinue
    }
    try {
        Remove-MpPreference -ExclusionPath $DirBinarios, $DirModelos -ErrorAction SilentlyContinue
    } catch {}
    Write-Host "[OK] Configuracion revertida. Reinicia Windows para aplicar el TDR original." -ForegroundColor Green
    exit 0
}

if (-not (Test-Path $DirDatos)) {
    New-Item -ItemType Directory -Path $DirDatos -Force | Out-Null
}
if (-not (Test-Path $RegGraphics)) {
    New-Item -Path $RegGraphics -Force | Out-Null
}

# Guardar estado previo en datos/backup_os_admin.json (solo primera vez)
if (-not (Test-Path $RutaBackup)) {
    $regActual = Get-ItemProperty -Path $RegGraphics -ErrorAction SilentlyContinue
    $backupObj = @{
        fecha_iso   = (Get-Date).ToUniversalTime().ToString("o")
        TdrDelay    = if ($null -ne $regActual.TdrDelay) { [int]$regActual.TdrDelay } else { $null }
        TdrDdiDelay = if ($null -ne $regActual.TdrDdiDelay) { [int]$regActual.TdrDdiDelay } else { $null }
    }
    $backupObj | ConvertTo-Json | Set-Content -Path $RutaBackup -Encoding UTF8
}

Write-Host "[1/3] Configurando TdrDelay=30 y TdrDdiDelay=30 en GraphicsDrivers..." -ForegroundColor Yellow
New-ItemProperty -Path $RegGraphics -Name "TdrDelay" -Value 30 -PropertyType DWord -Force | Out-Null
New-ItemProperty -Path $RegGraphics -Name "TdrDdiDelay" -Value 30 -PropertyType DWord -Force | Out-Null

Write-Host "[2/3] Registrando exclusiones en Windows Defender..." -ForegroundColor Yellow
try {
    if (-not (Test-Path $DirBinarios)) { New-Item -ItemType Directory -Path $DirBinarios -Force | Out-Null }
    if (-not (Test-Path $DirModelos)) { New-Item -ItemType Directory -Path $DirModelos -Force | Out-Null }
    Add-MpPreference -ExclusionPath $DirBinarios, $DirModelos -ErrorAction Stop
    Write-Host "      Excluidas: $DirBinarios y $DirModelos" -ForegroundColor Green
} catch {
    Write-Host "      [AVISO] No se pudo registrar exclusion en Defender: $($_.Exception.Message)" -ForegroundColor DarkYellow
}

Write-Host "[3/3] Verificando esquema de energia Alto rendimiento..." -ForegroundColor Yellow
$planes = (& powercfg /list) -join "`n"
if ($planes -notmatch $GuidHighPerf) {
    & powercfg -duplicatescheme $GuidHighPerf | Out-Null
}

Write-Host ""
Write-Host "[OK] Optimizacion del sistema aplicada para todos los usuarios." -ForegroundColor Green
Write-Host "     IMPORTANTE: Reinicia Windows una vez para que TdrDelay=30s quede activo." -ForegroundColor Cyan
