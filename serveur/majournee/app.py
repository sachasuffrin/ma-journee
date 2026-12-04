"""Service web de Ma journée. Écoute seulement sur l'adresse du réseau local (voir le service systemd)."""
import hmac
import json
import logging
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import collecte, generation, muse, planificateur, presence
from .config import charger
from .sources import maison

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
# httpx et httpcore écrivent chaque adresse appelée, dont l'adresse iCal secrète : jamais dans le journal.
for bavard in ("httpx", "httpcore", "websockets", "uvicorn.access"):
    logging.getLogger(bavard).setLevel(logging.WARNING)


def _publier_affichage():
    """Publie toutes les 30 s dans Home Assistant binary_sensor.majournee_affichee (Ma journée à l'écran de la télé,
    dans l'appli ou en économiseur d'écran) : Android TV Remote ne voit pas l'économiseur."""
    from . import ha
    while True:
        try:
            a = affichage()
            ha._requete("POST", "/api/states/binary_sensor.majournee_affichee", json={
                "state": "on" if a["affichee"] else "off",
                "attributes": {"friendly_name": "Ma journée à l'écran", "ou": a["ou"], "icon": "mdi:television-guide"}})
        except Exception as e:
            logging.getLogger("majournee").warning("publication de l'affichage : %s", type(e).__name__)
        time.sleep(30)


@asynccontextmanager
async def demarrage(_app):
    planificateur.demarrer()
    presence.demarrer()
    threading.Thread(target=_publier_affichage, daemon=True, name="affichage").start()
    for mode in ("matin", "soir"):   # données prêtes avant la première visite de la télé
        _rafraichir_en_fond(mode)
    yield


app = FastAPI(title="Ma journée", docs_url=None, redoc_url=None, openapi_url=None, lifespan=demarrage)

@app.middleware("http")
async def sans_cache_pour_la_page(requete, suivant):
    """La télé doit toujours revérifier la page, le style et le script. Les polices restent en cache, et toute réponse
    qui fixe elle-même sa durée de cache la garde (la pochette : 1 h)."""
    reponse = await suivant(requete)
    if not requete.url.path.startswith("/polices/") and "cache-control" not in reponse.headers:
        reponse.headers["Cache-Control"] = "no-cache"
    return reponse


_cache: dict = {}
DUREE_CACHE_S = 60


def _mode(mode: str) -> str:
    if mode not in ("matin", "soir"):
        raise HTTPException(400, "mode : matin ou soir")
    return mode


_rafraichissements: set = set()


def _rafraichir(mode: str) -> dict:
    valeur = collecte.collecter(mode)
    _cache[mode] = (time.monotonic(), valeur)
    return valeur


def _rafraichir_en_fond(mode: str):
    if mode in _rafraichissements:
        return
    _rafraichissements.add(mode)

    def tache():
        try:
            _rafraichir(mode)
        finally:
            _rafraichissements.discard(mode)

    threading.Thread(target=tache, daemon=True).start()


def _donnees(mode: str, frais: bool = False) -> dict:
    """Répond tout de suite avec la dernière collecte ; si elle a plus d'une minute, la refait en arrière-plan."""
    t, valeur = _cache.get(mode, (0, None))
    if frais or not valeur:
        return _rafraichir(mode)
    if time.monotonic() - t > DUREE_CACHE_S:
        _rafraichir_en_fond(mode)
    return valeur


@app.get("/sante")
def sante():
    return {"ok": True, "secrets": charger().presence_secrets(),
            "resumes": {m: (generation.lire(m) or {}).get("genere_a") for m in ("matin", "soir")}}


@app.get("/api/donnees")
def donnees(mode: str = "matin", frais: bool = False):
    return _donnees(_mode(mode), frais)


_pochettes: dict = {}   # dernière pochette : {cle: (contenu, type)}


