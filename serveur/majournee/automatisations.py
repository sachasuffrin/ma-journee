"""Crée (ou met à jour) les automatisations Home Assistant de Ma journée. Peut être relancé sans rien dupliquer.
La présence vient du Wi-Fi (binary_sensor.majournee_presence, voir presence.py).

- majournee_reveil  : à l'heure de réveil du jour, si Sacha est à la maison : allume la télé, ouvre l'écran A ;
- majournee_arrivee : à l'arrivée, entre le réveil et le coucher : allume la télé, ouvre Ma journée (B ou C) ;
- majournee_depart  : au départ de la maison : éteint la télé ;
- majournee_coucher : après l'heure du coucher, dès que Ma journée est à l'écran (appli ou économiseur) : éteint.

Utilisation : python -m majournee.automatisations
"""
from . import ha
from .config import JOURS

TELE = "remote.bedroom_tv"
LECTEUR = "media_player.bedroom_tv_2"   # même télé, par Android TV Remote : ouvre un lien sans toucher à l'alimentation
ALLUMER = "button.allumer_tele"
PRESENCE = "binary_sensor.majournee_presence"   # publié par le serveur (presence.py), par le Wi-Fi
AFFICHEE = "binary_sensor.majournee_affichee"
COUCHER = "sensor.majournee_heure_de_coucher"
JOURS_JINJA = "['" + "','".join(JOURS) + "']"

# Le capteur de coucher montre la nuit qui vient : jusqu'à midi, celle qui a commencé hier soir (ou après minuit).
# La nuit va donc du coucher affiché jusqu'au réveil du jour (avant midi), ou à partir du coucher (après midi).
_HEURES = (
    "{% set r = states('input_datetime.majournee_reveil_' ~ " + JOURS_JINJA + "[now().weekday()]) %}"
    "{% set rv = today_at(r) if r not in ['unknown', 'unavailable'] else none %}"
    "{% set c = states('" + COUCHER + "') | as_datetime %}"
    "{% set nuit = c is not none and now() >= c and (now().hour >= 12 or rv is none or now() < rv) %}"
)
# Après le coucher, ou la nuit avant le réveil.
APRES_LE_COUCHER = _HEURES + "{{ nuit }}"
# Entre le réveil et le coucher (y compris après minuit quand le coucher est plus tard, le week-end).
DANS_LA_JOURNEE = _HEURES + (
    "{{ not nuit and (now().hour >= 12 or (rv is not none and now() >= rv) or (c is not none and now() < c)) }}")


def _reconnecter() -> list:
    """Home Assistant perd souvent le contact avec la télé (« indisponible » ou « éteinte » alors qu'elle est allumée) :
    on recharge l'intégration Android TV Remote avant d'envoyer une commande."""
    return [{"if": [{"condition": "not", "conditions": [{"condition": "state", "entity_id": TELE, "state": "on"}]}],
             "then": [
                 {"action": "homeassistant.reload_config_entry", "target": {"entity_id": TELE}, "continue_on_error": True},
                 {"wait_template": "{{ is_state('" + TELE + "', 'on') }}", "timeout": "00:00:30", "continue_on_timeout": True},
             ]}]


def _touche(touche: str) -> dict:
    return {"action": "remote.send_command", "target": {"entity_id": TELE}, "data": {"command": touche},
            "continue_on_error": True}


def _eteindre() -> list:
    """Met la télé en veille. remote.turn_off n'envoie POWER que si la télé est allumée : l'intégration est rechargée
    juste avant, pour que cet état soit celui que la télé annonce (sinon POWER pourrait la rallumer). Deux passages,
    au cas où le premier se perde. (Cette télé ignore la touche SLEEP.)"""
    passage = [
        {"action": "homeassistant.reload_config_entry", "target": {"entity_id": TELE}, "continue_on_error": True},
        {"wait_template": "{{ states('" + TELE + "') in ['on', 'off'] }}", "timeout": "00:00:20",
         "continue_on_timeout": True},
        {"delay": "00:00:03"},
        {"action": "remote.turn_off", "target": {"entity_id": TELE}, "continue_on_error": True},
    ]
    return passage + [{"delay": "00:00:30"}] + passage


def _ouvrir(lien: str) -> list:
    """Réveille l'écran (sort de l'économiseur, sinon le lien s'ouvre derrière) puis ouvre Ma journée."""
    return _reconnecter() + [
        _touche("WAKEUP"),
        {"delay": "00:00:02"},
        {"action": "media_player.play_media", "target": {"entity_id": LECTEUR}, "continue_on_error": True,
         "data": {"media_content_type": "url", "media_content_id": lien}},
    ]


def _allumer_et_ouvrir(lien: str) -> list:
    """Allume la télé par Wake-on-LAN si elle est éteinte, ouvre Ma journée, et réessaie une fois si la page ne
    s'affiche pas dans l'appli."""
    return [
        {"if": [{"condition": "not", "conditions": [{"condition": "state", "entity_id": TELE, "state": "on"}]}],
         "then": [
             {"action": "button.press", "target": {"entity_id": ALLUMER}},
             {"wait_template": "{{ is_state('" + TELE + "', 'on') }}", "timeout": "00:01:30", "continue_on_timeout": True},
             {"delay": "00:00:05"},
         ]},
        *_ouvrir(lien),
        {"wait_template": "{{ is_state_attr('" + AFFICHEE + "', 'ou', 'app') }}", "timeout": "00:02:00",
         "continue_on_timeout": True},
        {"if": [{"condition": "template", "value_template": "{{ not wait.completed }}"}],
         "then": [{"action": "button.press", "target": {"entity_id": ALLUMER}}, {"delay": "00:00:10"}, *_ouvrir(lien)]},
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
            {"condition": "state", "entity_id": PRESENCE, "state": "on"},
        ],
        "actions": _allumer_et_ouvrir("majournee://focus"),
    },
    {
        "id": "majournee_arrivee",
        "alias": "Ma journée · arrivée",
        "description": "À l'arrivée de Sacha, entre son réveil et son coucher : allume la télé sur Ma journée "
                       "(B avant 16 h 30, C ensuite). Après le coucher, rien ne s'allume.",
        "mode": "single",
        "triggers": [{"trigger": "state", "entity_id": PRESENCE, "from": "off", "to": "on"}],
        "conditions": [{"condition": "template", "value_template": DANS_LA_JOURNEE}],
        "actions": _allumer_et_ouvrir("majournee://auto"),
    },
    {
        "id": "majournee_depart",
        "alias": "Ma journée · départ",
        "description": "Quand Sacha quitte la maison : éteint la télé.",
        "mode": "single",
        "triggers": [{"trigger": "state", "entity_id": PRESENCE, "from": "on", "to": "off"}],
        "actions": _eteindre(),
    },
    {
        "id": "majournee_coucher",
        "alias": "Ma journée · coucher",
        "description": "Après l'heure du coucher, dès que Ma journée est à l'écran (appli ou économiseur, qui revient "
                       "30 s après la fin d’un film) : éteint la télé.",
        "mode": "single",
        "triggers": [
            {"trigger": "time", "at": COUCHER},
            {"trigger": "state", "entity_id": AFFICHEE, "to": "on"},
            {"trigger": "time_pattern", "minutes": "/5"},
        ],
        "conditions": [
            {"condition": "template", "value_template": APRES_LE_COUCHER},
            {"condition": "state", "entity_id": AFFICHEE, "state": "on"},
        ],
        "actions": _eteindre(),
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
