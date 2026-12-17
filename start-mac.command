#!/bin/bash
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "First run: setting things up. This takes a minute or two..."
  python3 -m venv .venv || { echo "Python isn't installed. Get it from https://www.python.org/downloads/"; read -r; exit 1; }
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt || { echo "Install failed."; read -r; exit 1; }
fi
.venv/bin/python run.py
