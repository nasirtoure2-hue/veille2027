#!/bin/sh
# Lancement sous macOS ou Linux :  ./lancer.sh   (ou :  sh lancer.sh)
cd "$(dirname "$0")" && exec python3 lancer.py "$@"
