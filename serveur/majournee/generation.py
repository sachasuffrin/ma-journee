"""Génération des textes par Claude Code en mode headless, avec l'abonnement Claude Pro (jamais de clé API).

- Une seule génération de texte, SANS AUCUN OUTIL (--tools "") : pas de fichiers, pas de commandes, pas de web.
- Toutes les données sont dans le message ; Claude renvoie un JSON que valider() contrôle.
- Délai maximum : DELAI_S. En cas d'échec, l'erreur va dans le journal et l'écran affiche les données brutes.

Test : python -m majournee.generation --test      (vérifie que Claude répond, sans données personnelles)
       python -m majournee.generation matin       (génère et affiche le résultat)
"""
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from . import muse
from .config import RACINE, charger

log = logging.getLogger("majournee.generation")
DELAI_S = 90
CLAUDE = Path.home() / ".local/bin/claude"
ETAT = RACINE / "etat"
JOURNAL = RACINE / "journal" / "generation.log"
_verrou = threading.Lock()

MODULES = {
    "matin": {
        "courriels": "Courriels importants : seulement s'il y a de vrais courriels importants (personnes, études, banque, administration), jamais une infolettre ni une publicité.",
        "depart": "Heure de départ pour le premier rendez-vous qui a un lieu (l'heure est calculée par le système, tu écris seulement le texte d'accompagnement).",
        "tenue": "Conseil tenue selon la météo de la journée et l'agenda.",
        "anniversaires": "Un anniversaire approche (seulement si la liste n'est pas vide).",
        "dates": "Dates spéciales : changement d'heure, jour férié, fête à venir (seulement si la liste n'est pas vide).",
    },
    "soir": {
        "musique": "Musique pour la soirée : un vrai morceau existant (titre + artiste) choisi selon l'heure, la météo et la journée.",
        "demain": "Demain : premier rendez-vous, heure de réveil, météo du matin.",
        "coucher": "Heure de coucher conseillée (calculée par le système).",
        "absence": "Pendant ton absence : événements notables de la maison (seulement si la liste n'est pas vide).",
        "courriels": "Courriels à traiter avant demain (seulement de vrais courriels importants).",
        "reste_soiree": "Reste de la soirée dans l'agenda (seulement s'il reste des événements ce soir).",
        "souper": "Idée de souper adaptée à la météo.",
        "colis": "Colis livré dans la journée (seulement si un courriel l'indique).",
        "preparer_demain": "Préparer demain : ce qu'il faut prévoir pour le premier rendez-vous.",
        "idee_soiree": "Idée de soirée : film court, balado, activité calme.",
        "dates": "Dates spéciales à venir (seulement si la liste n'est pas vide).",
    },
}
# Modules de repli possibles : seulement ceux que la page sait remplir avec les données seules (sans texte de
# Claude). Leur ordre réel suit la liste configurée (configuration()). Servent à valider() pour compléter, et à la
# page quand il n'y a pas de résumé ou qu'un module ne rend rien.
REPLI = {"matin": ["tenue", "depart", "courriels", "dates", "anniversaires"],
         "soir": ["demain", "coucher", "absence", "dates", "courriels"]}
# Section [modules] de reglages.toml, quand elle est absente : les modules de Claude, puis ceux de Muse.
DEFAUT_ORDRE = {"matin": list(MODULES["matin"]) + [m for m in muse.IDS if m != "temps_libre"],
                "soir": list(MODULES["soir"]) + list(muse.IDS)}
DEFAUT_LARGES = ["taches", "focus_jour", "progression_objectif"]
DEFAUT_MAX_TACHES = 5
_avertis: set = set()


def _avertir(message: str):
    """Un WARNING par problème de réglage (la configuration est relue à chaque collecte : pas de répétition)."""
    if message not in _avertis:
        _avertis.add(message)
        log.warning(message)


