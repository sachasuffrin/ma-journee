"""Crée (ou complète) les réglages de Ma journée dans Home Assistant. Peut être relancé sans rien dupliquer.

- input_datetime.majournee_reveil_<jour> : heure de réveil de chaque jour (modifiable dans Home Assistant) ;
- input_number.majournee_duree_sommeil : durée de sommeil voulue, en heures ;
- sensor.majournee_heure_de_coucher : réveil du lendemain moins la durée de sommeil et 15 min pour s'endormir.

Utilisation : python -m majournee.installer_ha
"""
from . import ha
from .config import JOURS, charger

COUCHER = """{%- set jours = ['lundi','mardi','mercredi','jeudi','vendredi','samedi','dimanche'] -%}
{#- la nuit qui vient : avant midi, c'est celle qui a commencé hier soir -#}
{%- set soir = (now() - timedelta(hours=12)).date() -%}
{%- set jour_reveil = soir + timedelta(days=1) -%}
{%- set r = states('input_datetime.majournee_reveil_' ~ jours[jour_reveil.weekday()]) -%}
{%- if r in ['unknown', 'unavailable'] -%}{{ none }}{%- else -%}
{%- set h, m = (r.split(':')[0] | int), (r.split(':')[1] | int) -%}
{%- set reveil = as_local(as_datetime(jour_reveil ~ ' 00:00:00')).replace(hour=h, minute=m) -%}
{%- set sommeil = states('input_number.majournee_duree_sommeil') | float(8) -%}
{{ (reveil - timedelta(hours=sommeil, minutes=15)).isoformat() }}
{%- endif -%}"""


def _existe(entity_id: str) -> bool:
    return ha.etat(entity_id) is not None


def _renommer(ancien: str, nouveau: str):
    if ancien != nouveau:
        rep = ha.websocket([{"type": "config/entity_registry/update", "entity_id": ancien, "new_entity_id": nouveau}])[0]
        if not rep.get("success"):
            raise ha.ErreurHA(f"renommage de {ancien} refusé")


def _creer(type_ws: str, donnees: dict, voulu: str) -> bool:
    if _existe(voulu):
        return False
    rep = ha.websocket([{"type": f"{type_ws}/create", **donnees}])[0]
    if not rep.get("success"):
        raise ha.ErreurHA(f"création de {voulu} refusée")
    domaine = voulu.split(".")[0]
    cree = f"{domaine}.{rep['result']['id']}"
    _renommer(cree, voulu)
    return True


def main():
    reveils = charger().reglages.get("reveil", {})
    for jour in JOURS:
        eid = f"input_datetime.majournee_reveil_{jour}"
        if _creer("input_datetime", {"name": f"Réveil {jour}", "has_date": False, "has_time": True, "icon": "mdi:alarm"}, eid):
            ha.service("input_datetime", "set_datetime", {"entity_id": eid, "time": reveils.get(jour, "07:15") + ":00"})
            print(f"  créé : {eid} ({reveils.get(jour, '07:15')})")
        else:
            print(f"  déjà là : {eid} ({(ha.etat(eid) or {}).get('state')})")

    eid = "input_number.majournee_duree_sommeil"
    if _creer("input_number", {"name": "Durée de sommeil", "min": 5, "max": 11, "step": 0.25,
                               "unit_of_measurement": "h", "mode": "box", "icon": "mdi:sleep"}, eid):
        ha.service("input_number", "set_value", {"entity_id": eid, "value": 8})
        print(f"  créé : {eid} (8 h)")
    else:
        print(f"  déjà là : {eid} ({(ha.etat(eid) or {}).get('state')} h)")

    eid = "sensor.majournee_heure_de_coucher"
    if _existe(eid):
        print(f"  déjà là : {eid}")
    else:
        # Capteur « modèle » créé par l'assistant de configuration de l'intégration Template.
        f = ha._requete("POST", "/api/config/config_entries/flow", json={"handler": "template"})
        f = ha._requete("POST", f"/api/config/config_entries/flow/{f['flow_id']}", json={"next_step_id": "sensor"})
        f = ha._requete("POST", f"/api/config/config_entries/flow/{f['flow_id']}",
                        json={"name": "Heure de coucher", "state": COUCHER, "device_class": "timestamp"})
        if f.get("type") != "create_entry":
            raise ha.ErreurHA(f"création du capteur refusée ({f.get('errors')})")
        reg = ha.websocket([{"type": "config/entity_registry/list_for_display"}])[0]["result"]
        trouve = next((e["ei"] for e in reg["entities"] if e.get("ei", "").startswith("sensor.heure_de_coucher")), None)
        if trouve:
            _renommer(trouve, eid)
        print(f"  créé : {eid}")
    print("  heure de coucher calculée :", (ha.etat(eid) or {}).get("state"))


if __name__ == "__main__":
    main()
