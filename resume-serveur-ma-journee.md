# Ma journée : serveur et génération

Ce document résume le serveur de « Ma journée » et la façon dont Claude écrit les textes. Il doit permettre de reproduire ou de modifier le serveur et la génération sans relire le code.

État de référence : dépôt `ma-journee`, commit `6e7193d` (3 décembre 2026), et le serveur en service ce jour-là.

> **Mise à jour du 3 décembre 2026.** Les sections 1 à 12 décrivent l'état **avant** les corrections. Les problèmes
> relevés au §12 ont depuis été corrigés : voir le **§13**, qui l'emporte sur les sections précédentes.

## Sources de ce résumé

| Type | Éléments |
|---|---|
| **Fichiers lus** | Tout `serveur/majournee/` (dont `sources/`, `ha.py`, `config.py`, `presence.py`, `secteurs.py`, `verifier.py`, `installer_ha.py`, `jeton_claude.py`), `serveur/web/app.js`, `index.html`, `style.css`, `serveur/reglages.exemple.toml`, `requirements.txt`, `systemd/majournee.service`, tout `setup/`, `README.md`, l'adresse chargée par l'appli Android (`MainActivity`, `Reveur`, `build.gradle`) |
| **Comparaison avec la page** | Résumé design `~/Downloads/resume-design-ma-journee.md` |
| **Sur le serveur, sans afficher de valeur** | La liste des fichiers de `~/ma-journee/`, les **noms** des clés de `.env`, les écarts entre `reglages.toml` et l'exemple, la **forme** d'un résumé enregistré, le bilan de `journal/generation.log` |

Aucune valeur secrète n'apparaît ici.

---

## 1. Vue d'ensemble de l'architecture

```
 Home Assistant (VM 192.168.4.81)          Serveur homelab (192.168.6.7)                    Télé (192.168.4.23)
 ─ input_datetime réveils                  ─ service systemd « majournee »                 ─ appli Android ca.sacha.majournee
 ─ input_number durée de sommeil             uvicorn, port 8765, IP LAN seulement            (WebView plein écran)
 ─ sensor heure de coucher        ◄─REST──  ─ collecte : HA, Gmail IMAP, iCal, Waze   ◄─HTTP─ ─ économiseur d'écran « Reveur »
 ─ météo EC, HomePod, purificateur          ─ planificateur → Claude Code headless             (même page, ?ou=reveur)
 ─ binary_sensor.majournee_presence ◄─POST─ ─ presence.py (ping/ARP de l'iPhone)
 ─ binary_sensor.majournee_affichee ◄─POST─ ─ publication « affichée » toutes les 30 s
 ─ 4 automatisations ── Wake-on-LAN + Android TV Remote (liens majournee://…) ─────────►  télé
```

| Élément | Rôle |
|---|---|
| **Serveur homelab** (Ubuntu, `192.168.6.7`) | Fait tourner l'application FastAPI `majournee.app:app` avec uvicorn. Sert la page web et l'API, collecte les données, appelle Claude, publie deux capteurs dans Home Assistant. |
| **Port** | `8765`. L'écoute se fait sur `--host 192.168.6.7` seulement : ni `0.0.0.0`, ni Internet, ni Tailscale, ni playit (commentaire du service). |
| **Service systemd** | `majournee.service`, qui tourne sous l'utilisateur `sacha`. |
| **Accès réseau** | Réseau local seulement. Aucune authentification sur l'API : la protection vient de l'écoute LAN. |
| **Home Assistant** | Source des capteurs (météo, maison, réveils, sommeil, coucher, Waze). Il reçoit deux capteurs publiés par le serveur (`binary_sensor.majournee_presence` et `binary_sensor.majournee_affichee`) et porte les 4 automatisations (réveil, arrivée, départ, coucher) qui allument et éteignent la télé et ouvrent l'appli. |
| **Appli télé Android** | WebView qui charge `http://192.168.6.7:8765/?ou=app[&mode=focus\|matin\|soir]`. Le mode vient du lien direct `majournee://<mode>` ; sans mode, ou avec `majournee://auto`, c'est le mode `auto`. L'économiseur d'écran `Reveur` charge `http://192.168.6.7:8765/?ou=reveur`. Toute touche, sauf le volume, ferme l'appli. |
| **Claude** | Le programme officiel `claude` (Claude Code) tourne en mode `-p`, sans outils, avec le jeton OAuth de l'abonnement Pro. **Aucune clé API.** |

### Parcours des données jusqu'à la télé

1. La page (`app.js`) appelle `GET /api/ecran?mode=<auto|matin|soir>&ou=<app|reveur|navigateur>` au chargement, puis **toutes les 60 s**.
2. `app.py` répond **tout de suite** avec la dernière collecte en cache (60 s). Si cette collecte a plus de 60 s, il la refait en arrière-plan.
3. La collecte (`collecte.collecter(mode)`) interroge chaque source. Une source en panne vaut `None`, et son erreur va dans `erreurs`.
4. Le résumé de Claude est lu sur disque (`~/ma-journee/etat/resume-<mode>.json`). Il n'est envoyé à la page que s'il date du jour.
5. Le planificateur, un fil séparé, décide quand régénérer ce résumé : `generation.generer`, qui appelle `claude`, passe par `valider()` puis écrit le fichier.
6. La page dessine l'écran A, B ou C. Elle redessine toutes les 15 s et relit les données toutes les 60 s.

---

## 2. Arborescence et rôle de chaque fichier

### Dans le dépôt (`serveur/`)

| Fichier | Ce qu'il fait | Importe | Utilisé par |
|---|---|---|---|
| `majournee/__init__.py` | Vide (1 ligne) | — | — |
| `majournee/app.py` | Application FastAPI. Routes `/sante`, `/api/donnees`, `/api/pochette`, `/api/affichage`, `/api/ecran`, `/api/generer`, plus les fichiers statiques `web/` montés sur `/`. Gère le cache de collecte (60 s), l'en-tête `Cache-Control`, la publication de `binary_sensor.majournee_affichee` toutes les 30 s, et le démarrage du planificateur et de la présence. | `collecte`, `generation`, `planificateur`, `presence`, `config.charger`, `sources.maison`, `ha` (importé dans la fonction) | uvicorn (service systemd) |
| `majournee/config.py` | Lit `~/ma-journee/.env` et `~/ma-journee/reglages.toml`, et les relit dès que leur date de modification change (`lru_cache` indexé sur les dates). Définit `RACINE`, `JOURS`, `SECRETS` et la classe `Config` (`cfg["CLE"]`, `cfg.tz`, `cfg.entite(nom)`, `cfg.presence_secrets()`). | `tomllib`, `zoneinfo` | Tous les modules |
| `majournee/ha.py` | Client Home Assistant : REST avec `httpx` (délai de 30 s) et WebSocket. Fonctions `_requete`, `etat`, `etats`, `service`, `historique`, `journal`, `image`, `gabarit`, `websocket`. Une erreur ne contient que la méthode, le chemin et le code HTTP, jamais le corps. | `config` | `app`, `planificateur`, `presence`, `automatisations`, `installer_ha`, `secteurs`, `verifier`, `sources/maison`, `sources/meteo`, `sources/trajet` |
| `majournee/collecte.py` | Rassemble toutes les données d'un mode dans un seul `dict`, en isolant chaque source avec `_essayer`. Se lance aussi seul : `python -m majournee.collecte matin`. | `config`, `sources.{agenda, calendrier, courriels, maison, meteo, trajet}` | `app`, `planificateur`, `generation` (en `__main__`) |
| `majournee/generation.py` | Contient `MODULES`, `REPLI`, le schéma JSON, la consigne, l'appel à `claude`, `_disponibles`, `_court`, `valider`, `signature`, `lire`, `apercu`, `generer` et le journal. Se lance aussi seul : `python -m majournee.generation --test\|matin\|soir`. | `config` (`RACINE`, `charger`), `collecte` (en `__main__`) | `app`, `planificateur`, `jeton_claude` |
| `majournee/planificateur.py` | Fil `planificateur` qui tourne toutes les 30 s et décide quand générer. Contient `mode_du_moment`, `fenetre_active`, `lancer`, `genere_le`. | `generation`, `ha`, `presence`, `collecte.collecter`, `config`, `sources.maison` | `app` |
| `majournee/presence.py` | Fil `presence` qui vérifie toutes les N min (10 par défaut) si l'iPhone répond (ping, puis ARP) et publie `binary_sensor.majournee_presence` **seulement quand l'état change**. | `ha`, `config` | `app`, `planificateur`, `sources/maison` |
| `majournee/automatisations.py` | Crée ou met à jour les 4 automatisations Home Assistant : `python -m majournee.automatisations`. | `ha`, `config.JOURS` | Lancé à la main |
| `majournee/installer_ha.py` | Crée dans Home Assistant `input_datetime.majournee_reveil_<jour>` ×7, `input_number.majournee_duree_sommeil` (5 à 11 h, pas de 0,25, 8 par défaut) et le capteur modèle `sensor.majournee_heure_de_coucher`. | `ha`, `config` | Lancé à la main |
| `majournee/secteurs.py` | Trouve les secteurs de collecte de la maison dans les fichiers GeoJSON Info-collectes (point dans polygone, position tirée de `zone.home`). Outil d'installation qui n'est pas utilisé en service. | `ha`, `config.JOURS` | Lancé à la main |
| `majournee/verifier.py` | Teste l'accès à Home Assistant, Gmail et l'agenda sans rien afficher de secret. | `config`, `sources.agenda`, `sources.courriels`, `ha` | `setup/enregistrer-secrets.sh`, `setup/gmail-mot-de-passe.sh`, lancé à la main |
| `majournee/jeton_claude.py` | Retrouve le jeton `sk-ant-oat01-…` dans l'enregistrement d'écran de `claude setup-token`. Teste chaque découpage avec `appeler_claude`, enregistre le bon dans `.env`, puis écrase et efface l'enregistrement. | `config.RACINE`, `generation.appeler_claude` | `setup/relier-claude.sh` |
| `majournee/sources/__init__.py` | Docstring seulement | — | — |
| `majournee/sources/agenda.py` | Lit Google Agenda par iCal, plus les anniversaires. | `httpx`, `icalendar`, `recurring_ical_events`, `config` | `collecte`, `verifier` |
| `majournee/sources/calendrier.py` | Collectes, jours fériés du Québec, fêtes et changements d'heure. | `holidays`, `config` | `collecte` |
| `majournee/sources/courriels.py` | Lit Gmail par IMAP, en lecture seule. | `imaplib`, `email`, `config` | `collecte`, `verifier` |
| `majournee/sources/maison.py` | Chambre, HomePod, pochette, purificateur, heures de réveil et de coucher, départ, absence. | `ha`, `presence`, `config` | `collecte`, `planificateur`, `app` |
| `majournee/sources/meteo.py` | Météo d'Environnement Canada par Home Assistant. | `ha`, `config` | `collecte` |
| `majournee/sources/trajet.py` | Heure de départ par l'action Waze de Home Assistant. | `ha`, `config` | `collecte` |
| `web/index.html` | Structure fixe : `#scene`, puis `#focus` (A), `#journee` (B et C) et `#attente`. | — | Servi par `app.py` |
| `web/style.css` | Styles et couleurs par mode. | — | `index.html` |
| `web/app.js` | Tout le rendu et les appels à l'API. | — | `index.html` |
| `web/polices/*.ttf` | Outfit 200 à 600 et Fraunces 400. | — | `style.css` |
| `reglages.exemple.toml` | Modèle des réglages, copié en `~/ma-journee/reglages.toml` au premier déploiement. | — | `setup/deployer.sh` |
| `requirements.txt` | fastapi 0.120.4, uvicorn 0.38.0, httpx 0.28.1, websockets 15.0.1, icalendar 6.3.1, recurring-ical-events 3.8.0, holidays 0.83 | — | `deployer.sh` |
| `systemd/majournee.service` | Unité systemd (détails au §11). | — | `setup/installer-service.sh` |

