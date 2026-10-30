#!/bin/sh
# Demande l'adresse Gmail, le mot de passe d'application Gmail et les adresses iCal secrètes et les enregistre
# dans ~/ma-journee/.env sur le serveur. Toutes les saisies sont masquées (un collage dans le mauvais champ
# ne s'affiche donc jamais). Laisser une réponse vide garde la valeur actuelle.
SERVEUR="${SERVEUR:-sacha@192.168.6.7}"
ESC=$(printf '\033')
TMP=$(mktemp)
trap 'rm -f "$TMP"; stty echo 2>/dev/null; printf "%s[?2004h" "$ESC"' EXIT INT TERM
printf '%s[?2004l' "$ESC"   # pas de « collage encadré » pendant la saisie

lire_masque() {
  stty -echo; read -r valeur; stty echo; echo
  valeur=$(printf '%s' "$valeur" | sed "s/${ESC}\[20[01]~//g" | tr -d '\r\n' | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
}

echo "Toutes les saisies sont masquées. Entrée sans rien taper = garder la valeur actuelle."

printf 'Adresse Gmail : '; lire_masque
if [ -n "$valeur" ]; then
  case "$valeur" in
    *@*.*) printf 'GMAIL_ADRESSE=%s\n' "$valeur" >> "$TMP"; echo "  → adresse notée : $valeur" ;;
    *) echo "  → ce n'est pas une adresse courriel, ignoré (rien n'est affiché ni enregistré)." ;;
  esac
fi

printf "Mot de passe d'application Gmail (16 lettres) : "; lire_masque
valeur=$(printf '%s' "$valeur" | tr -d ' ')
if [ -n "$valeur" ]; then
  if printf '%s' "$valeur" | grep -Eq '^[a-z]{16}$'; then
    printf 'GMAIL_MOT_DE_PASSE_APPLI=%s\n' "$valeur" >> "$TMP"; echo "  → noté (16 lettres)"
  else
    echo "  → pas un mot de passe d'application (16 lettres, myaccount.google.com/apppasswords) : ignoré."
  fi
fi

for cle in ICAL_URL ICAL_ANNIVERSAIRES_URL; do
  [ "$cle" = ICAL_URL ] && printf 'Adresse secrète iCal de ton agenda principal : ' || printf "Adresse iCal de l'agenda Anniversaires (facultatif) : "
  lire_masque
  case "$valeur" in
    https://*.ics) printf '%s=%s\n' "$cle" "$valeur" >> "$TMP"; echo "  → noté" ;;
    "") ;;
    *) echo "  → ce n'est pas une adresse iCal (https://….ics) : ignoré." ;;
  esac
done

if [ ! -s "$TMP" ]; then echo "Rien de nouveau à enregistrer."; exit 0; fi
ssh "$SERVEUR" '
  set -e; cd ~/ma-journee; umask 077
  nouveau=$(cat)
  cles=$(printf "%s\n" "$nouveau" | cut -d= -f1 | paste -sd"|" -)
  { [ -f .env ] && grep -vE "^($cles)=" .env || true; printf "%s\n" "$nouveau"; } > .env.tmp
  mv .env.tmp .env; chmod 600 .env
  echo "Enregistré dans ~/ma-journee/.env sur le serveur."
  cd app && ~/ma-journee/venv/bin/python -m majournee.verifier' < "$TMP"
