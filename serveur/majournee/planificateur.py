"""Décide quand Claude écrit les textes de Ma journée. Lire les données ne coûte rien : seul l'appel à Claude compte.

Claude ne travaille que lorsque Sacha est à la maison, entre l'heure de réveil et l'heure de coucher :
- le matin : une première génération 30 min avant le réveil (écran A puis B) ;
- l'écran affiché suit l'heure : B (matin) avant 16 h 30, C (soir) ensuite ;
- toutes les 10 min, pour l'écran du moment :
    * pas encore de texte aujourd'hui pour cet écran → génération ;
    * retour à la maison et texte de plus d'une heure → génération ;
    * une information pertinente a changé (signature des données) → la lettre est réécrite, Claude garde ses
      modules sauf urgence ;
    * 2 h depuis la dernière demande de rotation → Claude rafraîchit l'écran avec un autre module (s'il garde les
      mêmes, la prochaine demande attend encore 2 h).
- au moins 20 min entre deux générations, 16 par jour au plus (comptées dans le journal des générations, donc aussi
  après un redémarrage) ; en cas d'échec, nouvel essai 15 min plus tard.

Mode test (section [test] de reglages.toml, actif = true seulement pendant un test) : le planificateur se met en
pause, max_par_jour du test remplace le budget (0 = illimité), et POST /api/generer attend la fin de la génération
précédente plus delai_generations_s avant d'en accepter une autre. Les constantes ci-dessous ne changent pas.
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
RETOUR_SI_PLUS_VIEUX = timedelta(hours=1)
_en_cours: set = set()
_etat = {"dernier_suivi": None, "dernier_echec": None, "present": None, "fin_derniere": None}


def _test() -> dict | None:
    """La section [test] si elle est active, sinon None."""
    t = charger().reglages.get("test") or {}
    return t if t.get("actif") is True else None


def attente_test() -> str | None:
    """Mode test : une génération à la fois, et delai_generations_s entre la fin de l'une et le début de la suivante."""
    t = _test()
    if not t:
        return None
    if _en_cours:
        return "mode test : une génération est déjà en cours"
    fin, delai = _etat["fin_derniere"], t.get("delai_generations_s", 5)
    if fin:
        reste = delai - (time.monotonic() - fin)
        if reste > 0:
            return f"mode test : attendre encore {reste:.0f} s"
    return None


def genere_le(mode: str) -> datetime | None:
    r = generation.lire(mode)
    return datetime.fromisoformat(r["genere_a"]) if r and r.get("genere_a") else None


def mode_du_moment(maintenant: datetime | None = None) -> str:
    """B (matin) avant l'heure du soir réglée (16 h 30), C (soir) ensuite."""
    cfg = charger()
    maintenant = maintenant or datetime.now(cfg.tz)
    h, m = (int(x) for x in cfg.reglages.get("generation", {}).get("soir", "16:30").split(":"))
    return "soir" if (maintenant.hour, maintenant.minute) >= (h, m) else "matin"


def lancer(mode: str, raison: str, actuels: list | None = None, varier: bool = False,
           donnees: dict | None = None) -> bool:
    """Lance une génération en arrière-plan ; False si une est déjà en cours pour ce mode.
    donnees : la collecte déjà faite (évite de tout relire une deuxième fois)."""
    if mode in _en_cours:
        return False
    _en_cours.add(mode)

    def tache():
        try:
            log.info("génération %s (%s)", mode, raison)
            r = generation.generer(mode, donnees or collecter(mode), actuels, varier)
            if not r.get("ok"):
                _etat["dernier_echec"] = datetime.now(charger().tz)
        finally:
            _etat["fin_derniere"] = time.monotonic()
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
    """Générations du jour comptées dans le journal : le compte survit à un redémarrage du service."""
    t = _test()
    maximum = t.get("max_par_jour", 0) if t else charger().reglages.get("generation", {}).get("max_par_jour", 16)
    return maximum == 0 and t is not None or generation.nombre_du_jour(maintenant.date()) < maximum


def _premiere_du_matin(maintenant: datetime) -> bool:
    """La toute première génération du matin n'attend pas le prochain tour de 10 min (le matin seulement)."""
    if mode_du_moment(maintenant) != "matin":
        return False
    r = generation.lire("matin")
    return not r or r.get("genere_a", "")[:10] != maintenant.date().isoformat()


def _tour():
    t = _test()
    if t and t.get("planificateur_pause", True):
        return                      # mode test : rien de généré tout seul, pour ne pas écraser les essais
    cfg = charger()
    maintenant = datetime.now(cfg.tz)
    if _etat["dernier_suivi"] and maintenant - _etat["dernier_suivi"] < SUIVI_TOUTES and not _premiere_du_matin(maintenant):
        return
    _etat["dernier_suivi"] = maintenant

    present = _a_la_maison()
    retour = present and _etat["present"] is False      # vu absent au tour précédent, présent maintenant
    _etat["present"] = present

    debut, coucher = fenetre_active(maintenant)
    if not (debut <= maintenant < coucher) or not present:
        return                      # la nuit ou hors de la maison : Claude ne travaille pas
    if _etat["dernier_echec"] and maintenant - _etat["dernier_echec"] < APRES_ECHEC:
        return
    if not _budget(maintenant):
        return

    mode = mode_du_moment(maintenant)
    r = generation.lire(mode)
    if not r or not r.get("ok") or r.get("genere_a", "")[:10] != maintenant.date().isoformat():
        lancer(mode, "premier texte du jour pour cet écran")
        return
    age = maintenant - datetime.fromisoformat(r["genere_a"])
    if age < ENTRE_GENERATIONS:
        return
    actuels = [m["id"] for m in r.get("modules") or []]
    if retour and age >= RETOUR_SI_PLUS_VIEUX:
        lancer(mode, "retour à la maison", actuels)
        return
    choisis = datetime.fromisoformat(r.get("modules_choisis_a") or r["genere_a"])
    varier = maintenant - choisis >= MODULES_FIGES
    donnees = collecter(mode)
    nouveau = generation.signature(donnees) != r.get("signature")
    if not nouveau and not varier:
        return                      # rien de nouveau : on ne dérange pas Claude
    lancer(mode, "nouvelle information" if nouveau else "rafraîchissement 2 h", actuels, varier, donnees)


def demarrer():
    def boucle():
        while True:
            try:
                _tour()
            except Exception as e:  # le minuteur ne doit jamais s'arrêter
                log.warning("planificateur : %s", type(e).__name__)
            time.sleep(30)

    threading.Thread(target=boucle, daemon=True, name="planificateur").start()
