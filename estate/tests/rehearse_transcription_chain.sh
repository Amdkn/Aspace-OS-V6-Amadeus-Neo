#!/usr/bin/env bash
# Répétition W05-M03 : le lot synthétique traverse la chaîne transcription → normalisation → entités ;
# le changement de modèle de l'étape (c) ne refait ni (a) ni (b) ; le débit est mesuré.
# Avec un argument, la preuve JSON est écrite à ce chemin (ex. estate/chain/results/2026-12-13-w05-m03-run.json).
set -euo pipefail
cd "$(dirname "$0")/../.."
if [ "$#" -ge 1 ]; then
  python3 -I estate/tests/test_transcription_chain.py --evidence "$1"
else
  python3 -I estate/tests/test_transcription_chain.py
fi
