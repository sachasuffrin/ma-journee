# Ma journée

Un écran d'information pour la télé de la chambre : il s'allume à votre réveil et quand vous rentrez, affiche votre
journée (agenda, météo, courriels importants, collectes, maison) et une petite lettre écrite par Claude. Rien n'est
interactif, et tout reste sur votre réseau local.

## Les écrans

| Écran | Quand | Contenu |
|---|---|---|
| **A** | les 10 premières minutes après le réveil | date, heure en très grand, prochain événement et compte à rebours, phrase de Claude, météo, air, collecte du jour |
| **B** (matin, ambre) | du réveil + 10 min jusqu'à 16 h 30 | lettre de Claude, ligne du temps 7 h – 21 h, deux modules choisis par Claude, case Maison |
| **C** (soir, violet) | de 16 h 30 à minuit | lettre du soir, ligne du temps 16 h – minuit avec le coucher conseillé, deux modules, case Maison |

B et C sont la même page (`?mode=matin` ou `?mode=soir`) ; sans mode, le serveur choisit selon l'heure.

## Comment ça marche, en bref

```
 Home Assistant (VM 192.168.4.81)            Serveur homelab (192.168.6.7)                 Télé (192.168.4.23)
 ─ réveils, sommeil, coucher                 ─ service « majournee » (port 8765,           ─ appli « Ma journée »
 ─ présence (iPhone, par le Wi-Fi)             réseau local seulement)                       (liens majournee://…)
 ─ météo, HomePod, purificateur,     ◄────►   ─ collecte : HA, Gmail, agenda, Waze   ◄────  ─ économiseur d'écran
   imprimante 3D, Waze                       ─ Claude Code (abonnement Pro, Haiku)          après 30 s 
 ─ 4 automatisations  ── Wake-on-LAN / Android TV Remote ────────────────────────────►    ─ page web plein écran
```

- **La page** se met à jour chaque minute sans se recharger. L'heure, la météo, le HomePod, les courriels et l'agenda
  viennent du serveur ; **lire ces données ne consomme aucun jeton Claude**.
- **Claude** (Claude Code en mode `-p`, sans aucun outil, modèle Haiku, effort faible) écrit la lettre et choisit
  deux modules. Il ne travaille que **quand vous êtes à la maison, de 30 min avant le réveil jusqu'au coucher** :
  - une première fois le matin, puis pour C à partir de 16 h 30 ;
  - toutes les 10 min, le serveur regarde si une information nouvelle est arrivée (courriel, événement, absence,
    météo de demain…) : si oui, Claude réécrit la lettre et garde ses modules, sauf urgence ;
  - au retour à la maison, si le texte a plus d'une heure, Claude le réécrit ;
  - toutes les 2 h, Claude est invité à changer de module (s'il garde les mêmes, la demande attend encore 2 h) ;
  - au moins 20 min entre deux générations, **16 par jour au plus** (comptées dans le journal des générations, même
    après un redémarrage).
- **Claude a de la mémoire** : à chaque génération, il reçoit ce qu'il a écrit plus tôt pour le même écran (et, le
  soir, sa lettre du matin), pour ne pas se répéter, ainsi que les morceaux, soupers et idées de soirée proposés les
  7 derniers jours (`~/ma-journee/etat/suggestions.json`), pour proposer autre chose. Il sait aussi quelles sources
  n'ont pas pu être lues, pour ne pas annoncer « aucun courriel » quand Gmail ne répond pas.
- **Muse remplit 11 autres modules** (tâches, échéances, rappels, focus, santé, checklist, temps libre, habitudes,
  objectif, messages, projet) en envoyant leur contenu au serveur (voir « Modules de Muse » plus bas). Claude ne les
  voit pas et ne les écrit jamais ; un envoi de Muse s'affiche en moins d'une minute, sans génération.
- **Si Claude ne répond pas** (limite atteinte, jeton expiré, réseau), la page affiche quand même les données
  (prochain événement, courriels importants par défaut) avec « Résumé indisponible », et l'erreur est notée dans
  `~/ma-journee/journal/generation.log` sur le serveur.

