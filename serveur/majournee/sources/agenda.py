"""Google Agenda par l'adresse iCal secrète (lecture seule), et anniversaires.

L'adresse iCal contient un secret : elle n'apparaît jamais dans une erreur ni dans un journal.
"""
from datetime import date, datetime, timedelta

import httpx
import icalendar
import recurring_ical_events

from ..config import charger


class ErreurAgenda(Exception):
    pass


def _telecharger(url: str) -> icalendar.Calendar:
    try:
        r = httpx.get(url, timeout=30, follow_redirects=True)
    except httpx.HTTPError as e:
        raise ErreurAgenda(f"agenda injoignable ({type(e).__name__})") from None
    if r.status_code != 200:
        raise ErreurAgenda(f"agenda : code {r.status_code}")
    return icalendar.Calendar.from_ical(r.content)


def _evenements(cal, debut: datetime, fin: datetime, tz) -> list[dict]:
    sortie = []
    for ev in recurring_ical_events.of(cal).between(debut, fin):
        if str(ev.get("STATUS", "")).upper() == "CANCELLED":
            continue
        d0 = ev.decoded("DTSTART")
        d1 = ev.decoded("DTEND") if ev.get("DTEND") else None
        journee = not isinstance(d0, datetime)
        if journee:
            d0 = datetime.combine(d0, datetime.min.time(), tz)
            d1 = datetime.combine(d1, datetime.min.time(), tz) if d1 else d0 + timedelta(days=1)
        else:
            d0 = d0.astimezone(tz) if d0.tzinfo else d0.replace(tzinfo=tz)
            d1 = (d1.astimezone(tz) if d1.tzinfo else d1.replace(tzinfo=tz)) if d1 else d0 + timedelta(hours=1)
        sortie.append({
            "titre": str(ev.get("SUMMARY", "(sans titre)")).strip(),
            "debut": d0.isoformat(), "fin": d1.isoformat(), "journee_entiere": journee,
            "lieu": str(ev.get("LOCATION", "")).strip() or None,
            "description": (str(ev.get("DESCRIPTION", "")).strip()[:300] or None),
        })
    return sorted(sortie, key=lambda e: e["debut"])


def collecter(maintenant: datetime) -> dict:
    cfg = charger()
    tz = cfg.tz
    if not cfg["ICAL_URL"]:
        raise ErreurAgenda("adresse iCal absente de .env (ICAL_URL)")
    debut = datetime.combine(maintenant.date(), datetime.min.time(), tz)
    evs = _evenements(_telecharger(cfg["ICAL_URL"]), debut, debut + timedelta(days=2), tz)
    demain = (debut + timedelta(days=1)).date().isoformat()
    return {
        "aujourdhui": [e for e in evs if e["debut"][:10] == debut.date().isoformat()
                       or (e["journee_entiere"] and e["debut"][:10] < demain <= e["fin"][:10])],
        "demain": [e for e in evs if e["debut"][:10] == demain],
        "anniversaires": anniversaires(maintenant),
    }


def anniversaires(maintenant: datetime, jours: int = 14) -> list[dict]:
    cfg = charger()
    tz, aujourdhui = cfg.tz, maintenant.date()
    trouves = []
    if cfg["ICAL_ANNIVERSAIRES_URL"].startswith("https://"):
        debut = datetime.combine(aujourdhui, datetime.min.time(), tz)
        try:
            for e in _evenements(_telecharger(cfg["ICAL_ANNIVERSAIRES_URL"]), debut, debut + timedelta(days=jours + 1), tz):
                trouves.append({"qui": e["titre"], "date": e["debut"][:10]})
        except ErreurAgenda:
            pass  # l'agenda des anniversaires est facultatif : son absence ne doit pas masquer l'agenda principal
    for qui, mmjj in (cfg.reglages.get("anniversaires") or {}).items():
        try:
            m, j = (int(x) for x in str(mmjj).split("-"))
            d = date(aujourdhui.year, m, j)
            if d < aujourdhui:
                d = date(aujourdhui.year + 1, m, j)
        except ValueError:
            continue
        if (d - aujourdhui).days <= jours:
            trouves.append({"qui": qui, "date": d.isoformat()})
    for a in trouves:
        a["dans_jours"] = (date.fromisoformat(a["date"]) - aujourdhui).days
    return sorted(trouves, key=lambda a: a["date"])
