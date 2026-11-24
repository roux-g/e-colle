@echo off
rem Lanceur de developpement d e-colle : voir outils\lanceur.py
title e-colle (serveur local)
cd /d "%~dp0"
if not exist ".venv\python.exe" (
    echo Environnement Python introuvable : dossier .venv absent. Voir CLAUDE.md.
    pause
    exit /b 1
)
set PYTHONUTF8=1
".venv\python.exe" outils\lanceur.py
if errorlevel 1 pause
