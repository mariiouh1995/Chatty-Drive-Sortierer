#!/bin/zsh
cd "${0:A:h}"
if [[ -d "$HOME/Applications/Ablage.app" ]]; then
  open "$HOME/Applications/Ablage.app"
elif [[ -d "dist/Ablage.app" ]]; then
  open "dist/Ablage.app"
elif [[ -x ".build-venv/bin/python" ]]; then
  .build-venv/bin/python server.py
else
  python3 server.py
fi