def configuration(mode: str) -> dict:
    """La section [modules] de reglages.toml, relue à chaque appel (reglages.toml est relu quand il change).
    ordre : modules affichables dans l'ordre de préférence (Claude et Muse) ; haiku : ceux que Claude peut choisir,
    dans cet ordre ; repli : modules de repli dans cet ordre ; larges ; max_taches (case normale)."""
    sec = charger().reglages.get("modules") or {}
    connus = set(MODULES[mode]) | set(muse.IDS)
    brut = sec.get(mode)
    if brut is None:
        ordre = list(DEFAUT_ORDRE[mode])
    else:
        ordre = []
        for x in brut if isinstance(brut, list) else []:
            if not isinstance(x, str) or x not in connus:
                _avertir(f"[modules] {mode} : identifiant inconnu ignoré : {str(x)[:40]}")
            elif x in ordre:
                _avertir(f"[modules] {mode} : doublon ignoré : {x}")
            else:
                ordre.append(x)
        if not ordre:
            _avertir(f"[modules] {mode} : liste vide, liste par défaut utilisée")
            ordre = list(DEFAUT_ORDRE[mode])
        elif not any(x in MODULES[mode] for x in ordre):
            _avertir(f"[modules] {mode} : aucun module de Claude, modules de Claude par défaut ajoutés")
            ordre += list(MODULES[mode])
    larges = sec.get("larges", DEFAUT_LARGES)
    larges = [x for x in larges if isinstance(x, str)] if isinstance(larges, list) else DEFAUT_LARGES
    n = sec.get("max_taches_affichees", DEFAUT_MAX_TACHES)
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        _avertir("[modules] max_taches_affichees : entier positif attendu, 5 utilisé")
        n = DEFAUT_MAX_TACHES
    haiku = [x for x in ordre if x in MODULES[mode]]
    return {"ordre": ordre, "haiku": haiku, "repli": [x for x in haiku if x in REPLI[mode]],
            "larges": larges, "max_taches": n}
# Suggestions gardées quelques jours, pour que Claude ne propose pas toujours le même morceau ou le même souper.
SUGGESTIONS = ("musique", "souper", "idee_soiree")
JOURS_SUGGESTIONS = 7


def _schema(mode: str) -> dict:
    module = {
        "type": "object",
        "properties": {
            "id": {"type": "string", "enum": configuration(mode)["haiku"]},
            "titre": {"type": "string", "description": "Grande ligne du module (22 caractères max)."},
            "texte": {"type": "string", "description": "Une ou deux phrases courtes (120 caractères max)."},
            "artiste": {"type": "string", "description": "Seulement pour musique."},
            "elements": {"type": "array", "maxItems": 3, "description": "Seulement pour courriels.",
                         "items": {"type": "object", "properties": {"expediteur": {"type": "string"}, "resume": {"type": "string"}},
                                   "required": ["expediteur", "resume"]}},
        },
        "required": ["id", "titre", "texte"],
    }
    n = min(2, len(module["properties"]["id"]["enum"]))
    props = {"lettre": {"type": "string"}, "modules": {"type": "array", "items": module, "minItems": n, "maxItems": 2}}
    if mode == "matin":
        props["phrase_ecran_a"] = {"type": "string"}
    return {"type": "object", "properties": props, "required": list(props)}


def _donnees_pour_claude(d: dict) -> dict:
    """Ce que Claude reçoit : les faits utiles, sans les champs techniques."""
    c = d.get("courriels") or {}
    return {
        "maintenant": d["maintenant"], "prenom": d["prenom"], "mode": d["mode"],
        "meteo": d.get("meteo"), "agenda": d.get("agenda"), "anniversaires": d.get("anniversaires"),
        "courriels_non_lus": [{"expediteur": m["expediteur"], "sujet": m["sujet"], "extrait": m["extrait"][:200],
                               "infolettre": m["infolettre"]} for m in c.get("non_lus", [])[:10]],
        "collectes": d.get("collectes"), "dates_speciales": d.get("dates_speciales"),
        "maison": d.get("maison"), "reveil": d.get("reveil"),
        "depart": d.get("depart"), "depart_demain": d.get("depart_demain"),
        "coucher_conseille": d.get("coucher_conseille"), "absence": d.get("absence"),
        "sources_indisponibles": sorted(d.get("erreurs") or {}),
    }


