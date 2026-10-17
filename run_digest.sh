#!/bin/zsh
# launchd tarafından her sabah çalıştırılır
cd "$(dirname "$0")" && exec .venv/bin/python main.py
