@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Dong goi Navicontrol thanh file .EXE (Windows)

if not exist "app.py" (
    echo [LOI] Vui long giai nen toan bo thu muc truoc khi chay!
    pause
    exit /b 1
)

set "PY_CMD="
py -3 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY_CMD=py -3"
if not defined PY_CMD (
    python -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY_CMD=python"
)
if not defined PY_CMD (
    echo [LOI] Chua tim thay Python tren may tinh!
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    %PY_CMD% -m venv .venv
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
    echo [LOI] Cai dat PyInstaller that bai!
    pause
    exit /b 1
)

".venv\Scripts\pyinstaller.exe" --noconfirm --clean ^
    --name "NavicontrolDocGen" ^
    --add-data "templates_docx;templates_docx" ^
    --add-data "static;static" ^
    --add-data "sample_data;sample_data" ^
    --hidden-import "uvicorn.logging" ^
    --hidden-import "uvicorn.loops" ^
    --hidden-import "uvicorn.loops.auto" ^
    --hidden-import "uvicorn.protocols" ^
    --hidden-import "uvicorn.protocols.http" ^
    --hidden-import "uvicorn.protocols.http.auto" ^
    --hidden-import "uvicorn.protocols.websockets" ^
    --hidden-import "uvicorn.protocols.websockets.auto" ^
    --hidden-import "uvicorn.lifespan" ^
    --hidden-import "uvicorn.lifespan.on" ^
    launcher.py

echo.
echo =================================================================
echo HOAN TAT! Mo file sau de chay:
echo   dist\NavicontrolDocGen\NavicontrolDocGen.exe
echo =================================================================
pause