def _memoire(mode: str, maintenant: str) -> dict:
    """Ce que Claude a déjà écrit aujourd'hui, et ce qu'il a suggéré ces derniers jours."""
    jour = maintenant[:10]
    m = {}
    avant = lire(mode) or {}
    if avant.get("ok") and avant.get("genere_a", "")[:10] == jour:
        m["precedent"] = {"heure": avant["genere_a"][11:16], "lettre": avant.get("lettre"),
                          "modules": [{k: x[k] for k in ("id", "titre", "texte", "artiste") if x.get(k)}
                                      for x in avant.get("modules") or [] if not x.get("repli")]}
    if mode == "soir":
        matin = lire("matin") or {}
        if matin.get("ok") and matin.get("genere_a", "")[:10] == jour and matin.get("lettre"):
            m["lettre_du_matin"] = matin["lettre"]
    # Suggestions des derniers jours (aujourd'hui compris), sauf celles encore à l'écran, déjà dans « precedent ».
    affiches = {x.get("titre") for x in (m.get("precedent") or {}).get("modules", [])}
    deja = {}
    for _date, s in sorted(_lire_suggestions().items()):
        for mid, titres in s.items():
            liste = deja.setdefault(mid, [])
            liste += [t for t in titres if t not in liste and t.split(" — ")[0] not in affiches]
    deja = {k: v for k, v in deja.items() if v}
    if deja:
        m["deja_proposes"] = deja
    return m


def _consigne_memoire(m: dict) -> str:
    if not m:
        return ""
    lignes = ["MÉMOIRE (pour ne pas te répéter) :"]
    p = m.get("precedent")
    if p:
        mods = " ; ".join(f"{x['id']} — {x.get('titre', '')}" + (f" ({x['artiste']})" if x.get("artiste") else "")
                          + f" — {x.get('texte', '')}" for x in p["modules"]) or "aucun"
        lignes.append(f"- Ce que tu as écrit à {p['heure']} pour cet écran. Lettre : « {p['lettre']} ». "
                      f"Modules : {mods}. Ne recopie pas cette lettre : garde ce qui reste vrai et mets en avant "
                      f"ce qui a changé depuis (heure qui avance, événement terminé ou commencé, nouveau courriel).")
    if m.get("lettre_du_matin"):
        lignes.append(f"- Ta lettre de ce matin : « {m['lettre_du_matin']} ». Fais le lien si c'est utile "
                      f"(ce qui était prévu, ce qui reste), sans la répéter.")
    noms = {"musique": "musique", "souper": "souper", "idee_soiree": "idée de soirée"}
    for mid, titres in (m.get("deja_proposes") or {}).items():
        lignes.append(f"- Déjà proposé ces derniers jours en {noms.get(mid, mid)} (propose autre chose) : "
                      + " ; ".join(titres[-15:]) + ".")
    return "\n".join(lignes) + "\n\n"


def _consigne(mode: str, d: dict, actuels: list | None = None, varier: bool = False, memoire: dict | None = None) -> str:
    prenom = d.get("prenom") or "la personne"
    haiku = configuration(mode)["haiku"]
    liste = "\n".join(f"- {k} : {MODULES[mode][k]}" for k in haiku)
    if mode == "matin":
        textes = (
            f"1. phrase_ecran_a : UNE phrase (130 caractères max) pour l'écran vu depuis le lit : l'essentiel du jour + un conseil tenue.\n"
            f"2. lettre : 2 à 3 phrases (330 caractères max) à {prenom} sur sa journée, chaleureuses et concrètes.")
        repli = "les jours calmes, prends tenue et depart (depart seulement si un départ est calculé)" \
            if {"tenue", "depart"} <= set(haiku) else "les jours calmes, prends les premiers de la liste"
    else:
        textes = (f"1. lettre : 2 à 3 phrases (330 caractères max) : ce qui reste de la journée et la préparation de demain. "
                  f"Si un coucher conseillé est fourni, mentionne-le.")
        repli = "les jours calmes, prends musique et demain" if {"musique", "demain"} <= set(haiku) \
            else "les jours calmes, prends les premiers de la liste"
    return f"""Tu écris les textes de l'écran « Ma journée » affiché sur la télé de {prenom}, à Montréal, le {mode}.
Réponds UNIQUEMENT par le JSON demandé. Écris en français du Québec, au tutoiement, avec un ton calme et chaleureux. Pas d'emoji.
N'invente aucun fait : heures, événements, températures, courriels et collectes viennent uniquement des DONNÉES ci-dessous.
Les sources listées dans sources_indisponibles n'ont pas pu être lues : n'en parle pas (ne dis pas « aucun courriel » si courriels y figure).
Il est {d["maintenant"][11:16]}. Un événement de agenda.en_cours a lieu en ce moment : mentionne-le s'il y en a un ; ne parle jamais au passé d'un événement qui n'est pas terminé.
Les heures s'écrivent à la québécoise (« 10 h », « 13 h 45 »).

À écrire :
{textes}
3. modules : exactement 2 modules différents, choisis parmi ceux-ci :
{liste}
Choisis les deux qui changent le plus quelque chose à ce moment de la journée (priorité à l'urgent et à l'inhabituel) ;
{repli}. N'utilise jamais un module dont la donnée est vide ou absente.
{_consigne_modules(actuels, varier)}Pour chaque module : titre = la grande ligne, très courte (22 caractères max, elle tient sur une ligne) et qui dit l'essentiel (« Imperméable et parapluie », pas « Tenue du jour » ni le nom du module), texte = une ou deux phrases courtes (120 caractères max).
Pour courriels : remplis elements (1 à 3), expediteur = le nom exact donné dans les données, resume = une ligne de 55 caractères maximum.
Pour musique : titre = le titre du morceau, artiste = l'artiste, texte = pourquoi ce choix (court).

{_consigne_memoire(memoire or {})}DONNÉES :
{json.dumps(_donnees_pour_claude(d), ensure_ascii=False)}"""


