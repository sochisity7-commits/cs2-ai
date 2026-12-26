@echo off
setlocal
cd /d "%~dp0"
title CS2 Offline Head Assist - Start
color 0A

echo ==================================================
echo       CS2 OFFLINE HEAD ASSIST - ONE CLICK
echo ==================================================
echo.
echo Mouse control is locked unless CS2 is foregrounded
echo AND started with the -insecure launch option.
echo Hold LEFT MOUSE BUTTON to activate.
echo.

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo [1/4] Creating a clean Python 3.11 environment...
    py -3.11 -m venv .venv
    if errorlevel 1 (
        echo ERROR: Python 3.11 is not installed or the Python launcher is missing.
        echo Install Python 3.11 x64 from https://www.python.org/downloads/release/python-3119/
        echo Then run START.bat again.
        pause
        exit /b 1
    )
)

set "PY=.venv\Scripts\python.exe"

echo.
echo [2/4] Updating pip tools...
"%PY%" -m ensurepip --upgrade
if errorlevel 1 goto :error
"%PY%" -m pip install --upgrade pip setuptools wheel
if errorlevel 1 goto :error

echo.
echo [3/4] Installing PyTorch CUDA 13.2 for NVIDIA GPUs...
"%PY%" -c "import torch; assert torch.cuda.is_available()" >nul 2>nul
if errorlevel 1 (
    "%PY%" -m pip install --upgrade torch==2.16.0 --index-url https://download.pytorch.org/whl/cu132
    if errorlevel 1 goto :error
)

echo.
echo Installing detector and screen-capture libraries...
"%PY%" -m pip install --upgrade ultralytics mss opencv-python numpy psutil
if errorlevel 1 goto :error

echo.
echo [4/4] Downloading the model if needed and starting...
"%PY%" tracker.py
if errorlevel 1 goto :error

echo.
echo Program closed.
pause
exit /b 0

:error
echo.
echo STARTUP ERROR. Take a photo of the messages above.
pause
exit /b 1
