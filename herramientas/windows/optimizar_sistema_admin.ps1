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
$RutaPlanes = Join-Path $DirDatos "planes_energia.json"
$RegGraphics = "HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers"
$GuidHighPerf = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
$GuidBalanced = "381b4222-f694-41f0-9685-ff5bb260df2e"
$SubProcessor = "54533251-82be-4824-96c1-47b60b740d00"
$SettingMin = "893dee8e-2bef-41e0-89c6-b55d0929964c"
$SettingMax = "bc5038f7-23e0-4960-96da-33abaf5935ec"
$SubPcie = "501a4d13-42af-4429-9fd1-a8218c268e20"
$SettingAspm = "ee12f906-d277-404b-b6da-e5fa1a576df5"
$NombrePlanTurbo = "GuarIdA Turbo"
$NombrePlanEnfriamiento = "GuarIdA Enfriamiento"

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
    Write-Host "  3. Esquemas de energia gestionados por GuarIdA (sin volver a pedir admin):"
    Write-Host "     - 'GuarIdA Turbo' (min 5%, max 100%, PCIe ASPM desactivado) para inferencia y afinamiento."
    Write-Host "     - 'GuarIdA Enfriamiento' (min 5%, max 65% AC / 55% DC) para pausas termicas."
    Write-Host "     Se guardan sus GUID en 'datos\planes_energia.json'."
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
    if (Test-Path $RutaPlanes) {
        try {
            $planesCfg = Get-Content -Path $RutaPlanes -Raw -Encoding UTF8 | ConvertFrom-Json
            $activoTxt = (& powercfg /getactivescheme) -join " "
            foreach ($k in @("turbo_guid", "enfriamiento_guid")) {
                $guidPlan = $planesCfg.$k
                if ($guidPlan) {
                    if ($activoTxt -match [regex]::Escape($guidPlan)) {
                        & powercfg /setactive $GuidBalanced | Out-Null
                    }
                    & powercfg /delete $guidPlan | Out-Null
                }
            }
            Remove-Item -Path $RutaPlanes -Force -ErrorAction SilentlyContinue
            Write-Host "      Planes 'GuarIdA Turbo' y 'GuarIdA Enfriamiento' eliminados." -ForegroundColor Green
        } catch {
            Write-Host "      [AVISO] No se pudieron eliminar todos los planes GuarIdA: $($_.Exception.Message)" -ForegroundColor DarkYellow
        }
    }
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

function Obtener-GuidPorNombre {
    param([string]$NombrePlan)
    $salida = & powercfg /list
    foreach ($linea in $salida) {
        if ($linea -match "([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}).*\((.+)\)") {
            $g = $matches[1]
            $n = $matches[2].Trim()
            if ($n -eq $NombrePlan) {
                return $g
            }
        }
    }
    return $null
}

function Asegurar-PlanEnergia {
    param(
        [string]$Nombre,
        [string]$GuidBase,
        [string]$Descripcion,
        [int]$MinAc,
        [int]$MaxAc,
        [int]$MinDc,
        [int]$MaxDc
    )
    $guid = Obtener-GuidPorNombre -NombrePlan $Nombre
    if (-not $guid) {
        $dup = (& powercfg -duplicatescheme $GuidBase) -join " "
        if ($dup -match "([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})") {
            $guid = $matches[1]
        } else {
            throw "No se pudo duplicar el esquema base $GuidBase para '$Nombre'."
        }
        & powercfg -changename $guid $Nombre $Descripcion | Out-Null
    }
    & powercfg /setacvalueindex $guid $SubProcessor $SettingMin $MinAc | Out-Null
    & powercfg /setdcvalueindex $guid $SubProcessor $SettingMin $MinDc | Out-Null
    & powercfg /setacvalueindex $guid $SubProcessor $SettingMax $MaxAc | Out-Null
    & powercfg /setdcvalueindex $guid $SubProcessor $SettingMax $MaxDc | Out-Null
    return $guid
}

Write-Host "[3/3] Configurando planes de energia 'GuarIdA Turbo' y 'GuarIdA Enfriamiento'..." -ForegroundColor Yellow
$planes = (& powercfg /list) -join "`n"
if ($planes -notmatch $GuidHighPerf) {
    & powercfg -duplicatescheme $GuidHighPerf | Out-Null
}
$guidTurbo = Asegurar-PlanEnergia -Nombre $NombrePlanTurbo -GuidBase $GuidHighPerf -Descripcion "Perfil GuarIdA de alto rendimiento para inferencia y afinamiento (min 5%, max 100%, PCIe ASPM off)." -MinAc 5 -MaxAc 100 -MinDc 5 -MaxDc 100
try {
    # Desactiva PCIe Link State Power Management (ASPM = 0) unicamente en 'GuarIdA Turbo' para evitar latencias de despertar GPU
    & powercfg /setacvalueindex $guidTurbo $SubPcie $SettingAspm 0 | Out-Null
    & powercfg /setdcvalueindex $guidTurbo $SubPcie $SettingAspm 0 | Out-Null
} catch {
    Write-Host "      [AVISO] No se pudo ajustar PCIe ASPM en 'GuarIdA Turbo': $($_.Exception.Message)" -ForegroundColor DarkYellow
}
$guidEnfriamiento = Asegurar-PlanEnergia -Nombre $NombrePlanEnfriamiento -GuidBase $GuidBalanced -Descripcion "Perfil GuarIdA de enfriamiento activo sin Turbo Boost (min 5%, max 65% AC / 55% DC)." -MinAc 5 -MaxAc 65 -MinDc 5 -MaxDc 55
$infoPlanes = @{
    fecha_iso         = (Get-Date).ToUniversalTime().ToString("o")
    turbo_nombre      = $NombrePlanTurbo
    turbo_guid        = $guidTurbo
    enfriamiento_nombre = $NombrePlanEnfriamiento
    enfriamiento_guid = $guidEnfriamiento
}
$infoPlanes | ConvertTo-Json | Set-Content -Path $RutaPlanes -Encoding UTF8
Write-Host "      GuarIdA Turbo:        $guidTurbo (min 5%, max 100%)" -ForegroundColor Green
Write-Host "      GuarIdA Enfriamiento: $guidEnfriamiento (min 5%, max 65% AC / 55% DC)" -ForegroundColor Green
Write-Host "      Guardado en:          $RutaPlanes" -ForegroundColor Green

Write-Host ""
Write-Host "[OK] Optimizacion del sistema aplicada para todos los usuarios." -ForegroundColor Green
Write-Host "     A partir de ahora GuarIdA puede alternar entre Turbo y Enfriamiento sin admin." -ForegroundColor Cyan
Write-Host "     IMPORTANTE: Reinicia Windows una vez para que TdrDelay=30s quede activo." -ForegroundColor Cyan
