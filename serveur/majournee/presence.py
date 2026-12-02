"""Présence par le Wi-Fi : l'iPhone est-il sur le réseau de la maison ?

Home Assistant n'est joignable que sur le réseau local : hors de la maison, l'iPhone ne peut pas lui signaler son
départ. Le serveur regarde donc lui-même, toutes les 10 min, si l'iPhone répond sur le réseau (ping, ou à défaut une
réponse ARP : un iPhone verrouillé ignore souvent le ping mais répond toujours à l'ARP). Avant de conclure à une
absence, il réessaie quelques fois en quelques secondes (un iPhone endormi peut manquer une réponse).
Le résultat est écrit dans Home Assistant (binary_sensor.majournee_presence) seulement quand il diffère de ce que
Home Assistant affiche, et sert au planificateur pour ne faire travailler Claude qu'à la maison.

Réglages (reglages.toml) :  [presence]  ip_iphone = "192.168.x.y"   verifier_toutes_min = 10
Sans ip_iphone, rien ne change : la personne Home Assistant reste la référence.
"""
import logging
import subprocess
import threading
import time

from . import ha
from .config import charger

log = logging.getLogger("majournee.presence")
CAPTEUR = "binary_sensor.majournee_presence"
ARP_VIVANT = ("REACHABLE", "DELAY", "PROBE")
ESSAIS, ENTRE_ESSAIS = 4, 5

_present = True     # au démarrage, on suppose présent : un redémarrage ne doit pas éteindre la télé


def _reglages() -> dict:
    return charger().reglages.get("presence", {})


def active() -> bool:
    return bool(_reglages().get("ip_iphone"))


def _repond_une_fois(ip: str) -> bool:
    if subprocess.run(["ping", "-c", "1", "-W", "2", ip], capture_output=True).returncode == 0:
        return True
    voisin = subprocess.run(["ip", "neigh", "show", ip], capture_output=True, text=True).stdout
    return any(etat in voisin for etat in ARP_VIVANT)


def _repond(ip: str) -> bool:
    for essai in range(ESSAIS):
        if _repond_une_fois(ip):
            return True
        if essai < ESSAIS - 1:
            time.sleep(ENTRE_ESSAIS)
    return False


def a_la_maison() -> bool:
    return _present


def _boucle():
    global _present
    while True:
        try:
            if active():
                _present = _repond(_reglages()["ip_iphone"])
                etat = "on" if _present else "off"
                if (ha.etat(CAPTEUR) or {}).get("state") != etat:
                    ha._requete("POST", f"/api/states/{CAPTEUR}", json={"state": etat, "attributes": {
                        "friendly_name": "Sacha à la maison (Wi-Fi)", "device_class": "presence"}})
        except Exception as e:  # la surveillance ne doit jamais s'arrêter
            log.warning("présence : %s", type(e).__name__)
        time.sleep(float(_reglages().get("verifier_toutes_min", 10)) * 60)


def demarrer():
    threading.Thread(target=_boucle, daemon=True, name="presence").start()