### Dans le dépôt, hors `serveur/`

| Chemin | Rôle |
|---|---|
| `setup/deployer.sh` | Envoie le code par rsync, installe les dépendances et redémarre le service (§11). |
| `setup/installer-service.sh` | Déploie, installe l'unité systemd et une règle sudoers limitée à `systemctl restart majournee`, puis lance `enable --now`. |
| `setup/enregistrer-jeton-ha.sh` | Saisie masquée de `HA_TOKEN`. Écrit `HA_URL` (par défaut `http://192.168.4.81`) et `HA_TOKEN` dans `.env`, puis teste `/api/`. |
| `setup/enregistrer-secrets.sh` | Saisie masquée de `GMAIL_ADRESSE`, `GMAIL_MOT_DE_PASSE_APPLI`, `ICAL_URL` et `ICAL_ANNIVERSAIRES_URL`, puis lance `verifier`. |
| `setup/gmail-mot-de-passe.sh` | Saisie du seul `GMAIL_MOT_DE_PASSE_APPLI` (16 lettres, 3 essais). |
| `setup/relier-claude.sh` | Lance `claude setup-token` sous `script`, puis `jeton_claude`. |
| `donnees/*.json` | Fichiers Info-collectes de la Ville de Montréal (recyclables, ordures ménagères, résidus alimentaires), utilisés par `secteurs.py`. |
| `android/` | L'appli télé. |
| `design/` | Les maquettes A, B et C. |
| `README.md` | Documentation utilisateur. |

### Sur le serveur seulement (`~/ma-journee/`, la `RACINE`)

| Chemin | Contenu |
|---|---|
| `.env` (mode 600) | Les secrets. Clés présentes : `HA_URL`, `HA_TOKEN`, `ICAL_URL`, `GMAIL_ADRESSE`, `GMAIL_MOT_DE_PASSE_APPLI`, `CLAUDE_CODE_OAUTH_TOKEN`. **`ICAL_ANNIVERSAIRES_URL` est absente.** |
| `reglages.toml` | Les réglages réels (valeurs au §10). |
| `app/` | Copie de `serveur/`, faite par rsync. C'est le `WorkingDirectory` du service. |
| `venv/` | Environnement Python. |
| `etat/resume-matin.json`, `etat/resume-soir.json` | Dernier résumé de chaque mode. Clés : `ok`, `genere_a`, `mode`, `signature`, `modules_choisis_a`, `lettre`, `modules`, plus `phrase_ecran_a` le matin. |
| `etat/flux-atv.txt` | Fichier de 26 octets **qu'aucun fichier du dépôt ne mentionne**. Son origine n'est pas définie dans le code : probablement un reste d'un essai précédent. |
| `journal/generation.log` | Une ligne par génération : `OK en N s, modules […]` ou `ÉCHEC : …`. Au 3 décembre : 168 lignes OK, 0 échec. |
| `claude-vide/` | Dossier de travail vide de `claude`, sans aucun `CLAUDE.md`. |
| `claude-config/` | `CLAUDE_CONFIG_DIR` de `claude`, le seul endroit où le service peut écrire. |
| `donnees/` | Copie des fichiers de collecte. |
| `~/.local/bin/claude` | Le binaire Claude Code. |
| `/etc/systemd/system/majournee.service`, `/etc/sudoers.d/majournee` | Installés par `installer-service.sh`. |

---

## 3. Sources de données

Les sources sont lues **à chaque appel de `collecte.collecter(mode)`**. Aucune n'a de cache propre ; le seul cache est celui de 60 s par mode dans `app.py`. Ces appels se produisent :

| Déclencheur | Fréquence |
|---|---|
| `/api/ecran` sans simulation | Au plus une collecte en arrière-plan par minute et par mode, tant qu'une page (télé ou navigateur) interroge le serveur. Si le cache est vide (premier appel), la collecte est **synchrone**. |
| Démarrage du service | Une collecte `matin` et une `soir`, en arrière-plan. |
| Planificateur | Dans la fenêtre active et à la maison, une fois par tour de 10 min, si le résumé a au moins 20 min, pour calculer la signature. |
| Chaque génération | Une collecte de plus, dans `lancer`. |
| `/api/donnees?frais=true`, `/api/ecran?heure=…` | Une collecte à la demande, hors cache. |

La télé reste allumée dans la journée et affiche la page en économiseur d'écran. En pratique, Gmail, l'iCal et Home Assistant sont donc lus **environ une fois par minute** tant que la page est affichée.

### 3.1 Gmail (IMAP), dans `sources/courriels.py`

| Paramètre | Valeur exacte |
|---|---|
| Serveur | `imaplib.IMAP4_SSL("imap.gmail.com", timeout=30)` |
| Identifiants | `GMAIL_ADRESSE` et `GMAIL_MOT_DE_PASSE_APPLI` (mot de passe d'application), lus dans `.env` |
| Ouverture de la boîte | `imap.select("INBOX", readonly=True)`, c'est-à-dire EXAMINE : le serveur refuse toute modification |
| Recherche | `imap.uid("SEARCH", "X-GM-RAW", '"is:unread newer_than:1d category:primary"')` : non lus, dernières 24 h, onglet Principal seulement |
| Nombre maximum | `MAX = 15` : les 15 derniers UID, puis l'ordre est inversé (le plus récent d'abord) |
| Lecture | `imap.uid("FETCH", uid, "(BODY.PEEK[])")` : le message n'est **jamais marqué comme lu** |
| Écriture | Aucune : rien n'est supprimé, déplacé ni étiqueté |
| Nouvel essai | Si l'erreur contient « injoignable » (`OSError`), un deuxième essai complet est lancé. Un refus d'identifiants n'est pas réessayé. |
| Erreurs | `ErreurCourriel` : « adresse Gmail ou mot de passe d'application absent de .env », « Gmail refuse la connexion : <raison de Gmail, 120 caractères> », « Gmail injoignable (<type>) », « boîte de réception illisible » |
| Fermeture | `imap.logout()` dans un `finally` |

**Ce qui est extrait de chaque courriel**

| Champ | Calcul |
|---|---|
| `expediteur` | Nom d'affichage de `From` décodé, sinon la partie avant `@` de l'adresse |
| `domaine` | Partie après `@`, ou `None` |
| `sujet` | `Subject` décodé (RFC 2047), tronqué à **150** caractères |
| `recu` | `Date` convertie dans le fuseau, en ISO, ou `None` si illisible |
| `extrait` | Première partie `text/plain` ou `text/html` qui n'est pas une pièce jointe. Le HTML est nettoyé : `<style>` et `<script>` sont retirés, puis toutes les balises. Les espaces sont réduits, puis le texte est tronqué à **400** caractères. |
| `infolettre` | `true` si un en-tête `List-Unsubscribe` existe ou si `Precedence` vaut `bulk` ou `list` |
| `sans_reponse` | `true` si l'adresse correspond à `no-?reply`, `ne-pas-repondre` ou `notifications?@` (sans tenir compte de la casse) |

**Format brut renvoyé**

```json
{
  "non_lus": [ { "expediteur", "domaine", "sujet", "recu", "extrait", "infolettre", "sans_reponse" }, … ],
  "importants_par_defaut": [ les 3 premiers non_lus qui ne sont ni infolettre ni sans_reponse ]
}
```

### 3.2 Agenda Google (iCal), dans `sources/agenda.py`

| Paramètre | Valeur exacte |
|---|---|
| Adresse | `ICAL_URL`, l'adresse iCal secrète. Elle n'apparaît dans aucune erreur ni aucun journal, et les journaux `httpx` et `httpcore` sont réduits à WARNING. |
| Téléchargement | `httpx.get(url, timeout=30, follow_redirects=True)`. Un code différent de 200 donne « agenda : code N ». |
| Analyse | `icalendar.Calendar.from_ical`, puis `recurring_ical_events.of(cal).between(debut, fin)`, ce qui déplie les récurrences |
| Fenêtre | De aujourd'hui 00:00 (dans le fuseau) à +2 jours, donc aujourd'hui et demain |
| Exclusions | `STATUS == CANCELLED` |
| Journée entière | Si `DTSTART` est une date : de 00:00 à `DTEND` 00:00, ou +1 jour sans `DTEND` |
| Sans `DTEND` | Fin = début + 1 h |
| Tri | Par `debut` |

**Événement brut**

| Champ | Contenu |
|---|---|
| `titre` | `SUMMARY`, ou « (sans titre) » |
| `debut`, `fin` | ISO, dans le fuseau |
| `journee_entiere` | booléen |
| `lieu` | `LOCATION`, ou `None` |
| `description` | `DESCRIPTION` tronquée à **300** caractères, ou `None` |

**Résultat**

| Clé | Contenu |
|---|---|
| `aujourdhui` | Événements qui commencent aujourd'hui, plus les événements d'une journée entière commencés avant demain qui finissent demain ou plus tard |
| `demain` | Événements qui commencent demain |
| `anniversaires` | Voir ci-dessous |

**Anniversaires** (`anniversaires(maintenant, jours=14)`)

- Si `ICAL_ANNIVERSAIRES_URL` commence par `https://` : les événements des 15 prochains jours (`jours + 1`) donnent `{qui: titre, date}`. Une erreur de cet agenda est ignorée.
- S'y ajoutent les entrées de `[anniversaires]` dans `reglages.toml` (`"Prénom" = "MM-JJ"`), quand elles tombent dans les 14 jours. Si la date est passée cette année, c'est celle de l'année suivante qui compte.
- Chaque entrée reçoit `dans_jours`, et la liste est triée par date.
- **Sur le serveur, ni `ICAL_ANNIVERSAIRES_URL` ni `[anniversaires]` ne sont remplis : la liste est toujours vide.**

