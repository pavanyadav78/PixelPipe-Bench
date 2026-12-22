@echo off
title PixelPipe Bench 1.2
cd /d "%~dp0"
set BL=%BLENDER%
if "%BL%"=="" for /d %%D in ("%ProgramFiles%\Blender Foundation\Blender *") do if exist "%%D\blender.exe" set BL=%%D\blender.exe
if "%BL%"=="" (
  echo Blender was not found. Install Blender 5.3 from blender.org, or set BLENDER to the full path of blender.exe.
  pause & exit /b 1
)
echo PixelPipe Bench 1.2 - CPU, GPU and Blender test. Takes about 17 minutes.
echo Plug in your laptop, close other apps, and don't use the PC while it runs.
echo Using "%BL%"
echo.
"%BL%" -b --factory-startup -P bench\run.py -- %*
echo.
pause
