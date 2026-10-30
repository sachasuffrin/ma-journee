"""Crée (ou met à jour) les automatisations Home Assistant de Ma journée. Peut être relancé sans rien dupliquer.

- majournee_reveil  : à l'heure de réveil du jour, si Sacha est à la maison : allume la télé, ouvre l'écran A ;
- majournee_arrivee : à l'arrivée, entre le réveil et le coucher : allume la télé, ouvre Ma journée (B ou C) ;
- majournee_depart  : au départ de la maison : éteint la télé ;
- majournee_coucher : après l'heure du coucher, dès que Ma journée est à l'écran (appli ou économiseur) : éteint.

Utilisation : python -m majournee.automatisations
"""
from . import ha
from .config import JOURS

TELE = "remote.bedroom_tv"
ALLUMER = "button.allumer_tele"
PERSONNE = "person.sacha_suffrin"
AFFICHEE = "binary_sensor.majournee_affichee"
COUCHER = "sensor.majournee_heure_de_coucher"
JOURS_JINJA = "['" + "','".join(JOURS) + "']"

# Entre le réveil d'aujourd'hui et le coucher de ce soir. Avant midi, le capteur de coucher montre encore la nuit
# précédente : seul le réveil compte alors.
DANS_LA_JOURNEE = (
    "{% set r = states('input_datetime.majournee_reveil_' ~ " + JOURS_JINJA + "[now().weekday()]) %}"
    "{% set c = states('" + COUCHER + "') | as_datetime %}"
    "{{ r not in ['unknown', 'unavailable'] and now() >= today_at(r) and (now().hour < 12 or c is none or now() < c) }}"
)
# Après le coucher de ce soir, ou la nuit avant le réveil.
APRES_LE_COUCHER = (
    "{% set r = states('input_datetime.majournee_reveil_' ~ " + JOURS_JINJA + "[now().weekday()]) %}"
    "{% set c = states('" + COUCHER + "') | as_datetime %}"
    "{{ (now().hour >= 12 and c is not none and now() >= c) or (now().hour < 12 and r not in ['unknown', 'unavailable'] and now() < today_at(r)) }}"
)


def _allumer_et_ouvrir(lien: str) -> list:
    """Allume la télé par Wake-on-LAN si elle est éteinte, attend qu'elle réponde, puis ouvre Ma journée."""
    return [
        {"if": [{"condition": "not", "conditions": [{"condition": "state", "entity_id": TELE, "state": "on"}]}],
         "then": [
             {"action": "button.press", "target": {"entity_id": ALLUMER}},
             {"wait_template": "{{ is_state('" + TELE + "', 'on') }}", "timeout": "00:01:30", "continue_on_timeout": True},
             {"delay": "00:00:05"},
         ]},
        {"action": "remote.turn_on", "target": {"entity_id": TELE}, "data": {"activity": lien}},
    ]


AUTOMATISATIONS = [
    {
        "id": "majournee_reveil",
        "alias": "Ma journée · réveil",
        "description": "À l'heure de réveil du jour, si Sacha est à la maison : allume la télé sur l'écran A "
                       "(la page passe à B au bout de 10 min).",
        "mode": "single",
        "triggers": [{"trigger": "time", "at": f"input_datetime.majournee_reveil_{j}"} for j in JOURS],
        "conditions": [
            {"condition": "template", "value_template":
                "{{ trigger.entity_id == 'input_datetime.majournee_reveil_' ~ " + JOURS_JINJA + "[now().weekday()] }}"},
            {"condition": "state", "entity_id": PERSONNE, "state": "home"},
        ],
        "actions": _allumer_et_ouvrir("majournee://focus"),
    },
    {
        "id": "majournee_arrivee",
        "alias": "Ma journée · arrivée",
        "description": "À l'arrivée de Sacha, entre son réveil et son coucher : allume la télé sur Ma journée "
                       "(B avant 16 h 30, C ensuite). Après le coucher, rien ne s'allume.",
        "mode": "single",
        "triggers": [{"trigger": "state", "entity_id": PERSONNE, "to": "home"}],
        "conditions": [{"condition": "template", "value_template": DANS_LA_JOURNEE}],
        "actions": _allumer_et_ouvrir("majournee://auto"),
    },
    {
        "id": "majournee_depart",
        "alias": "Ma journée · départ",
        "description": "Quand Sacha quitte la maison : éteint la télé.",
        "mode": "single",
        "triggers": [{"trigger": "state", "entity_id": PERSONNE, "from": "home"}],
        "conditions": [{"condition": "state", "entity_id": TELE, "state": "on"}],
        "actions": [{"action": "remote.turn_off", "target": {"entity_id": TELE}}],
    },
    {
        "id": "majournee_coucher",
        "alias": "Ma journée · coucher",
        "description": "Après l'heure du coucher, dès que Ma journée est à l'écran (appli ou économiseur, qui revient "
                       "15 min après la fin d'un film) : éteint la télé.",
        "mode": "single",
        "triggers": [
            {"trigger": "time", "at": COUCHER},
            {"trigger": "state", "entity_id": AFFICHEE, "to": "on"},
            {"trigger": "time_pattern", "minutes": "/5"},
        ],
        "conditions": [
            {"condition": "template", "value_template": APRES_LE_COUCHER},
            {"condition": "state", "entity_id": AFFICHEE, "state": "on"},
            {"condition": "state", "entity_id": TELE, "state": "on"},
        ],
        "actions": [{"action": "remote.turn_off", "target": {"entity_id": TELE}}],
    },
]


def main():
    for a in AUTOMATISATIONS:
        ha._requete("POST", f"/api/config/automation/config/{a['id']}", json=a)
        print(f"  enregistrée : {a['alias']}")
    import time
    time.sleep(3)
    par_id = {e["attributes"].get("id"): e for e in ha.etats() if e["entity_id"].startswith("automation.")}
    for a in AUTOMATISATIONS:
        e = par_id.get(a["id"]) or {}
        print(f"  {e.get('entity_id', '?')} : {e.get('state', 'introuvable')}")
    print("  maintenant : dans la journée =", ha.gabarit(DANS_LA_JOURNEE).strip(),
          "| après le coucher =", ha.gabarit(APRES_LE_COUCHER).strip())


if __name__ == "__main__":
    main()