### 3.3 Météo, dans `sources/meteo.py`

Les données d'Environnement Canada passent par Home Assistant.

| Donnée | Entité (réglage `[entites]`) ou appel |
|---|---|
| Température actuelle | `meteo_temperature` = `sensor.montreal_temperature` |
| Humidité | `meteo_humidite` = `sensor.montreal_humidite` |
| Cote air santé (CAS) | `meteo_cas` = `sensor.montreal_cas` |
| Condition actuelle | État de `meteo` = `weather.montreal_previsions` |
| Alertes | `meteo_alertes` = `sensor.montreal_alertes` : entier si l'état n'est fait que de chiffres, sinon 0 |
| Prévisions | `weather.get_forecasts` avec `type: daily` puis `type: hourly`, en `?return_response` |

Les conditions sont traduites par le dictionnaire `CONDITIONS` (`sunny` → « ensoleillé », `rainy` → « pluie », etc.).

La qualité de l'air vient du dictionnaire `CAS` : 3 ou moins donne « bonne », 6 ou moins « moyenne », 10 ou moins « mauvaise », sinon « très mauvaise ».

**Résultat brut**

| Clé | Contenu |
|---|---|
| `actuel` | `{temperature, humidite, condition}` |
| `aujourdhui` | Prévision de jour d'aujourd'hui : `{max, condition, pluie_pct}`. Le `max` n'est jamais plus bas que la température actuelle. |
| `ce_soir` | Prévision de nuit `{min, condition, pluie_pct}`. Sans période de nuit, ces valeurs viennent des heures du soir. |
| `demain` | Prévision de jour de demain : `{max, condition, pluie_pct}` |
| `heures_jour` | Synthèse horaire de maintenant à 21:00 : `{min, max, pluie_max_pct, conditions[]}` |
| `heures_soir` | Synthèse horaire de max(maintenant, 17:00) à 23:59 |
| `matin_demain` | Synthèse horaire de demain, de 06:00 à 10:00 |
| `air_exterieur` | `{cote, qualite}`, ou `false` si la CAS est inconnue |
| `alertes` | Entier |

### 3.4 Collectes, jours fériés et dates spéciales, dans `sources/calendrier.py`

**Collectes** (`collectes(jour)`)

- Pour chaque clé `recyclage`, `ordures` et `residus_alimentaires` de `[collectes]` : la collecte compte si le nom du jour (en français) figure dans la liste.
- Si `<cle>_reference = "AAAA-MM-JJ"` existe, la collecte n'a lieu qu'une semaine sur deux : les semaines paires comptées depuis la référence.
- Résultat : une liste de noms affichables (« Recyclage », « Ordures », « Résidus alimentaires »).
- Elle est calculée pour aujourd'hui et pour demain.

**Dates spéciales** (`dates_speciales(maintenant, jours=14)`) : 15 jours, aujourd'hui compris.

