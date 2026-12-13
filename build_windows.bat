@echo off
setlocal
cd /d "%~dp0"

echo ========================================
echo        CTF Manager - Windows Build
echo ========================================
echo.

py -m pip install --upgrade pip
if errorlevel 1 goto failed

py -m pip install -r requirements-build.txt
if errorlevel 1 goto failed

py -m PyInstaller --noconfirm --clean --onefile --windowed --name CTFManager main.py
if errorlevel 1 goto failed

echo.
echo Build complete!
echo Your application is: dist\CTFManager.exe
echo Keep the EXE in a folder where you can write data.
pause
exit /b 0

:failed
echo.
echo Build failed. Check the error messages above.
pause
exit /b 1
