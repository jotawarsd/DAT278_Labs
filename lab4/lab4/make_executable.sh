#!/bin/bash
# make_executable.sh - make all scripts of Lab 4 executable.
# Use it if a command says "Permission denied".
# Usage: bash make_executable.sh      (works even if this file is not executable)

cd "$(dirname "$0")"          # the lab4 folder

find . -type f \( -name "*.sh" -o -name "*.py" \) -exec chmod +x {} +

echo "Done: all scripts in $(pwd) are executable."
