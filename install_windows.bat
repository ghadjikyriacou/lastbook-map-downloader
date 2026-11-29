@echo off
rem LastBook Map Downloader - dependency installer for Windows (GH IT Services). Double-click to start.
title LastBook Map Downloader - installer
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_windows.ps1" %*
if errorlevel 1 (
  echo.
  echo The installer stopped. Read the messages above, then press any key to close.
  pause >nul
)