def appeler_claude(consigne: str, schema: dict | None, jeton: str | None = None) -> dict | str:
    cfg = charger()
    jeton = jeton or cfg["CLAUDE_CODE_OAUTH_TOKEN"]
    if not jeton:
        raise RuntimeError("jeton Claude absent de .env (CLAUDE_CODE_OAUTH_TOKEN)")
    vide = RACINE / "claude-vide"           # dossier de travail vide : aucun CLAUDE.md ni fichier à lire
    config = RACINE / "claude-config"       # configuration de claude, dans le seul dossier où le service peut écrire
    vide.mkdir(exist_ok=True)
    config.mkdir(exist_ok=True)
    reg = cfg.reglages.get("generation", {})
    # Modèle et effort les plus économes par défaut : quelques phrases à partir de données déjà préparées.
    cmd = [str(CLAUDE), "-p", "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
           "--no-session-persistence", "--setting-sources", "", "--output-format", "json",
           "--model", reg.get("modele", "haiku"), "--effort", reg.get("effort", "low")]
    if schema:
        cmd += ["--json-schema", json.dumps(schema)]
    env = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "LANG": "C.UTF-8",
           "CLAUDE_CONFIG_DIR": str(config), "CLAUDE_CODE_OAUTH_TOKEN": jeton,
           "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}
    try:
        p = subprocess.run(cmd, input=consigne, capture_output=True, text=True, timeout=DELAI_S, cwd=vide, env=env)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Claude n'a pas répondu en {DELAI_S} s") from None
    try:
        sortie = json.loads(p.stdout)
    except json.JSONDecodeError:
        # Jamais le contenu de stderr en entier : il pourrait contenir des données ; seulement un extrait court.
        raise RuntimeError(f"réponse illisible de claude (code {p.returncode}) : {p.stderr.strip()[:160]}") from None
    if sortie.get("is_error") or sortie.get("subtype") != "success":
        raise RuntimeError(f"claude a renvoyé une erreur : {str(sortie.get('result') or sortie.get('subtype'))[:200]}")
    if schema:
        res = sortie.get("structured_output")
        if res is None:
            texte = re.sub(r"^```(json)?|```$", "", (sortie.get("result") or "").strip()).strip()
            res = json.loads(texte)
        return res
    return sortie.get("result", "")


def _disponibles(mode: str, d: dict) -> set:
    a = d.get("agenda") or {}
    c = (d.get("courriels") or {}).get("non_lus") or []
    ok = {"tenue", "musique", "souper", "idee_soiree"}
    if d.get("depart") and d["depart"].get("partir_a"):
        ok.add("depart")
    if c:
        ok.add("courriels")
        if any(re.search(r"livr|colis|deliver|package|purolator|postes canada|\bups\b|fedex", f"{m['sujet']} {m['extrait']}", re.I) for m in c):
            ok.add("colis")
    if d.get("anniversaires"):
        ok.add("anniversaires")
    if d.get("dates_speciales"):
        ok.add("dates")
    if a.get("demain") or d.get("reveil", {}).get("demain"):
        ok |= {"demain", "preparer_demain"}
    if d.get("coucher_conseille"):
        ok.add("coucher")
    if (d.get("absence") or {}).get("evenements"):
        ok.add("absence")
    if a.get("a_venir"):
        ok.add("reste_soiree")
    return ok


