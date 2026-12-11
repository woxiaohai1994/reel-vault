@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
where py >nul 2>&1
if errorlevel 1 goto TryPython
py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 goto Py312
py -3.13 -c "import sys" >nul 2>&1
if not errorlevel 1 goto Py313
:TryPython
where python >nul 2>&1
if errorlevel 1 goto Missing
python -c "import sys; sys.exit(sys.version_info[:2] not in ((3,12),(3,13)))" >nul 2>&1
if errorlevel 1 goto Missing
python launch.py %*
goto End
:Py312
py -3.12 launch.py %*
goto End
:Py313
py -3.13 launch.py %*
goto End
:Missing
echo Install Python 3.12 or 3.13 from https://www.python.org/downloads/windows/
echo Enable "Add Python to PATH" and then double-click this launcher again.
pause
popd
exit /b 1
:End
set "code=%errorlevel%"
if not "%code%"=="0" pause
popd
exit /b %code%