@app.get("/api/pochette")
def pochette(c: str = ""):
    """La pochette de l'album en cours sur le HomePod (c = clé donnée par /api/ecran, pour le cache)."""
    if c and c in _pochettes:
        contenu, type_ = _pochettes[c]
    else:
        trouve = maison.pochette()
        if not trouve:
            raise HTTPException(404, "rien en lecture")
        contenu, type_ = trouve
        _pochettes.clear()
        if c:
            _pochettes[c] = trouve
    return Response(contenu, media_type=type_, headers={"Cache-Control": "max-age=3600"})


_vu: dict = {}   # où la page a été vue pour la dernière fois : app, reveur, navigateur


@app.get("/api/affichage")
def affichage():
    """Ma journée est-elle à l'écran de la télé ? (la page se signale chaque minute). Pour Home Assistant."""
    maintenant = time.monotonic()
    depuis = {ou: round(maintenant - t) for ou, t in _vu.items()}
    sur_tele = {ou: s for ou, s in depuis.items() if ou in ("app", "reveur")}
    actif = sorted((s, ou) for ou, s in sur_tele.items() if s <= 90)
    return {"affichee": bool(actif), "ou": actif[0][1] if actif else None, "depuis_s": depuis}


def _simule(heure: str | None) -> datetime | None:
    """?heure=09:30 : pour les tests, aujourd'hui à cette heure-là (aucun effet sur le cache ni sur la télé)."""
    if not heure:
        return None
    try:
        h, m = (int(x) for x in heure.split(":"))
        return datetime.now(charger().tz).replace(hour=h, minute=m, second=0, microsecond=0)
    except ValueError:
        raise HTTPException(400, "heure : HH:MM")


@app.get("/api/ecran")
def ecran(mode: str = "auto", ou: str = "navigateur", heure: str | None = None, apercu_claude: bool = False):
    """Tout ce que la page affiche : les données du moment et le résumé de Claude du jour, s'il existe.
    mode=auto : le serveur choisit l'écran selon l'heure (la page reçoit le mode retenu)."""
    if ou in ("app", "reveur", "navigateur"):
        _vu[ou] = time.monotonic()
    simule = _simule(heure)
    if mode == "auto":
        mode = planificateur.mode_du_moment(simule)
    d = collecte.collecter(_mode(mode), simule) if simule else _donnees(_mode(mode))
    d = {**d, "muse": muse.lire_tout()}     # toujours frais : un envoi de Muse se voit au prochain chargement
    # Simulation avec apercu_claude=1 : Claude écrit un texte d'essai pour l'heure simulée (rien n'est enregistré).
    r = generation.apercu(mode, d) if simule and apercu_claude else generation.lire(mode)
    du_jour = bool(r and r.get("ok") and r.get("genere_a", "")[:10] == d["maintenant"][:10])
    conf = generation.configuration(mode)
    return {"mode": mode, "donnees": d, "resume": r if du_jour else None, "resume_indisponible": not du_jour,
            "repli": conf["repli"],
            "modules": {"ordre": conf["ordre"], "larges": conf["larges"], "max_taches": conf["max_taches"]}}


@app.post("/api/generer")
def generer(mode: str = "auto", si_plus_vieux_que_min: int | None = None):
    """Relance une génération à la main (le retour à la maison est géré par le planificateur).
    si_plus_vieux_que_min : ne génère que si le résumé est plus vieux que ça.
    mode=auto : l'écran du moment (B avant 16 h 30, C ensuite)."""
    if mode == "auto":
        mode = planificateur.mode_du_moment()
    _mode(mode)
    if si_plus_vieux_que_min is not None:
        deja = planificateur.genere_le(mode)
        if deja and datetime.now(charger().tz) - deja < timedelta(minutes=si_plus_vieux_que_min):
            return {"lance": False, "raison": "résumé récent", "genere_a": deja.isoformat()}
    if attente := planificateur.attente_test():
        return {"lance": False, "raison": attente}
    _cache.pop(mode, None)
    lance = planificateur.lancer(mode, "manuelle")
    return {"lance": lance, "raison": None if lance else "génération déjà en cours"}


