#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -d .venv ]]; then
  echo "No existe .venv. Crea el entorno siguiendo las instrucciones del README.md."
  exit 1
fi
source .venv/bin/activate
exec python main.py
