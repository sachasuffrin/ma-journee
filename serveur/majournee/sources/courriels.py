"""Courriels non lus des dernières 24 h, par IMAP, en lecture seule stricte.

- La boîte est ouverte avec EXAMINE (readonly=True) : le serveur refuse toute modification.
- Les messages sont lus avec BODY.PEEK : ils ne sont jamais marqués comme lus.
- Rien n'est supprimé, déplacé ni étiqueté.
"""
import email
import imaplib
import re
from datetime import datetime, timedelta
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime

from ..config import charger

MAX = 15


class ErreurCourriel(Exception):
    pass


def _texte(entete) -> str:
    try:
        return str(make_header(decode_header(entete or ""))).strip()
    except Exception:
        return (entete or "").strip()


def _extrait(msg) -> str:
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_type() in ("text/plain", "text/html") and not part.get_filename():
            brut = part.get_payload(decode=True) or b""
            txt = brut.decode(part.get_content_charset() or "utf-8", "replace")
            if part.get_content_type() == "text/html":
                txt = re.sub(r"<(style|script)[^>]*>.*?</\1>", " ", txt, flags=re.S | re.I)
                txt = re.sub(r"<[^>]+>", " ", txt)
            return re.sub(r"\s+", " ", txt).strip()[:400]
    return ""


def collecter(maintenant: datetime) -> dict:
    """Deux essais : Gmail met parfois plus de 30 s à répondre."""
    try:
        return _collecter(maintenant)
    except ErreurCourriel as e:
        if "injoignable" not in str(e):
            raise
        return _collecter(maintenant)


def _collecter(maintenant: datetime) -> dict:
    cfg = charger()
    if not (cfg["GMAIL_ADRESSE"] and cfg["GMAIL_MOT_DE_PASSE_APPLI"]):
        raise ErreurCourriel("adresse Gmail ou mot de passe d'application absent de .env")
    try:
        imap = imaplib.IMAP4_SSL("imap.gmail.com", timeout=30)
        imap.login(cfg["GMAIL_ADRESSE"], cfg["GMAIL_MOT_DE_PASSE_APPLI"])
    except imaplib.IMAP4.error as e:
        # La réponse de Gmail ne contient jamais le mot de passe ; elle dit pourquoi il refuse.
        raison = str(e).strip("b'\"")[:120]
        raise ErreurCourriel(f"Gmail refuse la connexion : {raison}") from None
    except OSError as e:
        raise ErreurCourriel(f"Gmail injoignable ({type(e).__name__})") from None
    try:
        statut, _ = imap.select("INBOX", readonly=True)
        if statut != "OK":
            raise ErreurCourriel("boîte de réception illisible")
        # Recherche Gmail : non lus, dernières 24 h, onglet Principal seulement (ni promotions ni réseaux sociaux).
        statut, data = imap.uid("SEARCH", "X-GM-RAW", '"is:unread newer_than:1d category:primary"')
        uids = data[0].split()[-MAX:] if statut == "OK" and data and data[0] else []
        sortie = []
        for uid in reversed(uids):
            statut, parts = imap.uid("FETCH", uid, "(BODY.PEEK[])")
            if statut != "OK" or not parts or not isinstance(parts[0], tuple):
                continue
            msg = email.message_from_bytes(parts[0][1])
            nom, adresse = parseaddr(_texte(msg.get("From")))
            try:
                recu = parsedate_to_datetime(msg.get("Date")).astimezone(cfg.tz).isoformat()
            except (TypeError, ValueError):
                recu = None
            sortie.append({
                "expediteur": nom or adresse.split("@")[0],
                "domaine": adresse.split("@")[-1] if "@" in adresse else None,
                "sujet": _texte(msg.get("Subject"))[:150],
                "recu": recu,
                "extrait": _extrait(msg),
                "infolettre": bool(msg.get("List-Unsubscribe")) or str(msg.get("Precedence", "")).lower() in ("bulk", "list"),
                "sans_reponse": bool(re.search(r"no-?reply|ne-pas-repondre|notifications?@", adresse, re.I)),
            })
        return {"non_lus": sortie,
                "importants_par_defaut": [m for m in sortie if not m["infolettre"] and not m["sans_reponse"]][:3]}
    finally:
        try:
            imap.logout()
        except Exception:
            pass
