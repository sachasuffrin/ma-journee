"""Météo de Montréal par Environnement Canada, via Home Assistant."""
from datetime import datetime, timedelta

from .. import ha
from ..config import charger

CONDITIONS = {
    "clear-night": "dégagé", "cloudy": "nuageux", "exceptional": "exceptionnel", "fog": "brouillard",
    "hail": "grêle", "lightning": "orages", "lightning-rainy": "orages et pluie", "partlycloudy": "partiellement nuageux",
    "pouring": "averses fortes", "rainy": "pluie", "snowy": "neige", "snowy-rainy": "pluie et neige",
    "sunny": "ensoleillé", "windy": "venteux", "windy-variant": "venteux et nuageux",
}
CAS = [(3, "bonne"), (6, "moyenne"), (10, "mauvaise"), (99, "très mauvaise")]


def _nombre(e):
    try:
        return round(float(e["state"]))
    except (TypeError, ValueError, KeyError):
        return None


def _arrondi(x):
    return round(x) if isinstance(x, (int, float)) else None


def _prevision(entite, type_):
    rep = ha.service("weather", "get_forecasts", {"entity_id": entite, "type": type_}, reponse=True) or {}
    return (rep.get(entite) or {}).get("forecast", [])


def collecter(maintenant: datetime) -> dict:
    cfg = charger()
    tz = cfg.tz
    entite = cfg.entite("meteo")
    temp = _nombre(ha.etat(cfg.entite("meteo_temperature")))
    hum = _nombre(ha.etat(cfg.entite("meteo_humidite")))
    cas = _nombre(ha.etat(cfg.entite("meteo_cas")))
    cond = ha.etat(entite) or {}
    alertes = ha.etat(cfg.entite("meteo_alertes")) or {}

    jours = _prevision(entite, "daily")
    heures = _prevision(entite, "hourly")
    today, demain = maintenant.date(), maintenant.date() + timedelta(days=1)

    def local(p):
        return datetime.fromisoformat(p["datetime"]).astimezone(tz)

    def jour(d):
        for p in jours:
            if local(p).date() == d and p.get("is_daytime", True):
                return p
        return None

    def nuit(d):
        for p in jours:
            if local(p).date() == d and p.get("is_daytime") is False:
                return p
        return None

    def resume_heures(debut, fin):
        tranche = [p for p in heures if debut <= local(p) < fin]
        if not tranche:
            return None
        return {
            "min": min((round(p["temperature"]) for p in tranche if p.get("temperature") is not None), default=None),
            "max": max((round(p["temperature"]) for p in tranche if p.get("temperature") is not None), default=None),
            "pluie_max_pct": max((p.get("precipitation_probability") or 0) for p in tranche),
            "conditions": sorted({CONDITIONS.get(p.get("condition"), p.get("condition")) for p in tranche}),
        }

    aujourdhui, ce_soir, j_demain = jour(today), nuit(today), jour(demain)
    soir_debut = maintenant.replace(hour=17, minute=0, second=0, microsecond=0)
    matin_demain = datetime.combine(demain, datetime.min.time(), tz).replace(hour=6)
    heures_soir = resume_heures(max(maintenant, soir_debut), soir_debut.replace(hour=23, minute=59))
    heures_jour = resume_heures(maintenant, maintenant.replace(hour=21, minute=0))
    if ce_soir:
        ce_soir = {"min": _arrondi(ce_soir.get("templow", ce_soir.get("temperature"))),
                   "condition": CONDITIONS.get(ce_soir.get("condition")),
                   "pluie_pct": ce_soir.get("precipitation_probability")}
    elif heures_soir:
        # Les prévisions quotidiennes d'Environnement Canada n'ont pas toujours de période « nuit » :
        # la soirée vient alors des prévisions horaires.
        ce_soir = {"min": heures_soir["min"], "condition": heures_soir["conditions"][-1] if heures_soir["conditions"] else None,
                   "pluie_pct": heures_soir["pluie_max_pct"]}
    if aujourdhui is not None and temp is not None:
        # Le maximum annoncé ne couvre parfois que les heures restantes : jamais plus bas que maintenant.
        aujourdhui = dict(aujourdhui)
        if isinstance(aujourdhui.get("temperature"), (int, float)):
            aujourdhui["temperature"] = max(aujourdhui["temperature"], temp)
        elif heures_jour and heures_jour.get("max") is not None:
            heures_jour = {**heures_jour, "max": max(heures_jour["max"], temp)}
    return {
        "actuel": {"temperature": temp, "humidite": hum,
                   "condition": CONDITIONS.get(cond.get("state"), cond.get("state"))},
        "aujourdhui": aujourdhui and {"max": _arrondi(aujourdhui.get("temperature")) if aujourdhui.get("temperature") is not None
                                      else (heures_jour or {}).get("max"),
                                      "condition": CONDITIONS.get(aujourdhui.get("condition")),
                                      "pluie_pct": aujourdhui.get("precipitation_probability")},
        "ce_soir": ce_soir,
        "demain": j_demain and {"max": _arrondi(j_demain.get("temperature")),
                                "condition": CONDITIONS.get(j_demain.get("condition")),
                                "pluie_pct": j_demain.get("precipitation_probability")},
        "heures_jour": heures_jour,
        "heures_soir": heures_soir,
        "matin_demain": resume_heures(matin_demain, matin_demain + timedelta(hours=4)),
        "air_exterieur": cas is not None and {"cote": cas, "qualite": next(q for s, q in CAS if cas <= s)},
        "alertes": int(alertes.get("state") or 0) if str(alertes.get("state", "")).isdigit() else 0,
    }
