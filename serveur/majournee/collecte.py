"""Rassemble toutes les données d'un mode (matin ou soir) en un seul dict.

Chaque source est isolée : si l'une échoue, son champ vaut None et l'erreur va dans "erreurs".
Utilisation en test : python -m majournee.collecte matin
"""
import json
import logging
import sys
from datetime import datetime, timedelta

from .config import charger
from . import muse
from .sources import agenda, calendrier, courriels, maison, meteo, trajet

log = logging.getLogger("majournee")


def _essayer(erreurs: dict, nom: str, fn, *args):
    try:
        return fn(*args)
    except Exception as e:  # une source en panne ne doit jamais casser l'écran
        message = str(e) if e.__class__.__module__.startswith("majournee") else type(e).__name__
        erreurs[nom] = message
        log.warning("source %s : %s", nom, message)
        return None


def collecter(mode: str, maintenant: datetime | None = None) -> dict:
    cfg = charger()
    maintenant = maintenant or datetime.now(cfg.tz)
    erreurs: dict = {}
    demain = maintenant.date() + timedelta(days=1)

    ag = _essayer(erreurs, "agenda", agenda.collecter, maintenant) or {}
    evs_auj, evs_dem = ag.get("aujourdhui", []), ag.get("demain", [])
    a_venir = [e for e in evs_auj if not e["journee_entiere"] and datetime.fromisoformat(e["fin"]) > maintenant]

    reveil_demain = _essayer(erreurs, "reveil", maison.heure_reveil, demain)
    donnees = {
        "mode": mode,
        "maintenant": maintenant.isoformat(),
        "prenom": cfg.reglages.get("prenom", ""),
        "meteo": _essayer(erreurs, "meteo", meteo.collecter, maintenant),
        "agenda": {"aujourdhui": evs_auj, "a_venir": a_venir, "demain": evs_dem,
                   "en_cours": [e for e in a_venir if datetime.fromisoformat(e["debut"]) <= maintenant],
                   "prochain": a_venir[0] if a_venir else None},
        "anniversaires": ag.get("anniversaires", []),
        "courriels": _essayer(erreurs, "courriels", courriels.collecter, maintenant),
        "collectes": {"aujourdhui": calendrier.collectes(maintenant.date()), "demain": calendrier.collectes(demain)},
        "dates_speciales": _essayer(erreurs, "dates", calendrier.dates_speciales, maintenant) or [],
        "maison": {
            "chambre": _essayer(erreurs, "chambre", maison.chambre),
            "homepod": _essayer(erreurs, "homepod", maison.homepod),
            "purificateur": _essayer(erreurs, "purificateur", maison.purificateur),
        },
        "reveil": {
            "aujourdhui": (r := _essayer(erreurs, "reveil", maison.heure_reveil, maintenant.date())) and r.strftime("%H:%M"),
            "demain": reveil_demain and reveil_demain.strftime("%H:%M"),
        },
    }
    if mode == "matin":
        cible = trajet.premier_avec_lieu(evs_auj, maintenant)
        donnees["depart"] = cible and _essayer(erreurs, "trajet", trajet.calculer, cible)
    else:
        donnees["absence"] = _essayer(erreurs, "absence", maison.absence, maintenant)
        cible = trajet.premier_avec_lieu(evs_dem, datetime.combine(demain, datetime.min.time(), cfg.tz))
        donnees["depart_demain"] = cible and _essayer(erreurs, "trajet", trajet.calculer, cible)
        coucher_ha = _essayer(erreurs, "coucher", maison.heure_coucher)
        if coucher_ha:
            donnees["coucher_conseille"] = coucher_ha.isoformat()
        elif reveil_demain:   # secours si le capteur Home Assistant n'existe pas
            s = cfg.reglages.get("sommeil", {})
            reveil = datetime.combine(demain, reveil_demain, cfg.tz)
            coucher = reveil - timedelta(hours=s.get("heures", 8), minutes=s.get("marge_avant_reveil_min", 15))
            donnees["coucher_conseille"] = coucher.replace(minute=coucher.minute - coucher.minute % 5).isoformat()
    # Modules de Muse (fichiers d'état) : servis à la page tels quels ; Claude ne les reçoit pas.
    donnees["muse"] = _essayer(erreurs, "muse", muse.lire_tout, maintenant.date()) or {m: None for m in muse.IDS}
    donnees["erreurs"] = erreurs
    return donnees


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    print(json.dumps(collecter(sys.argv[1] if len(sys.argv) > 1 else "matin"), ensure_ascii=False, indent=2))
