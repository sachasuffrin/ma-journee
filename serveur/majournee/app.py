"""Service web de Ma journée. Écoute seulement sur l'adresse du réseau local (voir le service systemd)."""
import logging
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles

from . import collecte, generation, planificateur, presence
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
    # Simulation avec apercu_claude=1 : Claude écrit un texte d'essai pour l'heure simulée (rien n'est enregistré).
    r = generation.apercu(mode, d) if simule and apercu_claude else generation.lire(mode)
    du_jour = bool(r and r.get("ok") and r.get("genere_a", "")[:10] == d["maintenant"][:10])
    return {"mode": mode, "donnees": d, "resume": r if du_jour else None, "resume_indisponible": not du_jour,
            "repli": generation.REPLI[mode]}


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
    _cache.pop(mode, None)
    lance = planificateur.lancer(mode, "manuelle")
    return {"lance": lance, "raison": None if lance else "génération déjà en cours"}


# La page de la télé (index.html, style.css, app.js, polices) : déclarée en dernier pour ne pas masquer /api.
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "web", html=True), name="web")
