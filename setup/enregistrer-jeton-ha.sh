#!/bin/sh
# Demande le jeton Home Assistant sans l'afficher et l'enregistre dans ~/ma-journee/.env sur le serveur.
# Le jeton ne passe jamais par la ligne de commande ni par l'historique.
SERVEUR="${SERVEUR:-sacha@192.168.6.7}"
HA_URL="${HA_URL:-http://192.168.4.81}"
ESC=$(printf '\033')
# Le Terminal entoure un collage de ESC[200~ ... ESC[201~ (collage encadré) : on le coupe pendant la saisie.
printf '%s[?2004l' "$ESC"
printf 'Colle le jeton Home Assistant puis Entrée (rien ne s affiche) : '
stty -echo
read -r JETON
stty echo
printf '%s[?2004h' "$ESC"
echo
# Au cas où, on retire les marqueurs de collage puis tout ce qui n'est pas un caractère de jeton (JWT base64url).
JETON=$(printf '%s' "$JETON" | sed "s/${ESC}\[20[01]~//g" | tr -cd 'A-Za-z0-9._-')
# Un jeton Home Assistant commence toujours par cet en-tête : tout ce qui le précède est un reste du collage.
ENTETE=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9
case "$JETON" in *"$ENTETE"*) JETON="$ENTETE${JETON#*"$ENTETE"}" ;; esac
case "$JETON" in
  *.*.*) ;;
  *) echo "Ce texte ne ressemble pas à un jeton Home Assistant, rien n'a été enregistré."; exit 1 ;;
esac
printf 'HA_URL=%s\nHA_TOKEN=%s\n' "$HA_URL" "$JETON" | ssh "$SERVEUR" '
  mkdir -p ~/ma-journee && umask 077 &&
  if [ -f ~/ma-journee/.env ]; then grep -vE "^(HA_URL|HA_TOKEN)=" ~/ma-journee/.env > ~/ma-journee/.env.tmp || true; else : > ~/ma-journee/.env.tmp; fi &&
  cat >> ~/ma-journee/.env.tmp && mv ~/ma-journee/.env.tmp ~/ma-journee/.env && chmod 600 ~/ma-journee/.env &&
  echo "Enregistré dans ~/ma-journee/.env sur le serveur." &&
  . ~/ma-journee/.env &&
  code=$(curl -s -o /dev/null -m 10 -w "%{http_code}" -H "Authorization: Bearer $HA_TOKEN" "$HA_URL/api/") &&
  if [ "$code" = 200 ]; then echo "Home Assistant accepte le jeton."; else echo "Home Assistant refuse le jeton (code $code)."; fi'
unset JETON
