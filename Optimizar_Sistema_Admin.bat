@echo off
setlocal
set "RAIZ=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%RAIZ%herramientas\windows\optimizar_sistema_admin.ps1" -RaizRepo "%RAIZ%" %*
if errorlevel 1 (
    echo.
    echo [ERROR] No se pudo completar la optimizacion del sistema.
    pause
    exit /b 1
)
pause
endlocal
