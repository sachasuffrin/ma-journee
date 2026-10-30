"""Lecture de ~/ma-journee/.env (secrets) et de ~/ma-journee/reglages.toml (préférences).

Les secrets ne sont jamais affichés : seules leur présence et leur absence sont rapportées.
"""
import os
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

RACINE = Path(os.environ.get("MAJOURNEE_RACINE", Path.home() / "ma-journee"))
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
SECRETS = ("HA_TOKEN", "GMAIL_MOT_DE_PASSE_APPLI", "ICAL_URL", "ICAL_ANNIVERSAIRES_URL", "CLAUDE_CODE_OAUTH_TOKEN")


def lire_env(chemin: Path) -> dict:
    valeurs = {}
    if not chemin.exists():
        return valeurs
    for ligne in chemin.read_text().splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        cle, _, val = ligne.partition("=")
        valeurs[cle.strip()] = val.strip().strip('"').strip("'")
    return valeurs


@dataclass(frozen=True)
class Config:
    env: dict
    reglages: dict

    def __getitem__(self, cle):
        return self.env.get(cle) or os.environ.get(cle, "")

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.reglages.get("fuseau", "America/Toronto"))

    def entite(self, nom: str):
        return self.reglages.get("entites", {}).get(nom) or ""

    def presence_secrets(self) -> dict:
        return {k: bool(self[k]) for k in SECRETS}


def _date_modif(chemin: Path) -> float:
    return chemin.stat().st_mtime if chemin.exists() else 0.0


@lru_cache(maxsize=1)
def _charger(_env_mtime: float, _reglages_mtime: float) -> Config:
    reglages_path = RACINE / "reglages.toml"
    reglages = tomllib.loads(reglages_path.read_text()) if reglages_path.exists() else {}
    return Config(env=lire_env(RACINE / ".env"), reglages=reglages)


def charger() -> Config:
    """Relit .env et reglages.toml dès qu'ils changent, sans redémarrer le service."""
    return _charger(_date_modif(RACINE / ".env"), _date_modif(RACINE / "reglages.toml"))
