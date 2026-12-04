"""Modules remplis par Muse : un fichier d'état par module dans ~/ma-journee/etat/<id>.json (hors du dépôt).

- Muse pousse le module entier par POST /api/etat/<id> (voir app.py) : chaque envoi remplace tout le fichier.
- Modules du jour (DU_JOUR) : champ "date" obligatoire, égal à aujourd'hui ; le module disparaît le lendemain.
- Modules persistants (PERSISTANTS) : sans date, ils restent jusqu'au prochain envoi.
- Les tâches non faites sont reprises le lendemain par le serveur seul (reporter_taches), au premier accès du jour.

Claude (Haiku) ne voit jamais ces données : elles ne vont ni dans la consigne, ni dans signature(), ni dans
etat/suggestions.json. La page les lit dans /api/ecran, champ donnees.muse.
"""
import json
import logging
import os
import re
import tempfile
import threading
from datetime import date, datetime

from .config import RACINE, charger

log = logging.getLogger("majournee.muse")
ETAT = RACINE / "etat"
DU_JOUR = ("taches", "prochaine_echeance", "rappels", "focus_jour", "sante_jour", "temps_libre", "habitudes",
           "messages_a_traiter")
PERSISTANTS = ("checklist", "progression_objectif", "projet_en_cours")
# Ordre des instructions pour Muse (muse.md) : sert aussi d'ordre par défaut dans les listes [modules].
IDS = ("taches", "prochaine_echeance", "rappels", "focus_jour", "sante_jour", "checklist", "temps_libre",
       "habitudes", "progression_objectif", "messages_a_traiter", "projet_en_cours")
TAILLE_MAX = 64 * 1024
TITRE_TACHE_MAX = 60
TEXTE_MAX = 120          # tout autre texte : au-delà, coupé au dernier mot avec « … »
_verrou = threading.Lock()


class Invalide(ValueError):
    """Contenu refusé (réponse 400). Le message ne contient jamais le contenu reçu."""


class Inconnu(LookupError):
    """Tâche introuvable pour un envoi partiel (réponse 404)."""


def aujourdhui() -> date:
    return datetime.now(charger().tz).date()


def _court(s, n: int) -> str:
    s = re.sub(r"\s+", " ", str(s)).strip()
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


def _texte(x: dict, cle: str, requis: bool = False, n: int = TEXTE_MAX) -> str | None:
    v = x.get(cle)
    if v is None or (isinstance(v, str) and not v.strip()):
        if requis:
            raise Invalide(f"champ {cle} manquant")
        return None
    if not isinstance(v, (str, int, float)) or isinstance(v, bool):
        raise Invalide(f"champ {cle} : texte attendu")
    return _court(v, n)


def _nombre(x: dict, cle: str, requis: bool = False) -> float | int | None:
    v = x.get(cle)
    if v is None:
        if requis:
            raise Invalide(f"champ {cle} manquant")
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise Invalide(f"champ {cle} : nombre attendu")
    return v


def _booleen(x: dict, cle: str) -> bool:
    v = x.get(cle, False)
    if not isinstance(v, bool):
        raise Invalide(f"champ {cle} : true ou false attendu")
    return v


def _date(v, cle: str) -> str:
    try:
        return date.fromisoformat(str(v)).isoformat()
    except ValueError:
        raise Invalide(f"champ {cle} : date AAAA-MM-JJ attendue") from None


def _liste(x: dict, cle: str = "elements") -> list:
    v = x.get(cle, [])
    if not isinstance(v, list) or not all(isinstance(e, dict) for e in v):
        raise Invalide(f"champ {cle} : liste d'objets attendue")
    return v


def _taches(x: dict, jour: str) -> dict:
    sortie, vus = [], set()
    for i, t in enumerate(_liste(x, "taches"), 1):
        p = t.get("priorite", 3)
        if p not in (1, 2, 3) or isinstance(p, bool):
            raise Invalide("champ priorite : 1, 2 ou 3")
        statut = t.get("statut", "a_faire")
        if statut not in ("a_faire", "faite"):
            raise Invalide("champ statut : a_faire ou faite")
        tid = _texte(t, "id", n=40) or f"{jour}-{i:02d}"
        if tid in vus:
            raise Invalide("champ id : identifiant en double")
        vus.add(tid)
        propre = {"id": tid, "titre": _texte(t, "titre", requis=True, n=TITRE_TACHE_MAX), "priorite": p,
                  "statut": statut, "reportee": _booleen(t, "reportee")}
        if t.get("reportee_de"):
            propre["reportee_de"] = _date(t["reportee_de"], "reportee_de")
        if e := _texte(t, "echeance", n=40):
            propre["echeance"] = e
        sortie.append(propre)
    return {"taches": sortie}


