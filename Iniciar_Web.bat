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
"%PY_EMB%" -c "import psutil, cryptography, fastapi, uvicorn" >nul 2>&1
if errorlevel 1 (
    echo [GuarIdA] Dependencias incompletas. Completando instalacion...
    call "%RAIZ%Instalar.bat"
    if errorlevel 1 (
        echo [ERROR] Fallo la instalacion de dependencias.
        pause
        exit /b 1
    )
)

echo %* | findstr /I /C:"--remoto" /C:"--remote" >nul
if not errorlevel 1 (
    "%PY_EMB%" "%RAIZ%src\main.py" --web %*
) else (
    "%PY_EMB%" "%RAIZ%src\main.py" --web --auto-close %*
)
if errorlevel 1 (
    echo.
    echo [GuarIdA] El servidor web termino con codigo de error %errorlevel%.
    pause
)
endlocal