### Ce que fait Home Assistant

| Automatisation | Quand | Ce qu'elle fait |
|---|---|---|
| **Ma journée · réveil** | à l'heure de réveil du jour, si vous êtes à la maison | allume la télé (Wake-on-LAN) et ouvre l'écran A |
| **Ma journée · arrivée** | quand vous arrivez, entre le réveil et le coucher | allume la télé sur B ou C. Après le coucher : rien |
| **Ma journée · départ** | quand vous partez | éteint la télé |
| **Ma journée · coucher** | après l'heure du coucher, dès que Ma journée est à l'écran | éteint la télé (un film en cours n'est pas coupé : l’économiseur revient 30 s après, et c'est là qu'elle s'éteint) |

**Présence : par le Wi-Fi.** Home Assistant n'est joignable que sur le réseau local : hors de la maison, l'iPhone
ne peut pas lui signaler son départ. Le serveur vérifie donc toutes les 10 min si l'iPhone (adresse réservée dans eero,
`ip_iphone` dans `[presence]` de `reglages.toml`) répond sur le réseau : départ et retour sont vus en 0 à 10 min. Le
résultat s'affiche dans Home Assistant (« Sacha à la maison (Wi-Fi) », `binary_sensor.majournee_presence`, écrit
seulement quand il change) ; les automatisations et Claude s'en servent : **absent, Claude ne génère rien**. Sur
l'iPhone, l'adresse Wi-Fi privée doit rester **Fixe**.

Entre-temps, la télé reste allumée : après 30 s sans toucher la télécommande, **« Ma journée » s'affiche en
économiseur d'écran** ; n'importe quelle touche vous ramène là où vous étiez.

## Changer les réglages

### Heures de réveil, durée de sommeil, coucher