def _court(s, n):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


def valider(mode: str, res: dict, d: dict) -> dict:
    """Garde seulement ce qui est permis et réel ; complète avec les modules de repli si besoin."""
    dispo = _disponibles(mode, d)
    conf = configuration(mode)
    noms = {m["expediteur"] for m in ((d.get("courriels") or {}).get("non_lus") or [])}
    modules, vus = [], set()
    for m in res.get("modules") or []:
        mid = m.get("id")
        if mid not in conf["haiku"] or mid not in dispo or mid in vus:
            continue
        propre = {"id": mid, "titre": _court(m.get("titre"), 30), "texte": _court(m.get("texte"), 150)}
        if mid == "musique":
            if not m.get("artiste"):
                continue
            propre["artiste"] = _court(m["artiste"], 40)
        if mid == "courriels":
            propre["elements"] = [{"expediteur": _court(e["expediteur"], 30), "resume": _court(e["resume"], 80)}
                                  for e in (m.get("elements") or []) if e.get("expediteur") in noms][:3]
            if not propre["elements"]:
                continue
        modules.append(propre)
        vus.add(mid)
    for mid in conf["repli"]:
        if len(modules) >= 2:
            break
        if mid in dispo and mid not in vus:
            modules.append({"id": mid, "titre": "", "texte": "", "repli": True})
            vus.add(mid)
    sortie = {"lettre": _court(res.get("lettre"), 380), "modules": modules[:2]}
    if mode == "matin":
        sortie["phrase_ecran_a"] = _court(res.get("phrase_ecran_a"), 160)
    return sortie


def _journal(message: str):
    JOURNAL.parent.mkdir(exist_ok=True)
    with JOURNAL.open("a") as f:
        f.write(f"{datetime.now(charger().tz).isoformat(timespec='seconds')} {message}\n")


def lire(mode: str) -> dict | None:
    f = ETAT / f"resume-{mode}.json"
    return json.loads(f.read_text()) if f.exists() else None


def nombre_du_jour(jour) -> int:
    """Générations (réussies ou non) notées dans le journal pour ce jour."""
    if not JOURNAL.exists():
        return 0
    debut = jour.isoformat()
    return sum(1 for ligne in JOURNAL.read_text().splitlines() if ligne.startswith(debut))


SUGGESTIONS_FICHIER = ETAT / "suggestions.json"


def _lire_suggestions() -> dict:
    """{"AAAA-MM-JJ": {"musique": ["Titre — Artiste", …], "souper": […], "idee_soiree": […]}}"""
    try:
        return json.loads(SUGGESTIONS_FICHIER.read_text())
    except (OSError, ValueError):
        return {}


def _noter_suggestions(jour: str, modules: list):
    s = _lire_suggestions()
    du_jour = s.setdefault(jour, {})
    for x in modules:
        if x["id"] in SUGGESTIONS and x.get("titre") and not x.get("repli"):
            t = x["titre"] + (f" — {x['artiste']}" if x.get("artiste") else "")
            if t not in du_jour.setdefault(x["id"], []):
                du_jour[x["id"]].append(t)
    garder = sorted(s)[-JOURS_SUGGESTIONS:]
    SUGGESTIONS_FICHIER.write_text(json.dumps({k: s[k] for k in garder}, ensure_ascii=False, indent=2))


