"""Vérifie chaque accès (Home Assistant, Gmail, agenda) sans rien afficher de secret ni de personnel.

Utilisation : python -m majournee.verifier
"""
from datetime import datetime

from .config import charger
from .sources import agenda, courriels


def main():
    cfg = charger()
    maintenant = datetime.now(cfg.tz)
    print("Vérification :")
    try:
        from . import ha
        ha.etat("zone.home")
        print("  Home Assistant : OK")
    except Exception as e:
        print(f"  Home Assistant : échec ({e if 'majournee' in type(e).__module__ else type(e).__name__})")
    try:
        n = len(courriels.collecter(maintenant)["non_lus"])
        print(f"  Gmail : OK ({n} non lus dans l'onglet Principal, dernières 24 h ; rien n'a été marqué comme lu)")
    except Exception as e:
        print(f"  Gmail : échec ({e if 'majournee' in type(e).__module__ else type(e).__name__})")
    try:
        a = agenda.collecter(maintenant)
        print(f"  Agenda : OK ({len(a['aujourdhui'])} événements aujourd'hui, {len(a['demain'])} demain,"
              f" {len(a['anniversaires'])} anniversaires dans les 14 jours)")
    except Exception as e:
        print(f"  Agenda : échec ({e if 'majournee' in type(e).__module__ else type(e).__name__})")


if __name__ == "__main__":
    main()
