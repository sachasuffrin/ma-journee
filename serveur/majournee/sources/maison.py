"""La maison : chambre (ou air extérieur), HomePod, purificateur, absence et heures de réveil."""
import hashlib
from datetime import datetime, time, timedelta

from .. import ha, presence
from ..config import JOURS, charger

ETATS_IMPRESSION_FIN = {"finish": "terminée", "failed": "échouée"}


def _valeur(entite):
    e = ha.etat(entite) if entite else None
    try:
        return round(float(e["state"]))
    except (TypeError, ValueError, KeyError):
        return None


def chambre() -> dict:
    cfg = charger()
    return {
        "temperature": _valeur(cfg.entite("chambre_temperature")),
        "humidite": _valeur(cfg.entite("chambre_humidite")),
        "qualite_air": (ha.etat(cfg.entite("chambre_qualite_air")) or {}).get("state") if cfg.entite("chambre_qualite_air") else None,
    }


def homepod() -> dict | None:
    e = ha.etat(charger().entite("homepod")) or {}
    a = e.get("attributes", {})
    if e.get("state") != "playing" or not a.get("media_title"):
        return None
    image = a.get("entity_picture")
    # La page ne reçoit qu'une clé : l'image passe par /api/pochette (l'adresse Home Assistant contient un jeton).
    cle = hashlib.sha1(image.encode()).hexdigest()[:12] if image else None
    return {"titre": a.get("media_title"), "artiste": a.get("media_artist"), "pochette": cle}


def pochette() -> tuple[bytes, str] | None:
    """L'image de l'album en cours sur le HomePod, téléchargée depuis Home Assistant."""
    e = ha.etat(charger().entite("homepod")) or {}
    image = e.get("attributes", {}).get("entity_picture")
    if not image:
        return None
    return ha.image(image)


def purificateur() -> dict | None:
    e = ha.etat(charger().entite("purificateur"))
    if not e or e.get("state") in ("unavailable", "unknown"):
        return None
    return {"allume": e["state"] == "on", "mode": e.get("attributes", {}).get("preset_mode")}


def heure_reveil(jour) -> time:
    """L'heure de réveil d'un jour : réglage Home Assistant s'il existe (étape 5), sinon reglages.toml."""
    nom = JOURS[jour.weekday()]
    e = ha.etat(f"input_datetime.majournee_reveil_{nom}")
    if e and e.get("state", "").count(":") >= 1:
        h, m = e["state"].split(":")[:2]
        return time(int(h), int(m))
    defaut = "09:00" if jour.weekday() >= 5 else "07:15"     # mêmes valeurs que reglages.exemple.toml
    h, m = charger().reglages.get("reveil", {}).get(nom, defaut).split(":")
    return time(int(h), int(m))


def coucher_du_soir(jour) -> datetime:
    """L'heure de coucher du soir de ce jour : réveil du lendemain − durée de sommeil − 15 min (même calcul que
    sensor.majournee_heure_de_coucher, qui, lui, montre la nuit précédente jusqu'à midi)."""
    cfg = charger()
    demain = jour + timedelta(days=1)
    try:
        sommeil = float((ha.etat("input_number.majournee_duree_sommeil") or {}).get("state"))
    except (TypeError, ValueError):
        sommeil = cfg.reglages.get("sommeil", {}).get("heures", 8)
    return datetime.combine(demain, heure_reveil(demain), cfg.tz) - timedelta(hours=sommeil, minutes=15)


def heure_coucher() -> datetime | None:
    """L'heure de coucher calculée par Home Assistant (sensor.majournee_heure_de_coucher), s'il existe."""
    e = ha.etat("sensor.majournee_heure_de_coucher")
    try:
        return datetime.fromisoformat(e["state"]).astimezone(charger().tz) if e else None
    except (KeyError, ValueError):
        return None


def depart_maison(maintenant: datetime) -> datetime | None:
    """Dernier moment où la personne a quitté la maison dans les 18 dernières heures."""
    cfg = charger()
    entite = presence.CAPTEUR if presence.active() else cfg.entite("personne")
    hist = ha.historique(entite, maintenant - timedelta(hours=18), maintenant)
    depart = None
    for avant, apres in zip(hist, hist[1:]):
        if avant.get("state") in ("home", "on") and apres.get("state") not in ("home", "on"):
            depart = datetime.fromisoformat(apres["last_changed"]).astimezone(cfg.tz)
    return depart


def absence(maintenant: datetime) -> dict | None:
    """Ce qui s'est passé depuis le départ : impression terminée, lumières restées allumées."""
    cfg = charger()
    depart = depart_maison(maintenant)
    if not depart:
        return None
    notables = []
    imp = cfg.entite("imprimante_etat")
    for ligne in ha.journal(depart, maintenant):
        if ligne.get("entity_id") == imp and ligne.get("state") in ETATS_IMPRESSION_FIN:
            notables.append({"quand": ligne["when"], "quoi": f"Impression 3D {ETATS_IMPRESSION_FIN[ligne['state']]}"})
    allumees = []
    for lum in cfg.reglages.get("entites", {}).get("lumieres", []):
        e = ha.etat(lum) or {}
        if e.get("state") == "on" and datetime.fromisoformat(e["last_changed"]).astimezone(cfg.tz) <= depart:
            allumees.append(e.get("attributes", {}).get("friendly_name", lum))
    if allumees:
        notables.append({"quand": depart.isoformat(), "quoi": "Lumière restée allumée : " + ", ".join(allumees)})
    return {"depuis": depart.isoformat(), "evenements": notables}