# La machine de Muse sur le tailnet de Sacha. Tailscale garantit cette adresse (WireGuard) : aucun autre appareil ne
# peut l'utiliser. Le jeton de Muse ne peut pas passer par le tunnel Tailscale (son remplacement ne s'y fait pas).
MUSE_TAILSCALE = "100.67.98.1"


def _par_le_relais(requete: Request) -> str | None:
    """L'adresse Tailscale d'origine, seulement si la requête vient du relais « tailscale serve » qui tourne sur ce
    serveur (connexion depuis le serveur lui-même). Un appareil du réseau local ne peut pas se faire passer pour lui :
    son adresse X-Forwarded-For est ignorée. Le relais ajoute l'adresse réelle en dernier."""
    pair = requete.client.host if requete.client else ""
    local = (requete.scope.get("server") or ("",))[0]
    if pair not in ("127.0.0.1", "::1", local):
        return None
    transmise = requete.headers.get("x-forwarded-for", "")
    return transmise.split(",")[-1].strip() or None if transmise else None


def _autorise(requete: Request) -> str | None:
    """Moyen d'authentification d'un envoi de Muse, ou None : la machine de Muse par le relais Tailscale, ou le jeton."""
    origine = _par_le_relais(requete)
    if origine == MUSE_TAILSCALE:
        return f"tailscale {origine}"
    if _jeton_valide(requete):
        return f"jeton, adresse {origine or (requete.client.host if requete.client else '?')}"
    return None


def _jeton_valide(requete: Request) -> bool:
    attendu = charger()["MAJOURNEE_PUSH_TOKEN"]
    recu = requete.headers.get("x-majournee-token", "")
    if not attendu:
        generation._avertir("MAJOURNEE_PUSH_TOKEN absent de .env : tout envoi de Muse est refusé")
        return False
    return hmac.compare_digest(recu.encode(), attendu.encode())


@app.post("/api/etat/{mid}")
async def pousser(mid: str, requete: Request):
    """Muse remplace le contenu d'un module (voir muse.py). Jeton dans l'en-tête X-Majournee-Token.
    401 sans jeton valide (sans détail), 404 module inconnu, 413 plus de 64 Ko, 400 JSON illisible ou date invalide."""
    moyen = _autorise(requete)
    if not moyen:
        return JSONResponse({"detail": "non autorisé"}, status_code=401)
    if mid not in muse.IDS:
        return JSONResponse({"detail": "module inconnu"}, status_code=404)
    longueur = requete.headers.get("content-length", "")
    if longueur.isdigit() and int(longueur) > muse.TAILLE_MAX:
        return JSONResponse({"detail": "contenu trop gros"}, status_code=413)
    corps = b""
    async for morceau in requete.stream():
        corps += morceau
        if len(corps) > muse.TAILLE_MAX:
            return JSONResponse({"detail": "contenu trop gros"}, status_code=413)
    try:
        x = json.loads(corps)
    except (ValueError, UnicodeDecodeError):
        return JSONResponse({"detail": "JSON illisible"}, status_code=400)
    try:
        enregistre = muse.enregistrer(mid, x)
    except muse.Invalide as e:
        return JSONResponse({"detail": str(e)}, status_code=400)
    except muse.Inconnu as e:
        return JSONResponse({"detail": str(e)}, status_code=404)
    logging.getLogger("majournee").info("état %s reçu de Muse (%s)", mid, moyen)   # jamais le jeton
    return enregistre


@app.post("/api/taches")
async def pousser_taches(requete: Request):
    """Alias de POST /api/etat/taches."""
    return await pousser("taches", requete)


# La page de la télé (index.html, style.css, app.js, polices) : déclarée en dernier pour ne pas masquer /api.
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "web", html=True), name="web")
