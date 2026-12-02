"""Décide quand Claude écrit les textes de Ma journée. Lire les données ne coûte rien : seul l'appel à Claude compte.

Claude ne travaille que lorsque Sacha est à la maison, entre l'heure de réveil et l'heure de coucher :
- le matin : une première génération 30 min avant le réveil (écran A puis B) ;
- l'écran affiché suit l'heure : B (matin) avant 16 h 30, C (soir) ensuite ;
- toutes les 10 min, pour l'écran du moment :
    * pas encore de texte aujourd'hui pour cet écran → génération ;
    * une information pertinente a changé (signature des données) → la lettre est réécrite, Claude garde ses
      modules sauf urgence ;
    * modules inchangés depuis 2 h → Claude rafraîchit l'écran avec un autre module.
- au moins 20 min entre deux générations, 16 par jour au plus ; en cas d'échec, nouvel essai 15 min plus tard.
"""
import logging
import threading
import time
from datetime import datetime, timedelta

from . import generation, ha, presence
from .collecte import collecter
from .config import charger
from .sources import maison

log = logging.getLogger("majournee.planificateur")
SUIVI_TOUTES = timedelta(minutes=10)
ENTRE_GENERATIONS = timedelta(minutes=20)
APRES_ECHEC = timedelta(minutes=15)
MODULES_FIGES = timedelta(hours=2)
_en_cours: set = set()
_etat = {"dernier_suivi": None, "jour": None, "nombre": 0, "dernier_echec": None}


def genere_le(mode: str) -> datetime | None:
    r = generation.lire(mode)
    return datetime.fromisoformat(r["genere_a"]) if r and r.get("genere_a") else None


def mode_du_moment(maintenant: datetime | None = None) -> str:
    """B (matin) avant l'heure du soir réglée (16 h 30), C (soir) ensuite."""
    cfg = charger()
    maintenant = maintenant or datetime.now(cfg.tz)
    h, m = (int(x) for x in cfg.reglages.get("generation", {}).get("soir", "16:30").split(":"))
    return "soir" if (maintenant.hour, maintenant.minute) >= (h, m) else "matin"


def lancer(mode: str, raison: str, actuels: list | None = None, varier: bool = False) -> bool:
    """Lance une génération en arrière-plan ; False si une est déjà en cours pour ce mode."""
    if mode in _en_cours:
        return False
    _en_cours.add(mode)

    def tache():
        try:
            log.info("génération %s (%s)", mode, raison)
            r = generation.generer(mode, collecter(mode), actuels, varier)
            if not r.get("ok"):
                _etat["dernier_echec"] = datetime.now(charger().tz)
        finally:
            _en_cours.discard(mode)

    threading.Thread(target=tache, daemon=True, name=f"generation-{mode}").start()
    return True


def fenetre_active(maintenant: datetime) -> tuple[datetime, datetime]:
    """De 30 min avant le réveil du jour jusqu'au coucher de ce soir."""
    cfg = charger()
    reveil = datetime.combine(maintenant.date(), maison.heure_reveil(maintenant.date()), cfg.tz)
    avance = timedelta(minutes=cfg.reglages.get("generation", {}).get("avance_matin_min", 30))
    return reveil - avance, maison.coucher_du_soir(maintenant.date())


def _a_la_maison() -> bool:
    """Par le Wi-Fi si l'adresse de l'iPhone est réglée (voir presence.py), sinon par la personne Home Assistant."""
    if presence.active():
        return presence.a_la_maison()
    return (ha.etat(charger().entite("personne")) or {}).get("state") == "home"


def _budget(maintenant: datetime) -> bool:
    if _etat["jour"] != maintenant.date():
        _etat.update(jour=maintenant.date(), nombre=0)
    return _etat["nombre"] < charger().reglages.get("generation", {}).get("max_par_jour", 16)


def _premiere_du_matin(maintenant: datetime) -> bool:
    """La toute première génération du matin n'attend pas le prochain tour de 10 min."""
    r = generation.lire("matin")
    return not r or r.get("genere_a", "")[:10] != maintenant.date().isoformat()


def _tour():
    cfg = charger()
    maintenant = datetime.now(cfg.tz)
    if _etat["dernier_suivi"] and maintenant - _etat["dernier_suivi"] < SUIVI_TOUTES and not _premiere_du_matin(maintenant):
        return
    _etat["dernier_suivi"] = maintenant

    debut, coucher = fenetre_active(maintenant)
    if not (debut <= maintenant < coucher) or not _a_la_maison():
        return                      # la nuit ou hors de la maison : Claude ne travaille pas
    if _etat["dernier_echec"] and maintenant - _etat["dernier_echec"] < APRES_ECHEC:
        return
    if not _budget(maintenant):
        return

    mode = mode_du_moment(maintenant)
    r = generation.lire(mode)
    if not r or not r.get("ok") or r.get("genere_a", "")[:10] != maintenant.date().isoformat():
        _etat["nombre"] += 1
        lancer(mode, "premier texte du jour pour cet écran")
        return
    if maintenant - datetime.fromisoformat(r["genere_a"]) < ENTRE_GENERATIONS:
        return
    choisis = datetime.fromisoformat(r.get("modules_choisis_a") or r["genere_a"])
    varier = maintenant - choisis >= MODULES_FIGES
    nouveau = generation.signature(collecter(mode)) != r.get("signature")
    if not nouveau and not varier:
        return                      # rien de nouveau : on ne dérange pas Claude
    _etat["nombre"] += 1
    lancer(mode, "nouvelle information" if nouveau else "rafraîchissement 2 h",
           [m["id"] for m in r.get("modules") or []], varier)


def demarrer():
    def boucle():
        while True:
            try:
                _tour()
            except Exception as e:  # le minuteur ne doit jamais s'arrêter
                log.warning("planificateur : %s", type(e).__name__)
            time.sleep(30)

    threading.Thread(target=boucle, daemon=True, name="planificateur").start()
