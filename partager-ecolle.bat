@echo off
rem Partage d e-colle avec une autre personne, a distance : voir outils\lanceur.py (mode partage)
title e-colle (partage)
cd /d "%~dp0"
if not exist ".venv\python.exe" (
    echo Environnement Python introuvable : dossier .venv absent. Voir CLAUDE.md.
    pause
    exit /b 1
)
set PYTHONUTF8=1
".venv\python.exe" outils\lanceur.py --partage
if errorlevel 1 pause
