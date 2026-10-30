#!/bin/sh
# Installe (ou met à jour) le service systemd « majournee » sur le serveur. Demande le mot de passe sudo du serveur.
set -eu
SERVEUR="${SERVEUR:-sacha@192.168.6.7}"
ICI="$(cd "$(dirname "$0")/.." && pwd)"
sh "$ICI/setup/deployer.sh"
ssh -t "$SERVEUR" '
  sudo install -m 644 ~/ma-journee/app/systemd/majournee.service /etc/systemd/system/majournee.service &&
  echo "sacha ALL=(root) NOPASSWD: /usr/bin/systemctl restart majournee" | sudo tee /etc/sudoers.d/majournee >/dev/null &&
  sudo chmod 440 /etc/sudoers.d/majournee && sudo visudo -cf /etc/sudoers.d/majournee >/dev/null &&
  sudo systemctl daemon-reload &&
  sudo systemctl enable --now majournee &&
  sudo systemctl restart majournee &&
  sleep 3 && systemctl is-active majournee && echo "Service majournee installé et démarré."'
