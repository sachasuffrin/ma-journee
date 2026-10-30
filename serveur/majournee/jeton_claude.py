"""Retrouve le jeton de `claude setup-token` dans l'enregistrement de l'écran, sans copier-coller.

Le jeton est long et l'écran le coupe sur plusieurs lignes. On recolle les morceaux, on essaie chaque
découpage possible avec Claude, on garde celui qui fonctionne, puis on efface l'enregistrement.
Le jeton n'est jamais affiché.

Utilisation : python -m majournee.jeton_claude ~/ma-journee/.claude-setup.log
"""
import os
import re
import sys
from pathlib import Path

from .config import RACINE
from .generation import appeler_claude

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b[()][A-Za-z0-9]|\x1b[=>]")
CAR = re.compile(r"[A-Za-z0-9_-]")


def candidats(texte: str) -> list[str]:
    texte = ANSI.sub("", texte).replace("\r", "")
    sortie = []
    for m in re.finditer(r"sk-ant-oat01-", texte):
        morceau, i, coupures = "", m.start(), []
        while i < len(texte):
            c = texte[i]
            if CAR.match(c):
                morceau += c
            elif c == "\n":
                coupures.append(len(morceau))   # fin de ligne : le jeton peut continuer sur la suivante
                while i + 1 < len(texte) and texte[i + 1] == " ":
                    i += 1
                if i + 1 < len(texte) and texte[i + 1] == "\n":
                    break                        # ligne vide : le jeton est fini
            else:
                break
            i += 1
        # Du plus long au plus court : le jeton entier, ou s'arrêtant à une fin de ligne.
        for n in sorted({len(morceau), *coupures}, reverse=True):
            if n >= 40 and morceau[:n] not in sortie:
                sortie.append(morceau[:n])
    return sortie


def enregistrer(jeton: str):
    env = RACINE / ".env"
    lignes = [l for l in (env.read_text().splitlines() if env.exists() else []) if not l.startswith("CLAUDE_CODE_OAUTH_TOKEN=")]
    lignes.append(f"CLAUDE_CODE_OAUTH_TOKEN={jeton}")
    tmp = RACINE / ".env.tmp"
    old = os.umask(0o077)
    try:
        tmp.write_text("\n".join(lignes) + "\n")
    finally:
        os.umask(old)
    tmp.replace(env)
    env.chmod(0o600)


def main(chemin: str) -> int:
    log = Path(chemin)
    try:
        essais = candidats(log.read_text(errors="replace"))
    finally:
        if log.exists():
            log.write_bytes(b"\0" * log.stat().st_size)   # on écrase puis on efface l'enregistrement
            log.unlink()
    if not essais:
        print("Aucun jeton trouvé à l'écran : l'autorisation n'a peut-être pas abouti. Relance le script.")
        return 1
    for i, jeton in enumerate(essais, start=1):
        try:
            r = appeler_claude("Réponds uniquement par le mot : OK", None, jeton=jeton)
        except RuntimeError:
            continue
        if "OK" in str(r).upper():
            enregistrer(jeton)
            print(f"Jeton retrouvé ({len(jeton)} caractères, essai {i}/{len(essais)}), enregistré sur le serveur.")
            print("  Claude : OK")
            return 0
    print(f"Aucun des {len(essais)} découpages n'est accepté par Claude : rien n'a été enregistré. Relance le script.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
