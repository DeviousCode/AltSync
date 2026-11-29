@echo off
setlocal
cd /d "%~dp0"
rem Set ALTSYNC_PUBLIC_URL to the desired public host before a player build.
if not exist ".venv-build\Scripts\python.exe" py -3 -m venv .venv-build
if errorlevel 1 goto fail
".venv-build\Scripts\python.exe" -m pip install -r requirements-companion.txt "pyinstaller==6.22.3"
if errorlevel 1 goto fail
".venv-build\Scripts\python.exe" prepare_release.py
if errorlevel 1 goto fail
".venv-build\Scripts\python.exe" tools\generate_notices.py
if errorlevel 1 goto fail
".venv-build\Scripts\python.exe" tools\prepare_installer_art.py
if errorlevel 1 goto fail
".venv-build\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --windowed --name AltSync --manifest altsync.manifest --icon altsync.ico --add-data "altsync.ico;." --add-data "addon;addon" --add-data "assets\ui\header-horde.png;assets\ui" --add-data "build-config\service.json;." --hidden-import pystray._win32 --exclude-module discord --exclude-module aiohttp --exclude-module lupa companion.py
if errorlevel 1 goto fail
if not defined ISCC set "ISCC=%LOCALAPPDATA%\SushiCode\BuildTools\InnoSetup6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" goto fail
"%ISCC%" installer\AltSync.iss
if errorlevel 1 goto fail
".venv-build\Scripts\python.exe" tools\write_checksums.py --output release\SHA256SUMS.txt release\AltSync_Setup.exe
if errorlevel 1 goto fail
echo Built unsigned release\AltSync_Setup.exe
exit /b 0
:fail
echo Build failed. Check Python 3.12 or newer, Inno Setup 6, and output above.
exit /b 1
