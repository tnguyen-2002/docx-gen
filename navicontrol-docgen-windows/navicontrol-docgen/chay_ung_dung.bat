@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Navicontrol - Ho So Giam Dinh Cat Nhap Khau

echo ================================================================
echo   NAVICONTROL - KHOI DONG PHAN MEM HO SO GIAM DINH
echo   Thu muc hien tai: %CD%
echo ================================================================

if not exist "app.py" goto :not_extracted

REM Tim Python that tren Windows (tranh WindowsApps Store stub gia)
set "PY_CMD="

py -3 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY_CMD=py -3"
if defined PY_CMD goto :found_python

python -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY_CMD=python"
if defined PY_CMD goto :found_python

for /d %%D in ("%LocalAppData%\Programs\Python\Python3*") do (
    if exist "%%D\python.exe" set "PY_CMD="%%D\python.exe""
)
if defined PY_CMD goto :found_python

goto :no_python

:found_python
echo [OK] Da tim thay Python: %PY_CMD%

if exist ".venv\Scripts\python.exe" goto :check_deps

echo [1/2] Dang tao moi truong Python (.venv) lan dau...
%PY_CMD% -m venv .venv
if errorlevel 1 goto :venv_failed

:check_deps
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, openpyxl, docx, pypdf" >nul 2>nul
if not errorlevel 1 goto :run_app

echo [2/2] Dang cai dat thu vien (chi can mang Internet o lan chay dau)...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :pip_failed

:run_app
echo.
echo Dang mo giao dien Web tren trinh duyet...
".venv\Scripts\python.exe" app.py
echo.
echo Ung dung da dung.
pause
exit /b 0

:not_extracted
echo.
echo [LOI] Khong tim thay file app.py!
echo Co the ban dang nhap dup truc tiep ben trong file nen .ZIP.
echo Hay click chuot phai vao file .ZIP, chon "Extract All..." (Giai nen)
echo ra thu muc rieng roi moi chay file chay_ung_dung.bat.
echo.
pause
exit /b 1

:no_python
echo.
echo [LOI] May tinh chua cai Python!
echo 1. Tai Python 3.10+ tai: https://www.python.org/downloads/windows/
echo 2. Tich chon o "Add python.exe to PATH" roi bam Install Now.
echo.
pause
exit /b 1

:venv_failed
echo.
echo [LOI] Khong tao duoc thu muc .venv. Thu chay truc tiep bang Python he thong...
%PY_CMD% -m pip install -r requirements.txt
%PY_CMD% app.py
pause
exit /b 1

:pip_failed
echo.
echo [LOI] Khong cai dat duoc thu vien trong requirements.txt.
echo Vui long kiem tra ket noi Internet hoac tuong lua cong ty.
echo.
pause
exit /b 1
