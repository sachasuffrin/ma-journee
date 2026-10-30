"""Collectes (jours configurés à la main), jours fériés du Québec, changements d'heure et fêtes."""
from datetime import date, datetime, timedelta

import holidays

from ..config import JOURS, charger

NOMS_COLLECTES = {"recyclage": "Recyclage", "ordures": "Ordures", "residus_alimentaires": "Résidus alimentaires"}


def _nieme_dimanche(annee, mois, n):
    d = date(annee, mois, 1)
    d += timedelta(days=(6 - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _fetes(annee: int) -> dict:
    return {
        date(annee, 2, 14): "Saint-Valentin",
        _nieme_dimanche(annee, 5, 2): "Fête des mères",
        _nieme_dimanche(annee, 6, 3): "Fête des pères",
        date(annee, 10, 31): "Halloween",
        date(annee, 12, 24): "Veille de Noël",
        date(annee, 12, 31): "Veille du jour de l'An",
    }


def collectes(jour: date) -> list[str]:
    reglage = charger().reglages.get("collectes", {})
    trouvees = []
    for cle, nom in NOMS_COLLECTES.items():
        jours = [j.lower() for j in reglage.get(cle, [])]
        if JOURS[jour.weekday()] not in jours:
            continue
        ref = reglage.get(f"{cle}_reference")
        if ref and ((jour - date.fromisoformat(ref)).days // 7) % 2:
            continue
        trouvees.append(nom)
    return trouvees


def dates_speciales(maintenant: datetime, jours: int = 14) -> list[dict]:
    cfg = charger()
    tz, debut = cfg.tz, maintenant.date()
    fin = debut + timedelta(days=jours)
    feries = holidays.Canada(subdiv="QC", years={debut.year, fin.year}, language="fr")
    sortie = []
    for d in (debut + timedelta(days=i) for i in range(jours + 1)):
        if d in feries:
            sortie.append({"date": d.isoformat(), "quoi": feries[d], "type": "férié"})
        fete = _fetes(d.year).get(d)
        if fete:
            sortie.append({"date": d.isoformat(), "quoi": fete, "type": "fête"})
        # Changement d'heure : le décalage UTC à midi diffère de celui de la veille.
        midi = datetime.combine(d, datetime.min.time(), tz).replace(hour=12)
        if midi.utcoffset() != (midi - timedelta(days=1)).utcoffset():
            plus = midi.utcoffset() > (midi - timedelta(days=1)).utcoffset()
            sortie.append({"date": d.isoformat(), "type": "heure",
                           "quoi": "Passage à l'heure d'été (on avance d'une heure)" if plus
                           else "Retour à l'heure normale (on recule d'une heure)"})
    for s in sortie:
        s["dans_jours"] = (date.fromisoformat(s["date"]) - debut).days
    return sorted(sortie, key=lambda s: s["date"])