Dans Home Assistant (appli iPhone ou http://192.168.4.81) : **Paramètres → Appareils et services → Entrées** :

- **Réveil lundi** … **Réveil dimanche** : touchez l'heure pour la changer. La génération du matin (30 min avant),
  l'allumage de la télé et le coucher conseillé suivent tout seuls.
- **Durée de sommeil** (8 h par défaut) : l'**heure de coucher** (capteur « Heure de coucher ») se calcule seule :
  réveil du lendemain − durée de sommeil − 15 min pour s'endormir.

### Passage du matin au soir, rythme de Claude, collectes, trajets

Fichier `~/ma-journee/reglages.toml` sur le serveur (le service le relit tout seul, pas besoin de redémarrer) :

```bash
ssh -t sacha@192.168.6.7 nano ~/ma-journee/reglages.toml
```

| Section | Réglage | Effet |
|---|---|---|
| `[generation]` | `soir = "16:30"` | heure où l'écran passe de B à C (et première génération du soir) |
| | `avance_matin_min = 30` | génération du matin, X min avant le réveil |
| | `modele = "haiku"`, `effort = "low"` | modèle et effort de Claude (`sonnet`, `medium`… pour des textes plus soignés, plus coûteux) |
| | `max_par_jour = 16` | limite de générations par jour |
| `[modules]` | `matin = […]`, `soir = […]` | modules affichables, dans l'ordre de préférence (voir « Ajouter ou retirer un module ») |
| | `larges = ["taches", "focus_jour", "progression_objectif"]` | modules qui prennent 2 colonnes quand ils arrivent en premier (ils sont alors seuls à côté de Maison) |
| | `max_taches_affichees = 5` | places de la case Tâches normale (la version large en a 8) |
| `[collectes]` | `recyclage = ["jeudi"]`… | jours de collecte (`recyclage_reference = "AAAA-MM-JJ"` pour une collecte aux deux semaines) |
| `[trajet]` | `mode = "pied"`, `vitesse_kmh = 5`, `marge_depart_min = 10` | calcul de l'heure de départ |
| | `lieu_habituel` | lieu utilisé pour un cours (sigle de cours ou numéro de local) : Polytechnique |
| `[anniversaires]` | `"Maman" = "03-14"` | anniversaires, si l'agenda Google n'en fournit pas |
| `[entites]` | `chambre_temperature`, `chambre_humidite`, `chambre_qualite_air` | à remplir si vous ajoutez un capteur dans la chambre ; sinon la case Maison montre l'air extérieur |

Enregistrez avec **Ctrl + O** puis Entrée, quittez avec **Ctrl + X**.

L’économiseur d’écran (30 s) se règle sur la télé : Paramètres → Système → Ambient/Économiseur d'écran.

### Ajouter ou retirer un module

**Retirer un module ou changer l'ordre** : section `[modules]` de `~/ma-journee/reglages.toml`, sans redéployer ni
redémarrer (relue à chaque génération et à chaque affichage) :

```toml
[modules]
matin = ["courriels", "depart", "tenue", "anniversaires", "dates", "taches", "focus_jour"]
soir = ["musique", "demain", "coucher", "absence", "courriels", "reste_soiree", "souper", "colis",
        "preparer_demain", "idee_soiree", "dates", "taches", "temps_libre"]
larges = ["taches", "focus_jour", "progression_objectif"]
max_taches_affichees = 5
```

- Claude ne choisit que parmi ses modules présents dans la liste, dans cet ordre ; les modules de repli suivent aussi
  cet ordre. Un module absent de la liste n'est plus jamais affiché.
- Les modules de Muse présents dans la liste et qui ont des données passent **avant** ceux de Claude, dans l'ordre de
  la liste. Deux cases à côté de Maison, une seule si la première est large.
- Un identifiant inconnu ou en double est ignoré (ligne WARNING dans le journal du service). Une liste vide reprend
  la liste par défaut. Sans section `[modules]` : tous les modules de Claude, puis les 11 modules de Muse
  (`temps_libre` le soir seulement).

**Ajouter un module de Claude** : dans le code, à deux endroits (dossier `serveur/` de ce dossier) :

1. `majournee/generation.py`, dictionnaire `MODULES` : une ligne par module, avec la phrase qui explique à Claude
   quand le choisir, pour le matin et pour le soir. Pour **retirer** un module, supprimez sa ligne.
   Un module qui dépend de données (courriels, départ, absence…) a aussi sa règle dans `_disponibles()` : Claude ne
   peut pas le choisir si la donnée manque.
2. `web/app.js`, tableau `TITRES` : l'icône et le titre affichés. Un module simple (un titre et un texte, comme
   « Idée de souper ») n'a besoin de rien d'autre ; une mise en page particulière se fait dans `corpsModule()`.

Puis envoyez le code sur le serveur :

```bash
sh setup/deployer.sh
```

Puis ajoutez son identifiant aux listes de `[modules]` si elles sont réglées.

