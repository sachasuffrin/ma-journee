"""Heure de départ pour le premier rendez-vous qui a un lieu, par l'action Waze de Home Assistant.

Le point de départ est la position de zone.home : l'adresse n'est jamais écrite nulle part.
"""
import re
from datetime import datetime, timedelta

from .. import ha
from ..config import charger

# Lieux qui ne demandent pas de trajet (réunion en ligne, chez soi).
EN_LIGNE = ("http://", "https://", "zoom", "meet.google", "teams", "maison", "domicile", "en ligne")
# Un numéro de local (« B-415 », « A-416.1 », « L-1710 ») ou un sigle de cours (« MTH1101 », « INF1005C »).
LOCAL = re.compile(r"^\s*(local\s*)?[A-Z]{1,2}-?\d{3,4}(\.\d+)?\s*$", re.I)
SIGLE = re.compile(r"\b[A-Z]{3,4}\d{4}[A-Z]?\b")


def lieu_de(e: dict) -> str | None:
    """Le lieu où se rendre pour cet événement, ou None s'il n'y a pas de trajet."""
    lieu = (e.get("lieu") or "").strip()
    if any(m in lieu.lower() for m in EN_LIGNE):
        return None
    habituel = charger().reglages.get("trajet", {}).get("lieu_habituel")
    if habituel and (LOCAL.match(lieu) or (not lieu and SIGLE.search(e.get("titre", "")))):
        return habituel
    return lieu or None


def premier_avec_lieu(evenements: list[dict], apres: datetime) -> dict | None:
    for e in evenements:
        lieu = lieu_de(e)
        if e["journee_entiere"] or not lieu:
            continue
        if datetime.fromisoformat(e["debut"]) > apres:
            return {**e, "lieu": lieu}
    return None


def calculer(evenement: dict) -> dict:
    cfg = charger()
    zone = (ha.etat("zone.home") or {}).get("attributes", {})
    if "latitude" not in zone:
        raise ha.ErreurHA("position de zone.home inconnue")
    rep = ha.service("waze_travel_time", "get_travel_times", {
        "origin": f"{zone['latitude']},{zone['longitude']}",
        "destination": evenement["lieu"],
        "region": cfg.reglages.get("trajet", {}).get("region", "na"),
    }, reponse=True) or {}
    routes = rep.get("routes") or []
    if not routes:
        return {"evenement": evenement["titre"], "lieu": evenement["lieu"], "duree_min": None}
    reglage = cfg.reglages.get("trajet", {})
    mode = reglage.get("mode", "voiture")
    if mode == "voiture":
        meilleure = min(routes, key=lambda r: r.get("duration") or 1e9)
        duree = round(meilleure["duration"])
    else:
        # Waze ne calcule que des trajets en voiture : on garde la distance la plus courte et une vitesse moyenne.
        meilleure = min(routes, key=lambda r: r.get("distance") or 1e9)
        vitesse = reglage.get("vitesse_kmh", 5 if mode == "pied" else 15)
        duree = round(meilleure["distance"] / vitesse * 60)
    marge = reglage.get("marge_depart_min", 10)
    debut = datetime.fromisoformat(evenement["debut"])
    depart = debut - timedelta(minutes=duree + marge)
    depart = depart.replace(minute=depart.minute - depart.minute % 5, second=0)
    return {
        "evenement": evenement["titre"], "lieu": evenement["lieu"], "debut": evenement["debut"],
        "duree_min": duree, "distance_km": round(meilleure.get("distance") or 0, 1), "mode": mode,
        "partir_a": depart.isoformat(), "marge_min": marge,
    }
