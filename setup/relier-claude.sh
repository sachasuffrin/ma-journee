#!/bin/sh
# Relie Claude Code (sur le serveur) à l'abonnement Claude Pro, sans clé API et sans copier-coller du jeton.
# 1. claude setup-token sur le serveur : on ouvre le lien, on autorise, on colle le CODE (court) de la page ;
# 2. l'écran est enregistré dans un fichier protégé sur le serveur, le jeton y est retrouvé et testé,
#    puis enregistré dans ~/ma-journee/.env et le fichier est effacé. Le jeton ne sert qu'au programme claude.
SERVEUR="${SERVEUR:-sacha@192.168.6.7}"
clear
echo "=== Relier Claude Code à ton abonnement Claude Pro ==="
echo "1. Ouvre le lien qui va s'afficher (ou demande-le à Claude dans la conversation)."
echo "2. Autorise, puis colle ici le CODE que la page affiche, et Entrée."
echo "3. Quand le jeton s'affiche, appuie sur Entrée ou Échap si on te le demande : le reste est automatique."
echo
ssh -t "$SERVEUR" '
  umask 077; cd ~/ma-journee
  script -qfc "~/.local/bin/claude setup-token" .claude-setup.log
  clear
  echo "Recherche du jeton et test avec Claude..."
  cd app && ~/ma-journee/venv/bin/python -m majournee.jeton_claude ~/ma-journee/.claude-setup.log'
echo; echo "Terminé. Tu peux fermer cet onglet."