| Type | Source |
|---|---|
| `férié` | `holidays.Canada(subdiv="QC", language="fr")` |
| `fête` | Saint-Valentin (14 février), fête des Mères (2e dimanche de mai), fête des Pères (3e dimanche de juin), Halloween (31 octobre), veille de Noël (24 décembre), veille du jour de l'An (31 décembre) |
| `heure` | Le décalage UTC à midi diffère de celui de la veille : « Passage à l'heure d'été (on avance d'une heure) » ou « Retour à l'heure normale (on recule d'une heure) » |

Chaque entrée a la forme `{date, quoi, type, dans_jours}`, et la liste est triée par date.

### 3.5 Capteurs de la maison, dans `sources/maison.py`

| Fonction | Lecture | Résultat |
|---|---|---|
| `chambre()` | `chambre_temperature`, `chambre_humidite`, `chambre_qualite_air`, vides sur le serveur | `{temperature, humidite, qualite_air}`, tout à `None` aujourd'hui |
| `homepod()` | `homepod` = `media_player.bedroom_bedroom`. Seulement si `state == "playing"` et qu'un `media_title` existe. | `{titre, artiste, pochette}`. `pochette` est une **clé** : les 12 premiers caractères du SHA-1 de l'adresse `entity_picture`, jamais l'adresse elle-même, qui contient un jeton. Sinon `None`. |
| `pochette()` | `entity_picture` du HomePod, téléchargée par `ha.image` | `(octets, type MIME)` ou `None` |
| `purificateur()` | `purificateur` = `fan.bedroom_purificateur_d_air` | `{allume, mode: preset_mode}`, ou `None` si `unavailable` ou `unknown` |
| `heure_reveil(jour)` | `input_datetime.majournee_reveil_<jour>` de Home Assistant, sinon `[reveil].<jour>`, sinon `"07:15"` | `time` |
| `coucher_du_soir(jour)` | Réveil du lendemain − `input_number.majournee_duree_sommeil` (sinon `[sommeil].heures`, sinon 8) − **15 min, en dur** | `datetime` |
| `heure_coucher()` | `sensor.majournee_heure_de_coucher` | `datetime` ou `None` |
| `depart_maison(maintenant)` | Historique sur **18 h** de `binary_sensor.majournee_presence` (ou de `personne` si la présence Wi-Fi est inactive) : dernier passage de `home`/`on` à un autre état | `datetime` ou `None` |
| `absence(maintenant)` | Journal (logbook) Home Assistant entre le départ et maintenant : l'entité `imprimante_etat` passée à `finish` ou `failed`. S'y ajoutent les `lumieres` encore `on`, allumées avant le départ. | `{depuis, evenements: [{quand, quoi}]}` ou `None` sans départ |

Valeurs de `quoi` :
- « Impression 3D terminée » ou « Impression 3D échouée » ;
- « Lumière restée allumée : A, B ».

### 3.6 Trajets Waze, dans `sources/trajet.py`

| Étape | Règle exacte |
|---|---|
| Lieu d'un événement (`lieu_de`) | Pas de trajet si le lieu contient `http://`, `https://`, `zoom`, `meet.google`, `teams`, `maison`, `domicile` ou `en ligne`. Si `lieu_habituel` est réglé et que le lieu est un numéro de local (`^(local )?[A-Z]{1,2}-?\d{3,4}(\.\d+)?$`), ou si le lieu est vide et le titre contient un sigle de cours (`[A-Z]{3,4}\d{4}[A-Z]?`) : on prend `lieu_habituel`. Sinon, le lieu tel quel. |
| Événement visé (`premier_avec_lieu`) | Premier événement qui n'est pas une journée entière, qui a un lieu et qui commence après `apres`. Le matin, `apres` = maintenant, parmi les événements d'aujourd'hui. Le soir, `apres` = demain 00:00, parmi ceux de demain. |
| Appel | `waze_travel_time.get_travel_times` avec `origin` = latitude et longitude de `zone.home` (l'adresse n'est jamais écrite), `destination` = le lieu, `region` = `[trajet].region` (`"na"` par défaut) |
| Durée | En `voiture` : la route la plus courte en durée. En `pied` ou `velo` : la route la plus courte en distance, divisée par `vitesse_kmh` (5 par défaut à pied, 15 sinon). |
| Heure de départ | `debut − (duree + marge_depart_min)`, arrondie à 5 min vers le bas |
| Sans route | `{evenement, lieu, duree_min: None}`, donc sans `partir_a` |
| Résultat | `{evenement, lieu, debut, duree_min, distance_km, mode, partir_a, marge_min}` |

**État actuel** : l'appel Waze renvoie une erreur 500 (une page HTML de Waze). Le champ `depart` vaut donc `None`, et le module `depart` n'est jamais disponible. Ce problème est externe au code.

### 3.7 Présence (pour mémoire), dans `presence.py`

| Paramètre | Valeur |
|---|---|
| Activation | `[presence].ip_iphone` non vide (réglée sur le serveur) |
| Test | `ping -c 1 -W 2 <ip>`. En cas d'échec, `ip neigh show <ip>` doit contenir `REACHABLE`, `DELAY` ou `PROBE`. |
| Nouveaux essais | `ESSAIS = 4`, espacés de `ENTRE_ESSAIS = 5` s |
| Rythme | Tous les `verifier_toutes_min` (10 par défaut) |
| Au démarrage | `_present = True` |
| Publication | `POST /api/states/binary_sensor.majournee_presence` (`on`/`off`, `friendly_name` « Sacha à la maison (Wi-Fi) », `device_class` `presence`), **seulement si l'état diffère** de celui de Home Assistant |

---

## 4. Ce que Claude reçoit

### 4.1 La collecte complète (`collecte.collecter`)

| Champ | Provenance | Mode |
|---|---|---|
| `mode` | Paramètre | les deux |
| `maintenant` | `datetime.now(tz)` en ISO, ou l'heure simulée | les deux |
| `prenom` | `reglages.prenom` | les deux |
| `meteo` | §3.3 | les deux |
| `agenda.aujourdhui` | §3.2 | les deux |
| `agenda.a_venir` | Événements d'aujourd'hui qui ne sont pas une journée entière et dont `fin` > maintenant | les deux |
| `agenda.demain` | §3.2 | les deux |
| `agenda.en_cours` | Ceux de `a_venir` dont `debut` ≤ maintenant | les deux |
| `agenda.prochain` | `a_venir[0]`, ou `None` | les deux |
| `anniversaires` | §3.2 | les deux |
| `courriels` | §3.1 | les deux |
| `collectes` | `{aujourdhui: [...], demain: [...]}` | les deux |
| `dates_speciales` | §3.4, ou `[]` | les deux |
| `maison` | `{chambre, homepod, purificateur}` | les deux |
| `reveil` | `{aujourdhui: "HH:MM", demain: "HH:MM"}` | les deux |
| `depart` | Trajet vers le premier lieu d'aujourd'hui | matin |
| `absence` | §3.5 | soir |
| `depart_demain` | Trajet vers le premier lieu de demain | soir |
| `coucher_conseille` | Capteur Home Assistant. À défaut : réveil de demain − `sommeil.heures` (8) − `marge_avant_reveil_min` (15), arrondi à 5 min vers le bas. | soir |
| `erreurs` | `{source: message}` | les deux |

Pour `erreurs`, le message est conservé si l'exception vient de `majournee` ; sinon, seul le nom du type est gardé.

### 4.2 Le JSON envoyé à Claude (`_donnees_pour_claude`)

Le serveur ne transmet à Claude qu'un sous-ensemble de la collecte.

| Champ | Provenance | Troncature | Nombre maximum d'éléments |
|---|---|---|---|
| `maintenant` | `d.maintenant` | — | — |
| `prenom` | `d.prenom` | — | — |
| `mode` | `d.mode` | — | — |
| `meteo` | `d.meteo`, en entier | — | — |
| `agenda` | `d.agenda`, en entier : `aujourdhui`, `a_venir`, `demain`, `en_cours`, `prochain`, avec `lieu` et `description` | `description` : 300 caractères (à la source) | aucune limite |
| `anniversaires` | `d.anniversaires` | — | aucune limite (fenêtre de 14 jours) |
| `courriels_non_lus` | `d.courriels.non_lus` → `{expediteur, sujet, extrait, infolettre}` | `sujet` : 150 (source). `extrait` : **200** (la source en garde 400). | **10** (sur 15 collectés) |
| `collectes` | `d.collectes` | — | — |
| `dates_speciales` | `d.dates_speciales` | — | aucune limite (fenêtre de 15 jours) |
| `maison` | `d.maison` : `chambre`, `homepod` (titre, artiste, clé de pochette), `purificateur` | — | — |
| `reveil` | `d.reveil` | — | — |
| `depart` | `d.depart` (matin ; `null` le soir) | — | — |
| `depart_demain` | `d.depart_demain` (soir ; `null` le matin) | — | — |
| `coucher_conseille` | `d.coucher_conseille` (soir) | — | — |
| `absence` | `d.absence` (soir) | — | — |

Les données sont sérialisées avec `json.dumps(..., ensure_ascii=False)` et ajoutées à la fin de la consigne, après `DONNÉES :`.

### 4.3 Ce que Claude ne voit jamais

| Donnée | Pourquoi |
|---|---|
| `erreurs` | Exclue : Claude ne sait pas si une liste vide vient d'une source en panne. |
| `courriels.importants_par_defaut` | Exclue |
| `domaine`, `recu`, `sans_reponse` de chaque courriel | Exclus |
| Courriels au-delà des 10 premiers, et la fin de l'extrait au-delà de 200 caractères | Coupés |
| Courriels lus, ou plus vieux que 24 h, ou hors de l'onglet Principal | Jamais collectés |
| Corps complet des courriels | Jamais collecté (400 caractères au plus) |
| Secrets (`.env`), adresse de la maison, adresse iCal, adresse de la pochette | Jamais dans les données |
| Résumé précédent (lettre, textes des modules) | Non transmis : seuls les **identifiants** des modules affichés passent, dans la consigne (§6) |
| Historique des jours précédents | Inexistant |

---

## 5. L'appel à Claude

### 5.1 Commande exacte (`appeler_claude`)

```
~/.local/bin/claude -p --tools "" --strict-mcp-config --disable-slash-commands --no-session-persistence \
  --setting-sources "" --output-format json --model <modele> --effort <effort> [--json-schema '<schéma>']
```

| Élément | Valeur |
|---|---|
| Mode | Headless (`-p`) : la consigne arrive par **stdin** |
| Outils | Aucun (`--tools ""`) : ni fichiers, ni commandes, ni web |
| MCP | `--strict-mcp-config` sans configuration, donc aucun serveur MCP |
| Commandes slash | Désactivées |
| Session | `--no-session-persistence` : rien n'est gardé d'un appel à l'autre |
| Réglages | `--setting-sources ""` : aucun fichier de réglages chargé |
| Sortie | `--output-format json` |
| Modèle | `[generation].modele`, `"haiku"` par défaut |
| Effort | `[generation].effort`, `"low"` par défaut |
| Schéma | `--json-schema` avec le schéma du mode (§5.3), sauf pour le test |
| Dossier de travail | `~/ma-journee/claude-vide` (vide) |
| Environnement | Seulement `PATH=/usr/bin:/bin`, `HOME`, `LANG=C.UTF-8`, `CLAUDE_CONFIG_DIR=~/ma-journee/claude-config`, `CLAUDE_CODE_OAUTH_TOKEN`, `DISABLE_AUTOUPDATER=1`, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` |
| Authentification | `CLAUDE_CODE_OAUTH_TOKEN` (jeton `claude setup-token` de l'abonnement Pro, valable un an). **Aucune clé API.** |
| Délai | `DELAI_S = 90` s, imposé par `subprocess.run(timeout=…)` |
| Exclusion mutuelle | Verrou global `_verrou` : une seule génération à la fois, matin et soir confondus |

**Lecture de la sortie**

1. stdout doit être du JSON. Sinon : `RuntimeError("réponse illisible de claude (code N) : <stderr, 160 caractères>")`.
2. Si `is_error` est vrai, ou si `subtype` ne vaut pas `"success"` : `RuntimeError("claude a renvoyé une erreur : <200 caractères>")`.
3. Avec un schéma, on prend `structured_output`. S'il est absent, on prend `result`, on retire d'éventuels blocs `` ```json ``, puis on applique `json.loads`.
4. Sans schéma (le test), on renvoie `result`, du texte.

### 5.2 La consigne (`_consigne`)

C'est un texte fixe, auquel s'ajoutent les valeurs suivantes :

| Valeur insérée | Origine |
|---|---|
| `{prenom}` | `d.prenom`, sinon « la personne » |
| Ville | « à Montréal », **en dur** |
| `{mode}` | `matin` ou `soir` |
| Heure du moment | `maintenant[11:16]` |
| Liste des modules | `MODULES[mode]`, une ligne `- id : description` par module |
| Consigne sur les modules en place | Voir §6.4 |
| Données | Le JSON du §4.2 |

**Règles imposées à Claude**
- Répondre uniquement par le JSON.
- Français du Québec, tutoiement, ton calme et chaleureux, pas d'emoji.
- N'inventer aucun fait : tout vient des DONNÉES.
- Mentionner un événement de `agenda.en_cours` s'il y en a un, et ne jamais parler au passé d'un événement qui n'est pas terminé.
- Écrire les heures à la québécoise (« 10 h », « 13 h 45 »).

**Textes demandés**

| Mode | Texte | Consigne |
|---|---|---|
| matin | `phrase_ecran_a` | UNE phrase de **130 caractères au plus** : l'essentiel du jour et un conseil de tenue |
| matin | `lettre` | 2 à 3 phrases de **330 caractères au plus**, chaleureuses et concrètes |
| soir | `lettre` | 2 à 3 phrases de **330 caractères au plus** : ce qui reste de la journée et la préparation de demain. Mentionner le coucher conseillé s'il est fourni. |
| les deux | `modules` | **Exactement 2** modules différents (voir ci-dessous) |

**Règles pour les modules**
- Choisir les deux modules qui changent le plus quelque chose à ce moment, en priorité ce qui est urgent ou inhabituel.
- Les jours calmes :
  - le matin, prendre `tenue` et `depart`, et `depart` seulement si un départ est calculé ;
  - le soir, prendre `musique` et `demain`.
- Ne jamais utiliser un module dont la donnée est vide.
- `titre` : une seule ligne, **22 caractères au plus**, qui dit l'essentiel. Par exemple « Imperméable et parapluie », et non « Tenue du jour » ni le nom du module.
- `texte` : une ou deux phrases courtes, **120 caractères au plus**.
- Pour `courriels` : remplir `elements`, de 1 à 3. `expediteur` doit être le nom exact donné dans les données, et `resume` doit tenir en **55 caractères au plus**.
- Pour `musique` : `titre` est le morceau, `artiste` l'artiste, et `texte` explique brièvement le choix.

### 5.3 Format JSON attendu (`_schema(mode)`)

```json
{
  "type": "object",
  "required": ["lettre", "modules"]            // + "phrase_ecran_a" le matin
  "properties": {
    "lettre": { "type": "string" },
    "phrase_ecran_a": { "type": "string" },    // matin seulement
    "modules": {
      "type": "array", "minItems": 2, "maxItems": 2,
      "items": {
        "type": "object", "required": ["id", "titre", "texte"],
        "properties": {
          "id":       { "type": "string", "enum": [ids de MODULES[mode]] },
          "titre":    { "type": "string" },   // « 22 caractères max »
          "texte":    { "type": "string" },   // « 120 caractères max »
          "artiste":  { "type": "string" },   // musique seulement
          "elements": { "type": "array", "maxItems": 3,
                        "items": { "required": ["expediteur", "resume"],
                                   "properties": { "expediteur": {"type":"string"}, "resume": {"type":"string"} } } }
        }
      }
    }
  }
}
```

### 5.4 Validation (`valider`, `_disponibles`, `_court`)

**`_court(s, n)`**
1. Remplace toute suite d'espaces par un seul espace et retire les espaces aux deux bouts. `None` devient `""`.
2. Si la longueur est d'au plus `n`, la chaîne est renvoyée telle quelle.
3. Sinon, elle est coupée à `n − 1` caractères, puis **au dernier espace**, et reçoit « … ».

**`valider(mode, res, d)`**, pour chaque module renvoyé, dans l'ordre :
- ignoré si `id` n'est pas dans `MODULES[mode]`, s'il n'est pas dans `_disponibles(mode, d)`, ou s'il est en double ;
- `titre` → `_court(…, 30)` ; `texte` → `_court(…, 150)` ;
- `musique` : ignoré sans `artiste`. `artiste` → `_court(…, 40)` ;
- `courriels` : ne garde que les `elements` dont `expediteur` figure **exactement** parmi les expéditeurs collectés. `expediteur` → 30 caractères, `resume` → 80, 3 éléments au plus. Le module est ignoré s'il ne reste aucun élément.

**Complément de repli** : tant qu'il y a moins de 2 modules, on parcourt `REPLI[mode] + ["tenue", "souper", "idee_soiree"]`. On garde les premiers qui sont disponibles, présents dans `MODULES[mode]` et pas encore pris. Chacun prend la forme `{"id", "titre": "", "texte": "", "repli": true}`.

**Sortie de `valider`** :
- `lettre` → `_court(…, 380)` ;
- `modules[:2]` ;
- le matin, `phrase_ecran_a` → `_court(…, 160)`.

**Limites : consigne et coupure réelle**

| Texte | Limite dans la consigne | Coupure de `_court` |
|---|---|---|
| `phrase_ecran_a` | 130 | 160 |
| `lettre` | 330 | 380 |
| `titre` | 22 | 30 |
| `texte` | 120 | 150 |
| `resume` (courriel) | 55 | 80 |
| `expediteur` | nom exact | 30 |
| `artiste` | — | 40 |

**Enregistrement (`generer`)** : le fichier `etat/resume-<mode>.json` contient :

| Clé | Contenu |
|---|---|
| `ok` | `true` |
| `genere_a` | ISO avec fuseau |
| `mode` | `matin` ou `soir` |
| `signature` | Voir §6.3 |
| `modules_choisis_a` | Conservé si les identifiants des modules sont identiques à ceux du résumé précédent **du même jour** ; sinon, l'heure de cette génération |
| `lettre`, `modules`, `phrase_ecran_a` | Sortie de `valider` |

Une ligne est ajoutée à `journal/generation.log`.

---

## 6. Planificateur et rythme (`planificateur.py`)

### 6.1 Constantes et réglages

| Nom | Valeur | Source |
|---|---|---|
| Boucle | 30 s (`time.sleep(30)`) | en dur |
| `SUIVI_TOUTES` | 10 min entre deux tours effectifs | en dur |
| `ENTRE_GENERATIONS` | 20 min au moins depuis `genere_a` du mode | en dur |
| `APRES_ECHEC` | 15 min d'attente après un échec | en dur |
| `MODULES_FIGES` | 2 h, au-delà desquelles on demande de varier les modules | en dur |
| `max_par_jour` | 16 | `[generation]` |
| `avance_matin_min` | 30 | `[generation]` |
| `soir` | `"16:30"` | `[generation]` |

### 6.2 `mode_du_moment(maintenant)`

Renvoie `"soir"` si `(heure, minute) ≥ (h, m)` de `[generation].soir`, sinon `"matin"`. Il n'y a pas de borne basse : de 00:00 à 16:29 le mode est `matin`, et de 16:30 à 23:59 il est `soir`.

### 6.3 Un tour (`_tour`)

1. **Rythme** : on sort si le dernier tour date de moins de 10 min, **sauf** si aucun résumé `matin` n'existe encore pour aujourd'hui (`_premiere_du_matin`).
2. **Fenêtre active** (`fenetre_active`) : de `réveil du jour − avance_matin_min` jusqu'à `coucher_du_soir(aujourd'hui)`. Avec les réglages actuels (réveil à 7 h 15 en semaine, 9 h 00 le week-end, 7,5 h de sommeil) :

   | Soir | Fenêtre de génération |
   |---|---|
   | Du dimanche au jeudi | de 6 h 45 à 23 h 30 |
   | Vendredi et samedi | de 6 h 45 (samedi : 8 h 30) jusqu'à 1 h 15 la nuit suivante |

3. **Présence** : à la maison selon `presence.a_la_maison()` si la détection Wi-Fi est active, sinon `person.*` doit valoir `home`.
4. **Après un échec** : on attend 15 min.
5. **Budget** : le compteur `_etat["nombre"]` doit rester sous `max_par_jour`. Il est remis à 0 au changement de date, et **il n'est gardé qu'en mémoire**.
6. `mode = mode_du_moment()`, puis lecture du résumé de ce mode :
   - **pas de résumé, `ok` faux, ou résumé d'un autre jour** : génération « premier texte du jour pour cet écran » (compteur + 1) ;
   - **résumé de moins de 20 min** : rien ;
   - **sinon** :
     - `varier` = vrai si `maintenant − modules_choisis_a ≥ 2 h` ;
     - `nouveau` = vrai si `signature(collecter(mode))` diffère de la signature enregistrée ;
     - si l'un des deux est vrai, génération « nouvelle information » ou « rafraîchissement 2 h », avec `actuels` = les identifiants des modules affichés (compteur + 1).

**`signature(d)`** : les 16 premiers caractères du SHA-1 d'un JSON trié qui contient :

| Élément | Contenu |
|---|---|
| `a_venir` | `(titre, debut)` de chaque événement à venir aujourd'hui |
| `demain` | `(titre, debut)` de chaque événement de demain |
| `courriels` | `(expediteur, sujet)` des non lus, triés |
| `absence` | `quoi` de chaque événement d'absence |
| `collectes` | Les collectes |
| `alertes` | Les alertes météo |
| `meteo_demain` | `(condition de demain, pluie_pct // 30)` |
| `dates` | `quoi` de chaque date spéciale |
| `reveil` | Réveil de demain |

La température du moment et le HomePod n'en font pas partie.

### 6.4 Rotation des modules (`_consigne_modules`)

| Cas | Phrase ajoutée à la consigne |
|---|---|
| Pas de modules en place | rien |
| `varier` faux | « Les modules affichés sont X et Y. Garde-les et mets leur contenu à jour, sauf si une information nouvelle est urgente ou inhabituelle : remplace alors tout de suite le module concerné. » |
| `varier` vrai (2 h) | « Les modules affichés depuis 2 h sont X et Y. Pour rafraîchir l'écran, remplace au moins l'un des deux par un autre module utile, sauf si les deux restent nettement les plus importants (urgence). » |

La rotation dépend donc de la bonne volonté de Claude : aucun code n'oblige un changement de module.

### 6.5 Écrans A, B et C : comment ils sont déclenchés

| Écran | Déclencheur | Détail |
|---|---|---|
| Génération du matin | Planificateur | Premier tour dans la fenêtre, donc vers réveil − 30 min, si l'on est à la maison |
| **A** | Automatisation Home Assistant `majournee_reveil` | À l'heure de réveil du jour, si la présence vaut `on` : Wake-on-LAN puis `majournee://focus`. La page appelle `/api/ecran?mode=matin` et dessine l'écran A. |
| A → B ou C | `app.js`, `minuteur()` | **10 min après le chargement de la page**, et non après l'heure de réveil. La page passe alors en `auto`. |
| **B** | `mode_du_moment` → `matin` | En `auto`, avant 16 h 30 |
| **C** | `mode_du_moment` → `soir` | En `auto`, à partir de 16 h 30. La page bascule à sa prochaine relecture, dans les 60 s. |
| Arrivée | `majournee_arrivee` | Présence de `off` à `on`, entre le réveil et le coucher : `majournee://auto` |
| Extinction | `majournee_depart` (présence de `on` à `off`) et `majournee_coucher` (après le coucher, dès que `binary_sensor.majournee_affichee` vaut `on`) | — |

Avec `majournee://matin` ou `majournee://soir`, le mode est figé et ne bascule pas à 16 h 30.

### 6.6 Génération manuelle

| Requête | Effet |
|---|---|
| `POST /api/generer?mode=auto\|matin\|soir` | Vide le cache du mode et lance la génération. Ne passe **pas** par le budget, la fenêtre ni la présence. |
| `POST /api/generer?…&si_plus_vieux_que_min=N` | Ne génère que si le résumé a plus de N min |

---

## 7. Erreurs et replis

| Situation | Ce qui se passe côté serveur | Ce que la page affiche |
|---|---|---|
| Claude ne répond pas en 90 s | `RuntimeError("Claude n'a pas répondu en 90 s")`. `generer` renvoie `{ok: false, erreur, echec_a}` **sans écrire** le fichier de résumé : l'ancien reste. La ligne `ÉCHEC` va au journal, et le planificateur attend 15 min. | Le dernier résumé **du jour** s'il existe. Sinon : « Résumé indisponible » sur A (gris `#6F7682`, 20 px) ; « Résumé indisponible. Prochain : *titre* à *10 h*. » à la place de la lettre sur B et C. |
| Réponse qui n'est pas du JSON | « réponse illisible de claude (code N) : … », ou `json.JSONDecodeError` si `result` n'est pas du JSON | Idem |
| Erreur rapportée par `claude` (jeton expiré, limite) | « claude a renvoyé une erreur : … » (le README cite « 401 » ou « OAuth » pour un jeton expiré) | Idem |
| Jeton absent | « jeton Claude absent de .env (CLAUDE_CODE_OAUTH_TOKEN) » | Idem |
| Source indisponible | `_essayer` : le champ vaut `None` (`dates_speciales` vaut `[]`) et `erreurs[source]` reçoit le message | Chaque bloc dont la donnée manque est masqué. Aucun message d'erreur propre à une source. `/api/donnees` permet de voir `erreurs`. |
| Agenda en panne | `agenda` = `{aujourdhui: [], a_venir: [], demain: [], en_cours: [], prochain: None}` : listes vides, et non `None` | Ligne du temps vide, pas de prochain événement |
| Journée calme | Claude doit choisir le repli de la consigne ; `valider` complète avec `REPLI` | Voir le tableau suivant |
| Serveur injoignable | — | Sans données encore affichées : « Ma journée ne répond pas. Nouvel essai dans 30 secondes… ». Avec données : elles restent, et un nouvel essai a lieu dans 30 s. |
| Avant les premières données | — | « Connexion au serveur… » |
| Rien en lecture sur le HomePod | `homepod` = `None` | « Rien en lecture » |
| Minuit | Les résumés de la veille ne sont plus « du jour » | « Résumé indisponible » jusqu'à la première génération du matin (réveil − 30 min) |

### Modules de repli : serveur et page

| Cas | Matin | Soir |
|---|---|---|
| `REPLI` du serveur, renvoyé dans `/api/ecran` sous `repli` | `tenue`, `depart` | `musique`, `demain` |
| Complément de `valider()`, au titre et au texte vides | `REPLI`, puis `tenue` (`souper` et `idee_soiree` sont exclus du matin, absents de `MODULES.matin`) | `REPLI`, puis `souper`, `idee_soiree` (`tenue` est exclu du soir) |
| Page, résumé du jour **avec** des modules | Les modules de Claude, 2 au plus parmi ceux qui rendent quelque chose | idem |
| Page, résumé du jour **sans** modules | `e.repli` = `tenue`, `depart` | `e.repli` = `musique`, `demain` |
| Page, **aucun résumé du jour** (`resume: null`) | Liste en dur : `courriels`, `depart`, `tenue` (2 premiers qui rendent) | Liste en dur : `demain`, `coucher` |

**Rendu d'un module de repli dont le titre et le texte sont vides** (`corpsModule`) :

| Module | Rendu sans titre ni texte |
|---|---|
| `tenue` | Calcul local `tenueRepli` à partir de `heures_jour` |
| `depart` | « Pars à … » plus un texte construit |
| `demain` | Premier événement ou réveil, plus la météo du matin |
| `coucher` | Heure, plus « Pour te lever à … en forme. » |
| `courriels` | `importants_par_defaut` (expéditeur et sujet) |
| `dates`, `anniversaires` | Première entrée de la liste |
| `musique`, `souper`, `idee_soiree` | **Rien** : la case disparaît |

---

## 8. Les modules, un par un

Les modules sont définis dans `generation.py`, dictionnaire `MODULES[mode]`, qui donne la description passée à Claude. Leur disponibilité dépend de `_disponibles(mode, d)`. Côté page, ils sont rendus dans `app.js` : `TITRES` pour l'icône et le titre, `corpsModule` pour le contenu, `caseModule` pour la case et l'étincelle « choisi par Claude ».

**Modules toujours disponibles** : `tenue`, `musique`, `souper`, `idee_soiree`, `ambiance`.

### Matin (`MODULES["matin"]`)

| Identifiant | Description donnée à Claude | Condition dans `_disponibles` | Données | Affichage (titre de la case → contenu) |
|---|---|---|---|---|
| `courriels` | Courriels importants : seulement de vrais courriels importants (personnes, études, banque, administration), jamais une infolettre ni une publicité | `courriels.non_lus` non vide | `courriels_non_lus` | « Courriels importants » → jusqu'à 3 lignes : expéditeur en gras, résumé |
| `depart` | Heure de départ pour le premier rendez-vous qui a un lieu (l'heure est calculée par le système ; Claude écrit le texte d'accompagnement) | `depart.partir_a` existe | `depart` | « Heure de départ » → « Pars à 15 h 30 » en 48 px, puis le texte |
| `tenue` | Conseil de tenue selon la météo de la journée et l'agenda | toujours | `meteo` | « Conseil tenue » → titre en 34 px, puis le texte. En repli : `tenueRepli`. |
| `anniversaires` | Un anniversaire approche (seulement si la liste n'est pas vide) | `anniversaires` non vide | `anniversaires` | « Anniversaires » → titre et texte, ou en repli « qui » et « Dans N jours » |
| `dates` | Dates spéciales : changement d'heure, jour férié, fête à venir (seulement si la liste n'est pas vide) | `dates_speciales` non vide | `dates_speciales` | « Dates spéciales » → titre et texte, ou en repli `quoi` et « Aujourd'hui. », « Demain. » ou « Dans N jours. » |

### Soir (`MODULES["soir"]`)

| Identifiant | Description donnée à Claude | Condition dans `_disponibles` | Données | Affichage |
|---|---|---|---|---|
| `musique` | Musique pour la soirée : un vrai morceau existant (titre et artiste), choisi selon l'heure, la météo et la journée | toujours (et `artiste` obligatoire dans `valider`) | Les connaissances de Claude, `meteo`, `maintenant` | « Musique pour la soirée » → titre en 34 px, « Artiste · texte », bulle « Dis : « Dis Siri, joue *titre* de *artiste* » » |
| `demain` | Demain : premier rendez-vous, heure de réveil, météo du matin | `agenda.demain` non vide **ou** `reveil.demain` | `agenda.demain`, `reveil.demain`, `meteo.matin_demain` | « Demain » → « 9:00 · titre » ou « Réveil à 7 h 15 » en 40 px, puis le texte |
| `coucher` | Heure de coucher conseillée (calculée par le système) | `coucher_conseille` | `coucher_conseille`, `reveil.demain` | « Heure de coucher » → heure en 48 px, puis le texte |
| `absence` | Pendant ton absence : événements notables de la maison (seulement si la liste n'est pas vide) | `absence.evenements` non vide | `absence` | « Pendant ton absence » → jusqu'à 3 lignes `quoi` et heure, puis le texte |
| `courriels` | Courriels à traiter avant demain (seulement de vrais courriels importants) | `courriels.non_lus` non vide | `courriels_non_lus` | « Courriels à traiter » → comme le matin |
| `reste_soiree` | Reste de la soirée dans l'agenda (seulement s'il reste des événements ce soir) | `agenda.a_venir` non vide | `agenda.a_venir` | « Reste de la soirée » → rendu générique |
| `souper` | Idée de souper adaptée à la météo | toujours | `meteo` | « Idée de souper » → rendu générique |
| `colis` | Colis livré dans la journée (seulement si un courriel l'indique) | Un non lu dont le sujet ou l'extrait correspond à `livr\|colis\|deliver\|package\|purolator\|postes canada\|ups\|fedex` (sans tenir compte de la casse) | `courriels_non_lus` | « Colis livré » → rendu générique |
| `preparer_demain` | Préparer demain : ce qu'il faut prévoir pour le premier rendez-vous | comme `demain` | `agenda.demain`, `depart_demain` | « Préparer demain » → rendu générique. Sans titre et avec `depart_demain` : « Pars à … ». |
| `idee_soiree` | Idée de soirée : film court, balado, activité calme | toujours | Connaissances de Claude | « Idée de soirée » → rendu générique |
| `ambiance` | Ambiance : la scène « Soirée » lancée à l'arrivée | toujours | **Aucune donnée** sur une scène (voir §12) | « Ambiance » → rendu générique |
| `dates` | Dates spéciales à venir (seulement si la liste n'est pas vide) | `dates_speciales` non vide | `dates_speciales` | « Dates spéciales » → comme le matin |

Le **rendu générique** est un titre en `.c-moyen` (34 px), suivi du texte en `.c-texte` (20 px, coupé à la dernière ligne qui tient). La **case Maison**, toujours affichée en 3e position, ne dépend pas de Claude :
- air (chambre, sinon extérieur) ;
- température (chambre, sinon extérieur) ;
- HomePod avec sa pochette.

Le purificateur est collecté mais **n'est pas affiché** par la page.

---

## 9. Points d'accès du serveur

| Route | Méthode | Rôle |
|---|---|---|
| `/` et fichiers statiques | GET | `index.html`, `style.css`, `app.js`, `polices/` |
| `/api/ecran` | GET | Tout ce que la page affiche |
| `/api/pochette` | GET | Pochette du HomePod |
| `/api/donnees?mode=matin\|soir&frais=bool` | GET | La collecte brute, avec `erreurs` (dépannage) |
| `/api/affichage` | GET | `{affichee, ou, depuis_s}` : la page a-t-elle été vue dans l'appli ou l'économiseur depuis 90 s ou moins ? |
| `/api/generer` | POST | §6.6 |
| `/sante` | GET | `{ok, secrets: {clé: présente?}, resumes: {matin: genere_a, soir: genere_a}}` |

FastAPI tourne sans `/docs`, `/redoc` ni `/openapi.json`.

### 9.1 `GET /api/ecran`

**Paramètres**

| Paramètre | Valeurs | Défaut | Effet |
|---|---|---|---|
| `mode` | `auto`, `matin`, `soir` | `auto` | `auto` → `mode_du_moment()`. Toute autre valeur donne une erreur 400. |
| `ou` | `app`, `reveur`, `navigateur` | `navigateur` | Note `_vu[ou] = maintenant`, qui sert à `/api/affichage` et au capteur `binary_sensor.majournee_affichee` |
| `heure` | `HH:MM` | — | Simulation : collecte fraîche à cette heure-ci aujourd'hui, sans cache |
| `apercu_claude` | booléen | `false` | Avec `heure` : génération d'essai, non enregistrée mais **réelle** (elle consomme Claude) et hors budget |

**Réponse**

```json
{
  "mode": "matin" | "soir",
  "donnees": { … la collecte complète du §4.1, avec erreurs … },
  "resume": null | { "ok": true, "genere_a", "mode", "signature", "modules_choisis_a",
                     "lettre", "modules": [ {id, titre, texte, [artiste], [elements], [repli]} ],
                     "phrase_ecran_a" (matin) },
  "resume_indisponible": bool,
  "repli": ["tenue","depart"] | ["musique","demain"]
}
```

- `resume` n'est envoyé que s'il existe, si `ok` est vrai, et si `genere_a[:10] == donnees.maintenant[:10]` (même jour).
- **Cache** : `_donnees(mode)` répond avec la dernière collecte. Si elle a plus de `DUREE_CACHE_S = 60` s, une nouvelle collecte est lancée en arrière-plan, une seule à la fois par mode. Si le cache est vide, la collecte est synchrone.
- **Délai** : pas de délai côté serveur. La page abandonne au bout de **50 s** (`x.timeout = 50000`).
- **En-tête** : `Cache-Control: no-cache`, comme pour tout ce qui n'est pas `/polices/`.
- **Écran A** : il utilise `mode=matin` (`API = "matin"` quand `MODE === "focus"`).

### 9.2 `GET /api/pochette?c=<clé>`

| Point | Comportement |
|---|---|
| Clé | `c` = `donnees.maison.homepod.pochette`, les 12 caractères du SHA-1 de l'adresse Home Assistant |
| Cache serveur | `_pochettes`, une seule entrée. Si `c` est connue, l'image en mémoire est renvoyée. Sinon, elle est téléchargée depuis Home Assistant, le cache est vidé, puis on garde `{c: image}`. |
| Réponse | Les octets de l'image, avec le type MIME de Home Assistant (`image/jpeg` par défaut) |
| Rien en lecture | 404 « rien en lecture » |
| En-tête | Le code pose `Cache-Control: max-age=3600`, **mais le middleware le remplace ensuite par `no-cache`** (voir §12) |
| Délai | Celui de `httpx`, 30 s |
| Réaction de la page | `<img class="m-pochette" src="/api/pochette?c=…">` sans gestion d'erreur : une 404 donne une image cassée dans le cadre. Sans `homepod.pochette`, la page affiche un carré avec une icône de musique. |

### 9.3 Matin ou soir, et minuit

- `mode=auto` → `mode_du_moment()` → `soir` à partir de `[generation].soir` (16:30), sinon `matin`.
- À **00:00**, le mode repasse à `matin` : la page en `auto` affiche B avec les données du matin. Les résumés de la veille ne sont plus du jour, donc `resume` vaut `null` et « Résumé indisponible » s'affiche jusqu'à la génération du matin.
- La ligne du temps de C s'arrête à minuit (16 h à 24 h).
- Aucune règle particulière ne couvre la période de minuit jusqu'au coucher les nuits de week-end : le serveur affiche B (matin) sans résumé.

---

## 10. Configuration

### 10.1 `~/ma-journee/reglages.toml`

Le fichier est relu automatiquement quand sa date de modification change.

| Clé | Défaut dans le code | Valeur de l'exemple | Valeur sur le serveur | Effet | Si absente |
|---|---|---|---|---|---|
| `prenom` | `""` | `"Sacha"` | `"Sacha"` | Salutation de B et C ; prénom dans la consigne | Pas de prénom ; la consigne dit « la personne » |
| `fuseau` | `"America/Toronto"` | idem | idem | Toutes les heures | Toronto (même heure que Montréal) |
| `[collectes] recyclage`, `ordures`, `residus_alimentaires` | `[]` | `[]` | `["jeudi"]`, `["lundi"]`, `["jeudi"]` | Pastille de collecte, données envoyées à Claude, signature | Aucune collecte |
| `[collectes] <clé>_reference` | aucun | commentée | absente | Collecte une semaine sur deux | Toutes les semaines |
| `[reveil] lundi` … `dimanche` | `"07:15"` | 07:15 en semaine, 09:00 le week-end | idem | Repli si `input_datetime.majournee_reveil_<jour>` n'existe pas dans Home Assistant | 07:15, **week-end compris** |
| `[generation] avance_matin_min` | 30 | 30 | 30 | Début de la fenêtre de génération | 30 |
| `[generation] soir` | `"16:30"` | idem | idem | Bascule de B à C (`mode_du_moment`) | 16:30 |
| `[generation] modele` | `"haiku"` | idem | idem | `--model` | haiku |
| `[generation] effort` | `"low"` | idem | idem | `--effort` | low |
| `[generation] max_par_jour` | 16 | 16 | 16 | Budget du planificateur | 16 |
| `[presence] ip_iphone` | absente | `""` | réglée (valeur non reproduite ici) | Active la présence par Wi-Fi | Présence par `entites.personne` |
| `[presence] verifier_toutes_min` | 10 | 10 | 10 | Rythme de `presence.py` | 10 |
| `[sommeil] heures` | 8 | 8.0 | 8.0 | Repli si `input_number.majournee_duree_sommeil` est illisible (celui-ci vaut **7,5** dans Home Assistant) | 8 |
| `[sommeil] marge_avant_reveil_min` | 15 | 15 | 15 | Seulement dans le repli de `coucher_conseille` de `collecte.py` (`coucher_du_soir` a 15 en dur) | 15 |
| `[trajet] mode` | **`"voiture"`** | `"pied"` | `"pied"` | Calcul de la durée | voiture |
| `[trajet] vitesse_kmh` | 5 à pied, 15 sinon | 5 | 5 | Durée à pied ou à vélo | selon le mode |
| `[trajet] marge_depart_min` | 10 | 10 | 10 | Marge avant l'heure d'arrivée | 10 |
| `[trajet] region` | `"na"` | `"na"` | `"na"` | Région Waze | na |
| `[trajet] lieu_habituel` | aucun | Polytechnique Montréal, 2500 Chemin de Polytechnique | idem | Remplace un numéro de local ou un cours sans lieu | Lieu brut, ou pas de trajet |
| `[anniversaires] "Nom" = "MM-JJ"` | `{}` | exemple commenté | vide | Anniversaires à la main | Aucun |
| `[entites] meteo` | `""` | `weather.montreal_previsions` | idem | Prévisions et condition | Météo vide (erreur) |
| `[entites] meteo_temperature`, `meteo_humidite`, `meteo_cas`, `meteo_alertes` | `""` | `sensor.montreal_*` | idem | §3.3 | Champ `None` (0 pour les alertes) |
| `[entites] meteo_condition` | — | `sensor.montreal_condition_actuelle` | idem | **Lue par aucun code** | — |
| `[entites] personne` | `""` | `person.sacha_suffrin` | idem | Présence si le Wi-Fi est inactif ; historique de départ | — |
| `[entites] homepod` | `""` | `media_player.bedroom_bedroom` | idem | HomePod et pochette | Pas de lecture affichée |
| `[entites] purificateur` | `""` | `fan.bedroom_purificateur_d_air` | idem | Collecté, envoyé à Claude, **non affiché** | `None` |
| `[entites] imprimante_etat` | `""` | `sensor.a1mini_…_etat_de_l_impression` | idem | Événements d'absence | Pas d'événement d'impression |
| `[entites] imprimante_fin` | — | `sensor.a1mini_…_heure_de_fin` | idem | **Lue par aucun code** | — |
| `[entites] lumieres` | `[]` | 6 lumières `light.*` | idem | « Lumière restée allumée » | Aucune |
| `[entites] chambre_temperature`, `chambre_humidite`, `chambre_qualite_air` | `""` | `""` | `""` | Case Maison et écran A | La page montre l'air et la température extérieurs |

La présence n'est pas une variable d'environnement : l'entité `binary_sensor.majournee_presence` est écrite **en dur** dans `presence.py` et `automatisations.py`.

### 10.2 Variables d'environnement (noms seulement)

| Nom | Lu par | Rôle |
|---|---|---|
| `HA_URL` | `ha.py` | Adresse de Home Assistant |
| `HA_TOKEN` | `ha.py` | Jeton longue durée de Home Assistant |
| `GMAIL_ADRESSE` | `courriels.py` | Compte Gmail |
| `GMAIL_MOT_DE_PASSE_APPLI` | `courriels.py` | Mot de passe d'application |
| `ICAL_URL` | `agenda.py` | iCal secret de l'agenda principal |
| `ICAL_ANNIVERSAIRES_URL` | `agenda.py` | iCal des anniversaires (facultatif ; **absent** sur le serveur) |
| `CLAUDE_CODE_OAUTH_TOKEN` | `generation.py` | Jeton Claude Code (abonnement) |
| `MAJOURNEE_RACINE` | `config.py`, environnement du processus seulement | Racine (par défaut `~/ma-journee`) |
| `SERVEUR`, `HA_URL` | scripts `setup/` | Destination SSH, URL Home Assistant par défaut |

Les clés sont lues dans `.env`, puis dans l'environnement du processus (`Config.__getitem__`). `/sante` ne rapporte la présence que de `SECRETS` : `HA_TOKEN`, `GMAIL_MOT_DE_PASSE_APPLI`, `ICAL_URL`, `ICAL_ANNIVERSAIRES_URL`, `CLAUDE_CODE_OAUTH_TOKEN`. `HA_URL` et `GMAIL_ADRESSE` n'y figurent pas.

---

## 11. Déploiement et exploitation

### 11.1 `setup/deployer.sh`, étape par étape

1. `set -eu`. La destination est `SERVEUR` (par défaut `sacha@192.168.6.7`).
2. `rsync -a --delete --exclude __pycache__ --exclude '*.pyc' serveur/ → ~/ma-journee/app/`, ce qui supprime aussi les fichiers retirés du dépôt.
3. Par SSH :
   1. `cd ~/ma-journee` ;
   2. si `reglages.toml` n'existe pas, il est copié depuis `app/reglages.exemple.toml`. **Le fichier existant n'est jamais écrasé, ni `.env`.**
   3. si `venv/` n'existe pas : `python3 -m venv venv` ;
   4. `venv/bin/pip install -q -r app/requirements.txt` ;
   5. si le service est actif : `sudo -n systemctl restart majournee`, autorisé sans mot de passe par `/etc/sudoers.d/majournee`.

### 11.2 Service et journaux

| Besoin | Commande ou emplacement |
|---|---|
| Unité | `ExecStart=~/ma-journee/venv/bin/uvicorn majournee.app:app --host 192.168.6.7 --port 8765 --no-access-log`. `Restart=on-failure`, `RestartSec=10`. Durcissement : `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome=read-only`, `ReadWritePaths=/home/sacha/ma-journee`, `PrivateTmp`. |
| Redémarrer | `ssh sacha@192.168.6.7 sudo -n systemctl restart majournee` |
| État | `ssh sacha@192.168.6.7 systemctl status majournee` |
| Journaux du service | `journalctl -u majournee` : sortie de `logging` au niveau INFO. `httpx`, `httpcore`, `websockets` et `uvicorn.access` sont réduits à WARNING. |
| Journal des générations | `~/ma-journee/journal/generation.log` |
| Dépannage d'une source | `GET /api/donnees?mode=matin`, partie `erreurs` |
| Vérifier les accès | `cd ~/ma-journee/app && ~/ma-journee/venv/bin/python -m majournee.verifier` |
| Tester Claude | `python -m majournee.generation --test` |
| Démarrage automatique | **Le service est actuellement `disabled`** (actif, mais il ne redémarrera pas après un redémarrage du serveur). Il faut lancer `sudo systemctl enable majournee`. |

### 11.3 Ajouter ou retirer un module aujourd'hui

1. `serveur/majournee/generation.py`, `MODULES[mode]` : ajouter ou supprimer la ligne `"id": "description pour Claude"`. L'enum du schéma suit automatiquement.
2. Si le module dépend d'une donnée : ajouter sa règle dans `_disponibles()`. Sans règle, il n'est **pas disponible** et `valider` le rejette, sauf s'il est ajouté à l'ensemble `ok` des modules toujours disponibles.
3. Si la donnée n'existe pas encore : l'ajouter dans `sources/` et dans `collecte.collecter`, puis dans `_donnees_pour_claude`, faute de quoi Claude ne la voit pas. L'ajouter aussi à `signature()` si sa modification doit déclencher une génération.
4. `serveur/web/app.js`, `TITRES` : `id: [icône, "Titre"]`, avec une icône de `P`. Une mise en page particulière se fait dans `corpsModule()`.
5. Au besoin : `REPLI` et les listes de repli en dur de `rendreCases`.
6. `sh setup/deployer.sh`. La télé reprend `app.js` au prochain chargement, grâce à `no-cache`.

---

## 12. Écarts, ambiguïtés et manques

### 12.1 Écarts entre le serveur et la page

| Écart | Détail |
|---|---|
| Replis différents | Le serveur (`REPLI`) prévoit `tenue` et `depart` le matin, `musique` et `demain` le soir. La page, **sans résumé**, utilise d'autres listes en dur : `courriels`, `depart`, `tenue` le matin ; `demain`, `coucher` le soir. |
| Replis invisibles | Un repli `musique`, `souper` ou `idee_soiree` complété par `valider()` (titre et texte vides) ne rend rien, et sa case disparaît. Le soir, un jour calme, on peut donc n'avoir qu'**un seul** module à l'écran. |
| Limites de longueur | La consigne demande 22, 120, 330 et 130 caractères, mais `_court` coupe à 30, 150, 380 et 160. La page ajuste ensuite la taille du texte (lettre jusqu'à 20 px, grand titre jusqu'à 26 px) et coupe le reste à la dernière ligne qui tient. |
| Purificateur | Collecté et envoyé à Claude, mais jamais affiché. |
| `importants_par_defaut` | Utilisé par la page (repli de `courriels`) mais pas transmis à Claude. |
| Ligne du temps | Codée en dur dans la page : de 7 h à 21 h pour B, de 16 h à 24 h pour C. Le serveur n'en sait rien : `heures_jour` s'arrête à 21 h, et `heures_soir` va de 17 h à 23 h 59. |
| Écran A → B ou C | Le passage se fait 10 min après le **chargement** de la page, et non après l'heure de réveil. |
| Minuit | Le README dit que C dure « jusqu'à minuit ». Après minuit, la page affiche B (matin) **sans résumé** jusqu'à la génération du matin, alors que la fenêtre de coucher du week-end va jusqu'à 1 h 15. |

### 12.2 Anomalies dans le code

| Anomalie | Détail |
|---|---|
| Décorateur mal placé dans `app.py` | `@asynccontextmanager` décore `_publier_affichage` (une fonction ordinaire sans `yield`) au lieu de `demarrage`. Le fil fonctionne **par effet de bord** : l'appel construit le gestionnaire de contexte, qui exécute la boucle infinie dans le fil. `demarrage`, un générateur asynchrone non décoré, est passé directement à `lifespan`, ce que Starlette accepte. |
| En-tête de la pochette | `/api/pochette` pose `max-age=3600`, mais le middleware `sans_cache_pour_la_page` le remplace par `no-cache` : la pochette n'est jamais mise en cache par la télé. |
| Budget en mémoire | `_etat["nombre"]` est perdu à chaque redémarrage du service, qui peut donc dépasser 16 générations par jour. Le compteur augmente même quand `lancer` refuse parce qu'une génération est déjà en cours. Les générations manuelles ne sont pas comptées. |
| Tours trop fréquents | Si aucun résumé `matin` n'existe pour aujourd'hui (par exemple, retour à la maison seulement après 16 h 30), `_premiere_du_matin` reste vrai toute la journée. Le tour du planificateur s'exécute alors **toutes les 30 s** au lieu de 10 min, avec une collecte complète (Gmail, iCal, Home Assistant) pour la signature, dès que le résumé du soir a plus de 20 min. |
| Double collecte | Chaque tour qui génère collecte une fois pour la signature, puis une seconde fois dans `lancer`. |
| Régénérations toutes les 30 min | `generation.log` du 3 décembre montre une génération `matin` toutes les 30 min (14:17, 14:47, 15:17…) avec les mêmes modules (`courriels`, `tenue`). La signature change donc à chaque tour admissible (20 min, puis tour de 10 min). **Ce qui la fait changer n'est pas établi.** Candidats : les courriels non lus, `a_venir` qui se vide quand un événement se termine, ou `meteo_demain`. |
| Bascule figée par lien direct | Avec `majournee://matin` ou `majournee://soir`, la page ne bascule plus à 16 h 30. |
| Expression `colis` trop large | `ups` sans limite de mot correspond aussi à « groups », « startups », etc. |
| `apercu_claude` | Consomme une vraie génération hors budget, sans aucune protection côté serveur. |
| Aucune authentification sur l'API | Tout appareil du réseau local peut lancer `POST /api/generer`, qui ne passe ni par le budget, ni par la fenêtre, ni par la présence. |

### 12.3 Ce qui n'est pas défini ou repose sur une valeur en dur

| Élément | État |
|---|---|
| Régénération à l'arrivée | Le commentaire de `reglages.exemple.toml` (« régénérée à l'arrivée si elle a plus d'une heure ») et la docstring de `/api/generer` (`si_plus_vieux_que_min=60` « par Home Assistant ») la décrivent, mais **aucune automatisation n'appelle `/api/generer`**. Ce n'est pas implémenté. |
| Module `ambiance` | Il décrit « la scène « Soirée » lancée à l'arrivée », mais aucune scène n'est lancée par les automatisations et aucune donnée de scène n'est collectée. Il est pourtant toujours disponible : Claude ne peut qu'inventer son contenu, ce qui contredit « N'invente aucun fait ». |
| `etat/flux-atv.txt` | Présent sur le serveur, mentionné par aucun fichier du dépôt. Son rôle n'est pas défini. |
| Entités inutilisées | `entites.meteo_condition` et `entites.imprimante_fin` sont déclarées mais lues par aucun code. |
| Anniversaires | Ni `ICAL_ANNIVERSAIRES_URL` ni `[anniversaires]` ne sont remplis sur le serveur : le module `anniversaires` n'est jamais disponible. |
| Module `depart` | Indisponible tant que Waze renvoie une erreur 500. |
| Valeurs en dur | Ville « Montréal » dans la consigne ; 15 min d'endormissement dans `coucher_du_soir` et le capteur Home Assistant ; plages météo (21 h, 17 h–23 h 59, 6 h–10 h) ; 14 jours pour les anniversaires et dates spéciales ; Gmail (`MAX = 15`, `newer_than:1d`, `category:primary`) ; extraits (400 à la source, 200 pour Claude, 10 courriels) ; `DELAI_S = 90` ; `DUREE_CACHE_S = 60` ; constantes du planificateur ; seuil d'affichage de 90 s ; publication toutes les 30 s ; seuils de `tenueRepli` (0, 8, 15, 21 °C, pluie ≥ 40 %) ; regex des locaux et sigles de cours ; liste des fêtes. |
| Valeur par défaut de `trajet.mode` | `"voiture"` dans le code, `"pied"` dans l'exemple. |
| Réveil du week-end en repli | Le défaut du code est 07:15 pour **tous** les jours. Seul l'exemple met 09:00 le week-end. |
| Service au démarrage | `disabled` sur le serveur. |

### 12.4 Ce qui manque pour plus de profondeur et de continuité d'une génération à l'autre

Rien de ce qui suit n'existe dans le code : ce sont des manques constatés, pas des fonctions à supposer.

| Manque | Conséquence |
|---|---|
| **Pas de mémoire des textes** | Claude ne reçoit ni la lettre précédente ni le texte des modules précédents, seulement leurs identifiants. Il peut se répéter ou contredire ce qu'il a écrit 30 min plus tôt. Rien ne transmet non plus la lettre du matin au soir. |
| **Pas d'historique des jours** | Rien ne garde ce qui s'est passé hier ou les jours précédents (événements faits, courriels déjà mentionnés, morceaux déjà proposés, idées de souper déjà données). Les suggestions du soir peuvent revenir d'un jour à l'autre. |
| **Pas de suivi des courriels déjà signalés** | Un courriel non lu reste « important » à chaque génération pendant 24 h. Aucun identifiant de message n'est conservé. |
| **Pas de profil ni de préférences** | Hormis le prénom, la ville en dur et `lieu_habituel`, Claude ne sait rien des goûts, des habitudes ou des contraintes (régime, style musical, activités). |
| **Pas de visibilité sur les sources en panne** | `erreurs` est exclu : Claude ne distingue pas « aucun courriel » de « Gmail injoignable ». |
| **Pas de retour d'usage** | Rien n'indique à Claude si l'écran a été vu, combien de temps, ni à quel moment de la journée. |
| **Signature grossière** | Ses éléments ne disent pas à Claude **ce qui** a changé : il reçoit toutes les données à nouveau, sans différence mise en évidence. |
| **Rotation non garantie** | La variété des modules repose sur la consigne, sans aucun contrôle dans `valider`. |
| **Pas de tests automatisés** | Le dépôt ne contient aucun test unitaire pour `valider`, `_disponibles`, `signature` ou le planificateur. |

---

## 13. Corrections apportées (3 décembre 2026)

| Problème (§12) | Correction | Fichier |
|---|---|---|
| Une génération toutes les 30 min | **Cause** : après 2 h, Claude gardait souvent les mêmes modules. `modules_choisis_a` restait figé (6 h 45), donc chaque tour redemandait une rotation. **Correction** : `modules_choisis_a` repart à zéro après chaque demande de rotation (`varier`), même si Claude garde ses modules. | `generation.py` (`generer`) |
| Budget en mémoire, perdu au redémarrage, compté même sans génération | Le budget se compte dans `journal/generation.log` (lignes du jour, réussies ou non) avec `nombre_du_jour()`. | `generation.py`, `planificateur.py` |
| Tours toutes les 30 s l'après-midi sans résumé du matin | `_premiere_du_matin` ne s'applique plus qu'en mode `matin`. | `planificateur.py` |
| Double collecte | La collecte faite pour la signature est passée à `lancer(…, donnees=…)`. | `planificateur.py` |
| Pas de régénération à l'arrivée | Le planificateur repère le passage de « absent » à « présent » d'un tour à l'autre. Si le résumé a plus d'**1 h** (`RETOUR_SI_PLUS_VIEUX`), il lance la génération « retour à la maison ». Les règles de fenêtre, de budget et d'écart de 20 min s'appliquent toujours. | `planificateur.py` |
| Pas de mémoire entre les générations | Nouvelle section « MÉMOIRE » dans la consigne (`_memoire`, `_consigne_memoire`) : la lettre et les modules précédents du même écran et du même jour (heure, titre, texte, artiste), plus la lettre du matin pour le soir. S'y ajoutent les suggestions `musique`, `souper` et `idee_soiree` des **7** derniers jours, gardées dans `etat/suggestions.json` (sauf celles encore affichées), avec la consigne de proposer autre chose. | `generation.py` |
| Claude ne savait pas qu'une source était en panne | `sources_indisponibles` (les clés de `erreurs`) est envoyé à Claude, avec la consigne de ne pas en parler. | `generation.py` |
| Module `ambiance` sans donnée | Retiré de `MODULES`, `_disponibles` et `TITRES`. | `generation.py`, `app.js` |
| Replis invisibles (musique, souper, idée de soirée) et listes différentes entre serveur et page | `REPLI` ne contient plus que des modules que la page remplit avec les données seules. Matin : `tenue`, `depart`, `courriels`, `dates`, `anniversaires`. Soir : `demain`, `coucher`, `absence`, `dates`, `courriels`. `valider()` complète avec cette seule liste. La page n'a plus de listes en dur : elle prend les modules de Claude, puis ceux de `REPLI`, jusqu'à deux cases qui rendent quelque chose. | `generation.py`, `app.js` |
| Pochette jamais en cache | Le middleware ne pose `no-cache` que si la réponse n'a pas déjà son propre `Cache-Control` : la pochette garde `max-age=3600`. | `app.py` |
| Pochette en 404 : image cassée | `onerror` masque l'image. | `app.js` |
| `@asynccontextmanager` mal placé | Le décorateur est maintenant sur `demarrage`, et `_publier_affichage` redevient une fonction ordinaire. | `app.py` |
| Expression `colis` trop large | `ups` devient `\bups\b`. | `generation.py` |
| Défaut `trajet.mode` = voiture | Le défaut du code est maintenant `pied`, comme l'exemple. | `sources/trajet.py` |
| Réveil de repli 07:15 le week-end | Le défaut du code est 09:00 samedi et dimanche. | `sources/maison.py` |
| Entités inutilisées | `meteo_condition` et `imprimante_fin` sont retirées de l'exemple. | `reglages.exemple.toml` |
| `etat/flux-atv.txt` | C'était un identifiant de configuration Home Assistant (appairage de la télé) resté de l'installation. Il a été effacé du serveur. | serveur |

### Ce qui reste

| Point | État |
|---|---|
| Démarrage automatique du service | La règle sudo du serveur n'autorise que `restart`. Sacha doit lancer une fois `sudo systemctl enable majournee` sur le serveur. |
| Waze (erreur 500) | Problème externe : le module `depart` reste indisponible. |
| Anniversaires | Aucune source remplie (`ICAL_ANNIVERSAIRES_URL` ou `[anniversaires]`). |
| Après minuit les nuits de week-end | Non modifié : la page affiche B sans résumé jusqu'au matin. |
| API sans authentification sur le réseau local | Non modifiée (choix d'écoute LAN seulement). |
| Tests automatisés | Toujours absents. |
