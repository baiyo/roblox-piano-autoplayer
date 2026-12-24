@echo off
rem stellovate

setlocal
title Roblox Piano
pushd "%~dp0"

if exist ".venv\installed.txt" goto play

echo Setting up for the first time. This takes a minute.
set "PYTHON=py -3"
where py >nul 2>nul || set "PYTHON=python"
%PYTHON% -m venv .venv
if errorlevel 1 goto python_missing
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --quiet -e .
if errorlevel 1 goto install_failed
echo installed> ".venv\installed.txt"

:play
if "%~1"=="" (
    ".venv\Scripts\python.exe" -m roblox_piano pick
) else (
    ".venv\Scripts\python.exe" -m roblox_piano play "%~1"
)
if errorlevel 1 goto finish
popd
exit /b 0

:python_missing
echo Python 3.10 or newer is needed. Get it from https://www.python.org/downloads/
goto finish

:install_failed
echo Setup failed. Check your internet connection and run this again.

:finish
popd
pause