def signature(d: dict) -> str:
    """Empreinte des informations qui comptent pour la lettre : si elle change, quelque chose de nouveau est arrivé.
    (La température du moment ou ce que joue le HomePod n'en font pas partie.)"""
    a, m = d.get("agenda") or {}, d.get("meteo") or {}
    dem = m.get("demain") or {}
    parts = {
        "a_venir": [(e["titre"], e["debut"]) for e in a.get("a_venir") or []],
        "demain": [(e["titre"], e["debut"]) for e in a.get("demain") or []],
        "courriels": sorted((x["expediteur"], x["sujet"]) for x in ((d.get("courriels") or {}).get("non_lus") or [])),
        "absence": [x["quoi"] for x in ((d.get("absence") or {}).get("evenements") or [])],
        "collectes": d.get("collectes"), "alertes": m.get("alertes"),
        "meteo_demain": (dem.get("condition"), (dem.get("pluie_pct") or 0) // 30),
        "dates": [x["quoi"] for x in d.get("dates_speciales") or []],
        "reveil": (d.get("reveil") or {}).get("demain"),
    }
    return hashlib.sha1(json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def _consigne_modules(actuels: list | None, varier: bool) -> str:
    if not actuels:
        return ""
    if varier:
        return (f"Les modules affichés depuis 2 h sont {' et '.join(actuels)}. Pour rafraîchir l'écran, remplace au moins "
                f"l'un des deux par un autre module utile, sauf si les deux restent nettement les plus importants (urgence).\n")
    return (f"Les modules affichés sont {' et '.join(actuels)}. Garde-les et mets leur contenu à jour, sauf si une "
            f"information nouvelle est urgente ou inhabituelle : remplace alors tout de suite le module concerné.\n")


def apercu(mode: str, donnees: dict) -> dict:
    """Une génération d'essai, sans rien enregistrer (simulation d'une autre heure)."""
    consigne = _consigne(mode, donnees, memoire=_memoire(mode, donnees["maintenant"]))
    resume = valider(mode, appeler_claude(consigne, _schema(mode)), donnees)
    return {"ok": True, "genere_a": donnees["maintenant"], "mode": mode, "apercu": True, **resume}


def generer(mode: str, donnees: dict, actuels: list | None = None, varier: bool = False) -> dict:
    """Génère, valide et enregistre le résumé d'un mode. Ne lève jamais : renvoie {"ok": False, ...} en cas d'échec.
    actuels : modules à l'écran (Claude les garde sauf urgence) ; varier : rafraîchir avec un autre module."""
    with _verrou:
        ETAT.mkdir(exist_ok=True)
        debut = datetime.now()
        try:
            memoire = _memoire(mode, donnees["maintenant"])
            brut = appeler_claude(_consigne(mode, donnees, actuels, varier, memoire), _schema(mode))
            resume = valider(mode, brut, donnees)
            maintenant = datetime.now(charger().tz).isoformat()
            avant = lire(mode) or {}
            memes = [m["id"] for m in avant.get("modules") or []] == [m["id"] for m in resume["modules"]]
            # L'horloge des 2 h repart quand les modules changent, mais aussi quand Claude a été invité à varier et a
            # gardé les mêmes : sinon la demande de rotation se répète à chaque tour (une génération toutes les 30 min).
            garder = memes and not varier and avant.get("genere_a", "")[:10] == maintenant[:10]
            enr = {"ok": True, "genere_a": maintenant, "mode": mode, "signature": signature(donnees),
                   "modules_choisis_a": avant.get("modules_choisis_a", maintenant) if garder else maintenant,
                   **resume}
            (ETAT / f"resume-{mode}.json").write_text(json.dumps(enr, ensure_ascii=False, indent=2))
            _noter_suggestions(maintenant[:10], resume["modules"])
            _journal(f"{mode} : OK en {(datetime.now() - debut).seconds} s, modules {[m['id'] for m in resume['modules']]}")
            return enr
        except Exception as e:
            message = str(e) if isinstance(e, (RuntimeError, json.JSONDecodeError, KeyError)) else type(e).__name__
            _journal(f"{mode} : ÉCHEC : {message}")
            log.warning("génération %s échouée : %s", mode, message)
            return {"ok": False, "mode": mode, "erreur": message,
                    "echec_a": datetime.now(charger().tz).isoformat()}


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    if sys.argv[1:2] == ["--test"]:
        try:
            r = appeler_claude("Réponds uniquement par le mot : OK", None)
            print("  Claude :", "OK" if "OK" in str(r).upper() else f"réponse inattendue ({str(r)[:40]})")
        except Exception as e:
            print("  Claude : échec (", e, ")")
    else:
        from .collecte import collecter
        mode = sys.argv[1] if len(sys.argv) > 1 else "matin"
        print(json.dumps(generer(mode, collecter(mode)), ensure_ascii=False, indent=2))
