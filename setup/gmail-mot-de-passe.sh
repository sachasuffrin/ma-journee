#!/bin/sh
# Une seule question : le mot de passe d'application Gmail (16 lettres). Saisie masquée, 3 essais.
# Enregistre dans ~/ma-journee/.env sur le serveur puis vérifie la connexion à Gmail (lecture seule).
SERVEUR="${SERVEUR:-sacha@192.168.6.7}"
ESC=$(printf '\033')
trap 'stty echo 2>/dev/null; printf "%s[?2004h" "$ESC"' EXIT INT TERM
printf '%s[?2004l' "$ESC"
clear
echo "=== Mot de passe d'application Gmail ==="
echo "Colle MAINTENANT les 16 lettres créées sur myaccount.google.com/apppasswords, puis Entrée."
echo "(Rien ne s'affiche pendant la saisie, c'est normal.)"
for essai in 1 2 3; do
  printf '\nMot de passe d application : '
  stty -echo; read -r mdp; stty echo; echo
  mdp=$(printf '%s' "$mdp" | sed "s/${ESC}\[20[01]~//g" | tr -d ' \r\n')
  if printf '%s' "$mdp" | grep -Eq '^[a-z]{16}$'; then
    printf 'GMAIL_MOT_DE_PASSE_APPLI=%s\n' "$mdp" | ssh "$SERVEUR" '
      set -e; cd ~/ma-journee; umask 077
      ligne=$(cat)
      { grep -v "^GMAIL_MOT_DE_PASSE_APPLI=" .env || true; printf "%s\n" "$ligne"; } > .env.tmp
      mv .env.tmp .env; chmod 600 .env
      echo "Enregistré sur le serveur. Vérification :"
      cd app && ~/ma-journee/venv/bin/python -m majournee.verifier'
    unset mdp
    echo; echo "Terminé. Tu peux fermer cet onglet."
    exit 0
  fi
  echo "Ce n'est pas 16 lettres : rien n'a été enregistré. Essai $essai sur 3."
done
unset mdp
echo "Abandon : rien n'a été enregistré."
