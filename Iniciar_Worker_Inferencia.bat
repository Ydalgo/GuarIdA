@echo off
setlocal
set "RAIZ=%~dp0"
set "PY_EMB=%RAIZ%runtime\python\python.exe"

if not exist "%PY_EMB%" (
    echo [GuarIdA] No se encontro Python embebido en runtime\python.
    echo [GuarIdA] Ejecutando instalacion automatica desde cero...
    call "%RAIZ%Instalar.bat"
    if errorlevel 1 (
        echo [ERROR] Fallo la instalacion automatica.
        pause
        exit /b 1
    )
)

set "PYTHONPATH=%RAIZ%src;%PYTHONPATH%"
echo [GuarIdA] Iniciando Worker de Inferencia con tu configuracion guardada...
"%PY_EMB%" "%RAIZ%src\main.py" serve %*
if errorlevel 1 (
    echo.
    echo [GuarIdA] El worker termino con codigo de error %errorlevel%.
    pause
)
endlocal
