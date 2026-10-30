"""Trouve les secteurs de collecte de la maison dans les fichiers Info-collectes de la Ville de Montréal.

La position vient de zone.home dans Home Assistant et n'est jamais affichée.
Utilisation : python -m majournee.secteurs ~/ma-journee/donnees/*.json
"""
import json
import re
import sys

from . import ha
from .config import JOURS


def _dans_anneau(x, y, anneau) -> bool:
    dedans = False
    for (x1, y1), (x2, y2) in zip(anneau, anneau[1:] + anneau[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            dedans = not dedans
    return dedans


def _dans(x, y, geometrie) -> bool:
    polygones = [geometrie["coordinates"]] if geometrie["type"] == "Polygon" else geometrie["coordinates"]
    for poly in polygones:
        if _dans_anneau(x, y, [tuple(p[:2]) for p in poly[0]]) and not any(
                _dans_anneau(x, y, [tuple(p[:2]) for p in trou]) for trou in poly[1:]):
            return True
    return False


def jours_dans(message: str) -> list[str]:
    texte = (message or "").lower()
    return [j for j in JOURS if re.search(rf"\b{j}s?\b", texte)]


def trouver(fichiers: list[str]) -> list[dict]:
    zone = (ha.etat("zone.home") or {}).get("attributes", {})
    x, y = zone["longitude"], zone["latitude"]
    trouves = []
    for f in fichiers:
        g = json.load(open(f))
        for feat in g["features"]:
            if _dans(x, y, feat["geometry"]):
                p = feat["properties"]
                trouves.append({"type": p.get("TYPE_DECHET"), "secteur": p.get("SECTEUR"),
                                "jours": jours_dans(p.get("MESSAGE_FR")),
                                "message": re.sub(r"\s+", " ", p.get("MESSAGE_FR") or "").strip(),
                                "exception": None if p.get("EXCEPTION_FR") in (None, "None") else
                                re.sub(r"\s+", " ", p["EXCEPTION_FR"]).strip()})
    return trouves


if __name__ == "__main__":
    print(json.dumps(trouver(sys.argv[1:]), ensure_ascii=False, indent=2))