Les jours calmes, Claude choisit **tenue + départ** le matin et **musique + demain** le soir. Si un module manque
(Claude n'a pas répondu, ou un module ne peut rien afficher), la page complète avec les modules de repli, qui se
remplissent avec les données seules : courriels, départ, tenue, anniversaires, dates le matin ; demain, coucher,
absence, courriels, dates le soir (`REPLI` dans `generation.py`, dans l'ordre de la liste `[modules]`).

### Modules de Muse

Muse (l'agent personnel de Sacha) envoie le contenu complet d'un module ; chaque envoi **remplace** le fichier
`~/ma-journee/etat/<module>.json` sur le serveur. Pour vider un module, Muse envoie une liste vide.

```
POST http://192.168.6.7:8765/api/etat/<module>      (alias : POST /api/taches pour le module taches)
En-têtes : X-Majournee-Token: <jeton>   Content-Type: application/json
Corps    : le JSON du module, 64 Ko au plus
```

- Le jeton est la valeur de `MAJOURNEE_PUSH_TOKEN` dans `~/ma-journee/.env` (à ajouter soi-même ; sans cette clé,
  tout envoi est refusé). Seul cet envoi demande un jeton ; la lecture (`/api/ecran`, champ `donnees.muse`) n'en
  demande pas, comme le reste de la page.
- Réponses : **200** le fichier tel qu'il est enregistré (normalisé), **401** jeton absent ou faux (sans détail),
  **404** module inconnu (ou tâche inconnue pour un envoi partiel), **400** JSON illisible ou date invalide,
  **413** plus de 64 Ko.
- **Modules du jour** (`taches`, `prochaine_echeance`, `rappels`, `focus_jour`, `sante_jour`, `temps_libre`,
  `habitudes`, `messages_a_traiter`) : champ `"date"` obligatoire, égal à aujourd'hui (heure de Montréal) ; ils
  disparaissent le lendemain. **Modules persistants** (`checklist`, `progression_objectif`, `projet_en_cours`) : sans
  date, ils restent jusqu'au prochain envoi.
- Tâches : titre coupé à 60 caractères avec « … », priorité 1, 2 ou 3, statut `a_faire` ou `faite`. Cocher une
  seule tâche : `{"id": "…", "statut": "faite"}`. **Report** : au premier accès du jour, le serveur reprend tout seul
  les tâches non faites du dernier jour (`reportee: true`, `reportee_de` = date d'origine, `genere_par:
  "serveur-report"`) et retire les faites. Le soir, la case Tâches disparaît quand tout est fait.
- Recoupements : Temps libre remplace Idée de soirée et Musique ; une personne de Messages à traiter est retirée de
  la case Courriels (casse et espaces ignorées).
- Les données de Muse ne vont jamais à Claude : ni dans la consigne, ni dans la signature (un envoi ne déclenche pas
  de génération), ni dans `etat/suggestions.json`.

## Relancer un résumé

```bash
curl -X POST "http://192.168.6.7:8765/api/generer?mode=auto"
```

`mode=matin` ou `mode=soir` pour forcer un écran. Cela compte comme une génération.

**Mode test** (temporaire) : une section `[test]` dans `reglages.toml` avec `actif = true` met le planificateur en
pause (`planificateur_pause = true`), lève la limite du jour (`max_par_jour = 0`, illimité) et impose
`delai_generations_s` secondes entre la fin d'une génération manuelle et la suivante. Remettre `actif = false` (ou
retirer la section) rend le rythme normal : rien d'autre ne change.

## Tester une autre heure

Dans un navigateur sur le réseau local :

- `http://192.168.6.7:8765/?mode=matin&heure=09:30` : l'écran B comme s'il était 9 h 30 (sans nouvelle lettre) ;
- ajoutez `&apercu_claude=1` pour que Claude écrive une lettre d'essai pour cette heure (rien n'est enregistré,
  compte comme une génération) ;
- `?mode=focus` : l'écran A.

## Renouveler le jeton Claude

Le jeton de `claude setup-token` dure **un an**. Quand il expire, la page affiche « Résumé indisponible » et le
journal indique « 401 » ou « OAuth ». Pour le renouveler :

```bash
sh setup/relier-claude.sh
```

Ouvrez le lien affiché, autorisez, collez le **code** de la page : le script retrouve le jeton tout seul, le teste et
l'enregistre (vous n'avez rien à recopier).

## Les secrets

Tous dans `~/ma-journee/.env` sur le serveur (lisible seulement par votre compte), jamais dans ce dossier :

| Secret | Pour le changer |
|---|---|
| Jeton Home Assistant | `sh setup/enregistrer-jeton-ha.sh` |
| Mot de passe d'application Gmail | `sh setup/gmail-mot-de-passe.sh` |
| Adresse iCal secrète, adresse Gmail | `sh setup/enregistrer-secrets.sh` |
| Jeton Claude | `sh setup/relier-claude.sh` |

Vérifier que tout répond : `ssh sacha@192.168.6.7 'cd ~/ma-journee/app && ~/ma-journee/venv/bin/python -m majournee.verifier'`

## En cas de problème

| Symptôme | Où regarder |
|---|---|
| « Ma journée ne répond pas » sur la télé | le service : `ssh sacha@192.168.6.7 systemctl status majournee` |
| « Résumé indisponible » | `ssh sacha@192.168.6.7 tail ~/ma-journee/journal/generation.log` |
| La télé ne s'allume pas | Home Assistant → Automatisations → l'automatisation → **Traces** ; vérifier que le mode énergie de la télé permet le réveil par le réseau |
| La télé ne s'éteint pas en partant, ne s'allume pas en arrivant | Home Assistant → « Sacha à la maison (Wi-Fi) » doit passer à « Absent » dans les 10 min après votre départ. Sinon, vérifier sa réservation dans eero et son adresse Wi-Fi privée (**Fixe**) |
| La télé se rallume seule la nuit | l'**Allumage programmé** du menu Énergie de la télé doit rester désactivé (le réveil passe par le réseau) |
| Une info manque à l'écran | `http://192.168.6.7:8765/api/donnees?mode=matin` : la partie `erreurs` dit quelle source a échoué |

## Les fichiers

| Où | Quoi |
|---|---|
| `serveur/majournee/` | le service : `collecte.py` (toutes les données), `sources/` (une source par fichier), `generation.py` (Claude), `planificateur.py` (quand Claude travaille), `muse.py` (modules de Muse : formats, report des tâches), `app.py` (le service web) |
| `serveur/web/` | la page de la télé (HTML, CSS, JavaScript, polices Outfit et Fraunces sous licence OFL) |
| `serveur/majournee/installer_ha.py`, `automatisations.py` | créent les réglages et les automatisations de Home Assistant (relançables sans doublon) |
| `serveur/systemd/majournee.service` | le service systemd |
| `android/` | l'appli télé (WebView + économiseur d'écran) |
| `setup/` | scripts : déploiement, installation du service, saisie des secrets |
| `design/` | les maquettes A, B, C |
| `donnees/` | fichiers Info-collectes de la Ville de Montréal |
| `~/ma-journee/` (serveur) | `.env`, `reglages.toml`, `app/` (copie du code), `venv/`, `etat/` (derniers résumés, suggestions des 7 derniers jours, modules de Muse), `journal/` |

Mettre à jour le serveur après une modification : `sh setup/deployer.sh` (le service redémarre tout seul).
Recompiler l'appli télé : dans `android/`, `JAVA_HOME=/opt/homebrew/opt/openjdk@17 ./gradlew assembleDebug`, puis
`adb install -r app/build/outputs/apk/debug/app-debug.apk` (débogage sans fil actif).

## Tout désinstaller

1. **Home Assistant** (http://192.168.4.81) :
   - Paramètres → Automatisations : supprimez les 4 « Ma journée · … » ;
   - Paramètres → Appareils et services → Entrées : supprimez « Réveil lundi » … « Réveil dimanche », « Durée de
     sommeil » et « Heure de coucher » ;
   - Paramètres → Appareils et services : supprimez **Waze Travel Time** (« Ma journée (trajets) ») et **Wake on LAN** ;
   - votre profil → Sécurité : révoquez le jeton « Ma journée ».
2. **Serveur** :
   ```bash
   ssh -t sacha@192.168.6.7 'sudo systemctl disable --now majournee && sudo rm /etc/systemd/system/majournee.service /etc/sudoers.d/majournee && sudo systemctl daemon-reload && rm -rf ~/ma-journee ~/.local/bin/claude ~/.local/share/claude ~/.claude ~/.claude.json'
   ```
3. **Télé** : Paramètres → Applis → Ma journée → Désinstaller. Pour remettre les réglages d'avant (économiseur,
   veille après 20 min, « Rester activé ») : les commandes sont dans
   `~/cleanyourtv/backup/20261028-131646/reglages-avant-majournee.txt`, à passer avec
   `~/cleanyourtv/work/tv --batch < ce-fichier` (débogage sans fil actif). Le mode énergie se remet dans les
   paramètres de la télé.
4. **Google** : supprimez le mot de passe d'application « Ma journée » (myaccount.google.com/apppasswords) et, si vous
   voulez, réinitialisez l'adresse iCal secrète de l'agenda. **Claude** : le jeton peut être révoqué dans les
   paramètres de votre compte Claude.
