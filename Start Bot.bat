@echo off
rem Double-click this file to start the bot on Windows. Close the window, or
rem press Ctrl+C in it, to stop.
rem
rem The first run creates a virtual environment in .venv and installs what the
rem bot needs. Existing settings, databases and environments are never
rem overwritten or deleted.

setlocal EnableExtensions DisableDelayedExpansion
title ry
cd /d "%~dp0"
if errorlevel 1 goto finish

set "PACKAGES=import discord, aiohttp, aiosqlite, dotenv, certifi, tzdata, PIL"
set "RESULT=1"

rem ---- Settings -----------------------------------------------------------
if exist ".env" goto find_environment
if defined DISCORD_TOKEN goto find_environment
if exist ".env.txt" goto wrong_name
if not exist ".env.example" goto no_template
copy ".env.example" ".env" >nul
if errorlevel 1 goto no_template
echo.
echo I made a settings file called .env in this folder.
echo Open it in Notepad, put your bot token after DISCORD_TOKEN=, save it,
echo then start this file again.
goto finish

:wrong_name
echo.
echo Your settings file is named ".env.txt". Rename it to ".env", then start again.
echo To see full names in File Explorer, choose View, Show, File name extensions.
goto finish

:no_template
echo.
echo The settings file couldn't be created from .env.example.
echo Download the project again, and unzip it before starting.
goto finish

rem ---- Virtual environment -------------------------------------------------
:find_environment
set "PYTHON="
set "FALLBACK="
for /d %%D in (.venv .venv-* venv) do call :check_environment "%%D"
if not defined PYTHON set "PYTHON=%FALLBACK%"
if defined PYTHON goto packages

set "NEWEST="
call :check_python py -3.13
call :check_python py -3
call :check_python python
call :check_python python3
if not defined NEWEST goto no_python

echo Setting up for the first time. This takes a minute.
call %NEWEST% -m venv .venv
if errorlevel 1 goto no_environment
set "PYTHON=.venv\Scripts\python.exe"

rem ---- Packages -------------------------------------------------------------
:packages
"%PYTHON%" -c "%PACKAGES%" >nul 2>&1
if not errorlevel 1 goto start
echo Installing what the bot needs...
"%PYTHON%" -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto no_packages

rem ---- Start ----------------------------------------------------------------
:start
echo Starting the bot. Press Ctrl+C to stop it.
echo If Windows then asks "Terminate batch job", answer Y.
echo.
"%PYTHON%" main.py
set "RESULT=%ERRORLEVEL%"
goto finish

:no_python
echo.
echo Python 3.10 or newer isn't installed. Get it from:
echo https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" in the installer, then start this file again.
goto finish

:no_environment
echo.
echo The virtual environment couldn't be created. The message above says why.
goto finish

:no_packages
echo.
echo The packages couldn't be installed. Check your internet connection and try again.
goto finish

:finish
echo.
pause
exit /b %RESULT%

rem ---- Helpers --------------------------------------------------------------
:check_environment
rem Prefer an environment that already has everything, else the first that works.
if defined PYTHON exit /b 0
if not exist "%~1\Scripts\python.exe" exit /b 0
"%~1\Scripts\python.exe" -c "" >nul 2>&1
if errorlevel 1 exit /b 0
if not defined FALLBACK set "FALLBACK=%~1\Scripts\python.exe"
"%~1\Scripts\python.exe" -c "%PACKAGES%" >nul 2>&1
if not errorlevel 1 set "PYTHON=%~1\Scripts\python.exe"
exit /b 0

:check_python
if defined NEWEST exit /b 0
call %* -c "import sys; sys.exit(sys.version_info[:2] < (3, 10))" >nul 2>&1
if not errorlevel 1 set "NEWEST=%*"
exit /b 0
