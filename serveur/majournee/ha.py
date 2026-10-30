"""Petit client Home Assistant (REST + WebSocket).

Les erreurs ne contiennent que le chemin et le code HTTP : jamais le corps de la réponse, qui peut
recopier l'en-tête d'authentification.
"""
import json
from datetime import datetime

import httpx

from .config import charger


class ErreurHA(Exception):
    pass


def _client() -> httpx.Client:
    cfg = charger()
    if not cfg["HA_TOKEN"]:
        raise ErreurHA("jeton Home Assistant absent de .env")
    return httpx.Client(base_url=cfg["HA_URL"], timeout=30,
                        headers={"Authorization": "Bearer " + cfg["HA_TOKEN"]})


def _requete(methode: str, chemin: str, **kw):
    with _client() as c:
        r = c.request(methode, chemin, **kw)
    if r.status_code >= 400:
        raise ErreurHA(f"{methode} {chemin.split('?')[0]} : code {r.status_code}")
    return r.json() if r.content else None


def etat(entity_id: str) -> dict | None:
    if not entity_id:
        return None
    try:
        return _requete("GET", f"/api/states/{entity_id}")
    except ErreurHA as e:
        if "code 404" in str(e):
            return None
        raise


def etats() -> list[dict]:
    return _requete("GET", "/api/states")


def service(domaine: str, nom: str, donnees: dict, reponse: bool = False):
    chemin = f"/api/services/{domaine}/{nom}" + ("?return_response" if reponse else "")
    res = _requete("POST", chemin, json=donnees)
    return res.get("service_response") if reponse and isinstance(res, dict) else res


def historique(entity_id: str, debut: datetime, fin: datetime | None = None) -> list[dict]:
    params = {"filter_entity_id": entity_id, "minimal_response": "", "no_attributes": ""}
    if fin:
        params["end_time"] = fin.isoformat()
    res = _requete("GET", f"/api/history/period/{debut.isoformat()}", params=params)
    return res[0] if res else []


def journal(debut: datetime, fin: datetime) -> list[dict]:
    return _requete("GET", f"/api/logbook/{debut.isoformat()}", params={"end_time": fin.isoformat()}) or []


def image(chemin: str) -> tuple[bytes, str]:
    """Une image servie par Home Assistant (pochette d'album) : (contenu, type)."""
    with _client() as c:
        r = c.get(chemin)
    if r.status_code >= 400:
        raise ErreurHA(f"image : code {r.status_code}")
    return r.content, r.headers.get("content-type", "image/jpeg")


def gabarit(template: str) -> str:
    with _client() as c:
        r = c.post("/api/template", json={"template": template})
    if r.status_code >= 400:
        raise ErreurHA(f"POST /api/template : code {r.status_code}")
    return r.text


def websocket(messages: list[dict]) -> list[dict]:
    """Envoie quelques commandes WebSocket (celles que l'API REST n'a pas) et renvoie les réponses."""
    from websockets.sync.client import connect

    cfg = charger()
    url = cfg["HA_URL"].replace("http", "ws", 1).rstrip("/") + "/api/websocket"
    reponses = []
    with connect(url, open_timeout=15) as ws:
        json.loads(ws.recv())
        ws.send(json.dumps({"type": "auth", "access_token": cfg["HA_TOKEN"]}))
        if json.loads(ws.recv()).get("type") != "auth_ok":
            raise ErreurHA("WebSocket : authentification refusée")
        for i, msg in enumerate(messages, start=1):
            ws.send(json.dumps({"id": i, **msg}))
            while True:
                rep = json.loads(ws.recv())
                if rep.get("id") == i:
                    reponses.append(rep)
                    break
    return reponses
