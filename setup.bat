@echo off
title AttendAI - Setup
echo ====================================
echo  AttendAI Setup
echo ====================================
echo.

echo [1/4] Checking Python installation...
set "PYTHON_CMD=python"
where python >nul 2>nul
if errorlevel 1 (
    where py >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Python not found. Please install Python 3.10+
        pause
        exit /b 1
    )
    set "PYTHON_CMD=py"
)
%PYTHON_CMD% --version
if errorlevel 1 (
    echo [ERROR] Python not found. Please install Python 3.10+
    pause
    exit /b 1
)

echo.
echo [2/4] Installing Python dependencies...
%PYTHON_CMD% -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies
    pause
    exit /b 1
)

echo.
echo [3/4] Creating directories...
if not exist "dataset" mkdir dataset
if not exist "trainer" mkdir trainer
if not exist "captured_alerts" mkdir captured_alerts
if not exist "attendance_logs" mkdir attendance_logs
if not exist "known_faces" mkdir known_faces
if not exist "reports" mkdir reports
if not exist "logs" mkdir logs

echo.
echo [4/4] Checking Haar Cascade file...
if exist "haarcascade_frontalface_default.xml" (
    echo [OK] Haar Cascade file found
) else (
    echo [WARNING] Haar Cascade file not found!
    echo Download it from:
    echo https://github.com/opencv/opencv/blob/master/data/haarcascades/haarcascade_frontalface_default.xml
)

if not exist ".env" (
    echo.
    echo [NOTE] No .env file found. Copy .env.example to .env and add your email credentials.
)

echo.
echo ====================================
echo  Setup Complete!
echo ====================================
echo.
echo Quick Start:
echo 1. python START.py             - Launcher menu
echo 2. python register_faces.py   - Register people
echo 3. python train.py            - Train model
echo 4. python main.py             - Run CLI
echo.
echo Documentation: See README.md
echo.
pause