def _elements(champs: dict):
    """Normalise une liste "elements" : champs = {nom: (type, requis)}."""
    def normaliser(x: dict, _jour: str) -> dict:
        sortie = []
        for e in _liste(x):
            propre = {}
            for cle, (genre, requis) in champs.items():
                if genre == "texte":
                    v = _texte(e, cle, requis)
                elif genre == "date":
                    v = _date(e[cle], cle) if e.get(cle) else None
                    if requis and not v:
                        raise Invalide(f"champ {cle} manquant")
                elif genre == "booleen":
                    v = _booleen(e, cle)
                else:
                    v = _nombre(e, cle, requis)
                if v is not None:
                    propre[cle] = v
            sortie.append(propre)
        return {"elements": sortie}
    return normaliser


def _canal(x: dict, jour: str) -> dict:
    r = _elements({"canal": ("texte", True), "qui": ("texte", True), "quoi": ("texte", False)})(x, jour)
    if any(e["canal"] not in ("courriel", "message") for e in r["elements"]):
        raise Invalide("champ canal : courriel ou message")
    return r


def _temps_libre(x: dict, jour: str) -> dict:
    r = _elements({"titre": ("texte", True), "type": ("texte", True), "duree": ("texte", False),
                   "liste": ("texte", False)})(x, jour)
    if any(e["type"] not in ("film", "lecture", "jeu", "musique") for e in r["elements"]):
        raise Invalide("champ type : film, lecture, jeu ou musique")
    return r


def _habitudes(x: dict, jour: str) -> dict:
    r = _elements({"nom": ("texte", True), "fait": ("booleen", False), "serie_jours": ("nombre", False)})(x, jour)
    for e in r["elements"]:
        e["serie_jours"] = max(0, int(e.get("serie_jours") or 0))
    return r


def _focus(x: dict, _jour: str) -> dict:
    propre = {"texte": _texte(x, "texte"), "detail": _texte(x, "detail"), "fait": _booleen(x, "fait"),
              "fait_a": _texte(x, "fait_a", n=20)}
    return {k: v for k, v in propre.items() if v is not None}


def _sante(x: dict, _jour: str) -> dict:
    propre = {k: _nombre(x, k) for k in ("kcal", "kcal_cible", "proteines_g", "proteines_cible_g")}
    if propre["kcal_cible"] is None:
        propre["kcal_cible"] = 2000                       # cible de Sacha
    s = x.get("seance")
    if s is not None:
        if not isinstance(s, dict):
            raise Invalide("champ seance : objet attendu")
        propre["seance"] = {k: v for k, v in {"libelle": _texte(s, "libelle"), "heure": _texte(s, "heure", n=20),
                                              "faite": _booleen(s, "faite")}.items() if v is not None}
    return {k: v for k, v in propre.items() if v is not None}


def _checklist(x: dict, jour: str) -> dict:
    propre = {"nom": _texte(x, "nom"), **_elements({"texte": ("texte", True), "fait": ("booleen", False)})(x, jour)}
    return {k: v for k, v in propre.items() if v is not None}


def _objectif(x: dict, _jour: str) -> dict:
    propre = {"nom": _texte(x, "nom"), "depart": _nombre(x, "depart"), "actuel": _nombre(x, "actuel"),
              "cible": _nombre(x, "cible"), "unite": _texte(x, "unite", n=10)}
    return {k: v for k, v in propre.items() if v is not None}


def _projet(x: dict, _jour: str) -> dict:
    propre = {"nom": _texte(x, "nom"), "etape": _texte(x, "etape"), "numero": _nombre(x, "numero"),
              "total": _nombre(x, "total"), "suivante": _texte(x, "suivante"), "termine": _booleen(x, "termine")}
    return {k: v for k, v in propre.items() if v is not None}


