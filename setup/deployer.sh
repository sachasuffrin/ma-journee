#!/bin/sh
# Copie le code du dossier serveur/ sur le serveur et met à jour son environnement Python.
# N'écrase jamais ~/ma-journee/.env ni ~/ma-journee/reglages.toml.
set -eu
SERVEUR="${SERVEUR:-sacha@192.168.6.7}"
ICI="$(cd "$(dirname "$0")/.." && pwd)"
rsync -a --delete --exclude __pycache__ --exclude '*.pyc' "$ICI/serveur/" "$SERVEUR:ma-journee/app/"
ssh "$SERVEUR" '
  set -e
  cd ~/ma-journee
  [ -f reglages.toml ] || cp app/reglages.exemple.toml reglages.toml
  [ -d venv ] || python3 -m venv venv
  venv/bin/pip install -q --disable-pip-version-check -r app/requirements.txt
  echo "Déployé dans ~/ma-journee/app"
  if systemctl is-active --quiet majournee; then sudo -n systemctl restart majournee && echo "Service redémarré."; fi'