NORMALISER = {
    "taches": _taches,
    "prochaine_echeance": _elements({"quoi": ("texte", True), "date": ("date", True)}),
    "rappels": _elements({"texte": ("texte", True), "quand": ("texte", False)}),
    "focus_jour": _focus,
    "sante_jour": _sante,
    "checklist": _checklist,
    "temps_libre": _temps_libre,
    "habitudes": _habitudes,
    "progression_objectif": _objectif,
    "messages_a_traiter": _canal,
    "projet_en_cours": _projet,
}


def normaliser(mid: str, x, jour: date) -> dict:
    """Vérifie et nettoie un envoi complet. Lève Invalide (400)."""
    if not isinstance(x, dict):
        raise Invalide("objet JSON attendu")
    j = jour.isoformat()
    propre = {}
    if mid in DU_JOUR:
        if not x.get("date"):
            raise Invalide("champ date manquant (modules du jour)")
        if _date(x["date"], "date") != j:
            raise Invalide("la date doit être aujourd'hui")
        propre["date"] = j
    propre.update(NORMALISER[mid](x, j))
    if mid == "taches":
        for cle in ("genere_a", "genere_par"):
            if v := _texte(x, cle, n=40):
                propre[cle] = v
        propre.setdefault("genere_par", "muse")
    return propre


def _chemin(mid: str):
    return ETAT / f"{mid}.json"


def _ecrire(mid: str, contenu: dict):
    """Écriture atomique : fichier temporaire dans le même dossier, puis renommage."""
    ETAT.mkdir(exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ETAT, prefix=f".{mid}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(contenu, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, _chemin(mid))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _lire_fichier(mid: str) -> dict | None:
    f = _chemin(mid)
    if not f.exists():
        return None
    try:
        x = json.loads(f.read_text())
        if not isinstance(x, dict):
            raise ValueError
        return x
    except (OSError, ValueError):
        log.warning("état %s illisible : module masqué", mid)       # jamais le contenu du fichier
        return None


def reporter_taches(jour: date) -> None:
    """Au premier accès du jour : reprend les tâches non faites du dernier fichier connu (idempotent)."""
    x = _lire_fichier("taches")
    if not x or not x.get("date"):
        return
    try:
        ancien = date.fromisoformat(x["date"])
    except ValueError:
        log.warning("état taches : date illisible, pas de report")
        return
    if ancien >= jour:
        return
    reprises = []
    for t in x.get("taches") or []:
        if not isinstance(t, dict) or t.get("statut") == "faite":
            continue
        t = dict(t, reportee=True, reportee_de=t.get("reportee_de") or ancien.isoformat())
        reprises.append(t)
    _ecrire("taches", {"date": jour.isoformat(), "genere_a": datetime.now(charger().tz).isoformat(timespec="seconds"),
                       "genere_par": "serveur-report", "taches": reprises})
    log.info("tâches reportées du %s : %d reprise(s)", ancien.isoformat(), len(reprises))


def lire_tout(jour: date | None = None) -> dict:
    """Les 11 modules pour la page : None quand il n'y a pas de fichier, ou qu'un module du jour n'est pas d'aujourd'hui."""
    jour = jour or aujourdhui()
    with _verrou:
        try:
            reporter_taches(jour)
        except OSError as e:
            log.warning("report des tâches : %s", type(e).__name__)
        sortie = {}
        for mid in IDS:
            x = _lire_fichier(mid)
            if x is not None and mid in DU_JOUR and x.get("date") != jour.isoformat():
                x = None
            sortie[mid] = x
        return sortie


def enregistrer(mid: str, x, jour: date | None = None) -> dict:
    """Envoi complet, ou envoi partiel {"id", "statut"} pour une tâche. Renvoie le fichier tel qu'il est enregistré."""
    jour = jour or aujourdhui()
    with _verrou:
        if mid == "taches" and isinstance(x, dict) and "taches" not in x and "id" in x:
            if x.get("statut") not in ("a_faire", "faite"):
                raise Invalide("champ statut : a_faire ou faite")
            try:
                reporter_taches(jour)
            except OSError:
                pass
            actuel = _lire_fichier("taches")
            if not actuel or actuel.get("date") != jour.isoformat():
                raise Inconnu("aucune liste de tâches aujourd'hui")
            for t in actuel.get("taches") or []:
                if t.get("id") == x["id"]:
                    t["statut"] = x["statut"]
                    break
            else:
                raise Inconnu("tâche inconnue")
            propre = actuel
        else:
            propre = normaliser(mid, x, jour)
        _ecrire(mid, propre)
        return propre
