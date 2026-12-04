/* Ma journée : affichage seul, aucune interaction. Mode par l'adresse : ?mode=focus (écran A), matin (B), soir (C).
   Données : /api/ecran, relues chaque minute sans recharger la page. */
(function () {
  "use strict";

  var params = new URLSearchParams(location.search);
  // focus (écran A), matin (B), soir (C) ou auto : le serveur choisit B ou C selon l'heure.
  var MODE = params.get("mode") || "auto";
  var API = MODE === "focus" ? "matin" : MODE;
  var AFFICHE = MODE === "auto" ? "matin" : MODE;   // l'écran réellement dessiné
  var OU = params.get("ou") || "navigateur";   // app, reveur (économiseur d'écran) ou navigateur
  // Simulation pour les tests : ?heure=09:30 fait comme s'il était 9 h 30 aujourd'hui (le temps continue de passer).
  var SIMULE = params.get("heure"), DECALAGE = 0;
  if (SIMULE && /^\d{1,2}:\d{2}$/.test(SIMULE)) {
    var cible = new Date(); cible.setHours(+SIMULE.split(":")[0], +SIMULE.split(":")[1], 0, 0);
    DECALAGE = cible.getTime() - Date.now();
  } else SIMULE = null;
  window.maintenantSimule = function () { return new Date(Date.now() + DECALAGE); };
  var DEBUT = Date.now();
  var dernier = null;

  var JOURS = ["dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"];
  var MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];

  var P = {
    nuage: "M7 18h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6.1 11.5 3.5 3.5 0 0 0 7 18z",
    soleil: "M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4",
    pluie: "M7 15h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6.1 8.5 3.5 3.5 0 0 0 7 15zM9 18l-1 3M13 18l-1 3M17 18l-1 3",
    neige: "M7 15h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6.1 8.5 3.5 3.5 0 0 0 7 15zM8 19h.01M12 19h.01M16 19h.01M10 22h.01M14 22h.01",
    lune: "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z",
    air: "M3 8h11a3 3 0 1 0-3-3M3 12h15a3 3 0 1 1-3 3M3 16h7",
    thermo: "M14 14.8V4a2 2 0 1 0-4 0v10.8a4 4 0 1 0 4 0z",
    bac: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
    courriel: "M5 5h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zm-2 2 9 6 9-6",
    depart: "M6 4h12a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM4 11h16M8 18v3M16 18v3",
    maison: "M3 11l9-7 9 7M5 10v10h14V10",
    musique: "M9 18V5l11-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zm11-2a3 3 0 1 1-6 0 3 3 0 0 1 6 0z",
    agenda: "M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM3 10h18M8 3v4M16 3v4",
    cadeau: "M20 12v9H4v-9M2 7h20v5H2zM12 22V7M12 7H7.5a2.5 2.5 0 0 1 0-5C11 2 12 7 12 7zM12 7h4.5a2.5 2.5 0 0 0 0-5C13 2 12 7 12 7z",
    etoile: "M12 2l3 7 7 .6-5.3 4.6 1.6 7L12 17.8 5.7 21.2l1.6-7L2 9.6 9 9z",
    tenue: "M8 3l4 2 4-2 5 4-3 3-2-1v12H8V9l-2 1-3-3z",
    colis: "M21 8l-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8",
    souper: "M7 2v20M4 2v6a3 3 0 0 0 6 0V2M17 2c-2 0-3 3-3 6s1 4 3 4v10",
    lit: "M3 18V6M3 13h18v5M21 13a4 4 0 0 0-4-4h-7v4M7 11a2 2 0 1 0 0-.01",
    film: "M4 4h16v16H4zM8 4v16M16 4v16M4 8h4M4 12h4M4 16h4M16 8h4M16 12h4M16 16h4",
    lampe: "M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.8.8 1 1.5 1 2.5h6c0-1 .2-1.7 1-2.5A6 6 0 0 0 12 3z",
    horloge: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2",
    etincelle: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z",
    // Modules de Muse (design/nouveaux-modules.html)
    "case": "M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z",
    coche: "M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zM8 12l3 3 5-6",
    sablier: "M6 3h12M6 21h12M7 3v3l5 6 5-6V3M7 21v-3l5-6 5 6v3",
    cloche: "M6 9a6 6 0 0 1 12 0c0 6 2.5 8 2.5 8h-17S6 15 6 9zM10 20.5a2 2 0 0 0 4 0",
    cible: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 12h.01",
    coeur: "M12 20s-7.5-4.5-9.2-9.3A4.8 4.8 0 0 1 12 7a4.8 4.8 0 0 1 9.2 3.7C19.5 15.5 12 20 12 20z",
    liste: "M10 6h10M10 12h10M10 18h10M4 6l1.5 1.5L8 5M4 12l1.5 1.5L8 11M4 18l1.5 1.5L8 17",
    flamme: "M12 22a7 7 0 0 0 7-7c0-4.5-3.5-6.5-4.5-11-2 1.5-3.5 4-3.5 6.5-1-.8-1.8-2-2-3.5C7 9.5 5 12 5 15a7 7 0 0 0 7 7z",
    montee: "M3 17l6-6 4 4 8-8M15 7h6v6",
    bulle: "M21 12a8 8 0 0 1-11.7 7.1L4 20l1-4.6A8 8 0 1 1 21 12z",
    dossier: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"
  };

  function ic(nom, taille, cls, couleur) {
    return '<svg class="ic ' + (cls || "") + '" width="' + taille + '" height="' + taille + '" viewBox="0 0 24 24" aria-hidden="true"' +
      (couleur ? ' style="color:' + couleur + '"' : "") + '><path d="' + P[nom] + '"/></svg>';
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
  }
  function $(id) { return document.getElementById(id); }
  function date(iso) { return iso ? new Date(iso) : null; }
  function hm(d) { return d.getHours() + ":" + ("0" + d.getMinutes()).slice(-2); }                 // 7:12, 13:45
  function hq(d) { return d.getHours() + " h" + (d.getMinutes() ? " " + ("0" + d.getMinutes()).slice(-2) : ""); }  // 13 h 45
  function grandeDate(d) { var j = JOURS[d.getDay()]; return j.charAt(0).toUpperCase() + j.slice(1) + " " + d.getDate() + " " + MOIS[d.getMonth()]; }
  function titreCourt(t) {
    // « MTH1008 • Cours C08 – Algèbre linéaire » → « Algèbre linéaire » ; « INF1007 • Laboratoire L03 » → « Laboratoire L03 »
    t = String(t || "").replace(/^[A-Z]{3,4}\d{4}[A-Z]?\s*[•·\-]\s*/, "");
    var i = t.indexOf(" – ");
    t = i > 0 ? t.slice(i + 3) : t;
    return t.replace(/\s*\([^)]*\)\s*$/, "");   // « Laboratoire L03 (jeudi) » → « Laboratoire L03 »
  }
  function deb(e) { return date(e.debut); }
  function minuscule(s) { return s.charAt(0).toLowerCase() + s.slice(1); }

  /* ---------- Mise à l'échelle : la page est dessinée en 1280×720 ---------- */
  function echelle() {
    var s = Math.min(window.innerWidth / 1280, window.innerHeight / 720);
    var sc = $("scene");
    sc.style.transform = "scale(" + s + ")";
    sc.style.left = Math.max(0, (window.innerWidth - 1280 * s) / 2) + "px";
    sc.style.top = Math.max(0, (window.innerHeight - 720 * s) / 2) + "px";
  }

  /* ---------- Météo ---------- */
  function iconeMeteo(cond, nuit) {
    cond = cond || "";
    if (/neige/.test(cond)) return "neige";
    if (/pluie|averse|orage/.test(cond)) return "pluie";
    if (nuit) return "lune";
    if (/ensoleill|dégagé/.test(cond)) return "soleil";
    return "nuage";
  }
  function couleurAir(q) { return q === "bonne" ? "#7FD4A0" : q === "moyenne" ? "#F2B45A" : "#F28B82"; }
  function capitale(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }

  /* ---------- Collectes ---------- */
  function collecteTexte(d, mode) {
    var c = d.collectes || {};
    if (mode === "soir") {
      var demain = c.demain || [];
      return demain.length ? "Sortir " + demain.map(minuscule).join(" et ") : null;
    }
    var auj = c.aujourdhui || [];
    return auj.length ? auj.map(function (n, i) { return i ? minuscule(n) : n; }).join(" et ") + " aujourd’hui" : null;
  }

  /* ---------- Écran A ---------- */
  function rendreFocus(e) {
    var d = e.donnees, r = e.resume, m = d.meteo || {}, maintenant = window.maintenantSimule();
    $("f-date").textContent = grandeDate(maintenant);
    $("f-heure").textContent = hm(maintenant);
    var p = d.agenda && d.agenda.prochain;
    if (p && !p.journee_entiere) {
      var t = deb(p);
      $("f-prochain").innerHTML = "Prochain&nbsp;: " + esc(minuscule(titreCourt(p.titre))) + " à " + esc(hq(t)).replace(/ /g, "&nbsp;");
      var min = Math.round((t - maintenant) / 60000);
      $("f-dans").textContent = min > 0 ? "dans " + (min >= 60 ? Math.floor(min / 60) + " h " + ("0" + (min % 60)).slice(-2) : min + " min") : "maintenant";
      $("f-prochain").hidden = false; $("f-dans").hidden = false;
    } else { $("f-prochain").hidden = true; $("f-dans").hidden = true; }
    var ph = $("f-phrase");
    if (r && r.phrase_ecran_a) { ph.textContent = r.phrase_ecran_a; ph.className = "f-phrase"; ph.hidden = false; }
    else { ph.textContent = "Résumé indisponible"; ph.className = "f-phrase discret"; ph.hidden = false; }

    var bas = [];
    if (m.actuel && m.actuel.temperature != null)
      bas.push("<span>" + ic(iconeMeteo(m.actuel.condition), 24) + "Extérieur " + m.actuel.temperature + "°" +
        (m.aujourdhui && m.aujourdhui.max != null ? " · max " + m.aujourdhui.max + "°" : "") + "</span>");
    if (m.air_exterieur) bas.push("<span>" + ic("air", 24) + "Air&nbsp;: " + esc(m.air_exterieur.qualite) + "</span>");
    var ch = (d.maison || {}).chambre || {};
    if (ch.temperature != null) bas.push("<span>" + ic("thermo", 24) + "Chambre " + ch.temperature + "°" + (ch.humidite != null ? " · " + ch.humidite + "&nbsp;%" : "") + "</span>");
    else if (m.actuel && m.actuel.humidite != null) bas.push("<span>" + ic("thermo", 24) + "Humidité " + m.actuel.humidite + "&nbsp;%</span>");
    var col = collecteTexte(d, "matin");
    if (col) bas.push('<span class="accent">' + ic("bac", 24) + esc(col) + "</span>");
    $("f-bas").innerHTML = bas.join("");
  }

  /* ---------- En-tête B/C ---------- */
  function rendreEntete(d, mode) {
    var maintenant = window.maintenantSimule(), m = d.meteo || {};
    $("j-heure").textContent = hm(maintenant);
    $("j-date").textContent = grandeDate(maintenant);
    $("j-bonjour").textContent = (mode === "soir" ? "Bonsoir " : "Bonjour ") + (d.prenom || "");
    var col = collecteTexte(d, mode), pc = $("j-collecte");
    if (col) { pc.innerHTML = ic("bac", 22) + esc(col); pc.hidden = false; } else pc.hidden = true;
    var html = "";
    if (mode === "soir") {
      var soir = m.ce_soir, demain = m.demain;
      var t = soir && soir.min != null ? soir.min : m.actuel && m.actuel.temperature;
      if (t != null) html = ic("lune", 44) + "<div><b>" + t + "°</b><small>Ce soir" + (demain && demain.max != null ? " · demain " + demain.max + "°" : "") + "</small></div>";
    } else if (m.actuel && m.actuel.temperature != null) {
      html = ic(iconeMeteo(m.aujourdhui && m.aujourdhui.condition || m.actuel.condition), 46) + "<div><b>" + m.actuel.temperature + "°</b><small>Extérieur" +
        (m.aujourdhui && m.aujourdhui.max != null ? " · max " + m.aujourdhui.max + "°" : "") + "</small></div>";
    }
    $("j-meteo").innerHTML = html;
    $("j-meteo").hidden = !html;
  }

  /* ---------- Lettre ---------- */
  function rendreLettre(e) {
    var p = $("j-lettre"), r = e.resume, d = e.donnees;
    if (r && r.lettre) { p.textContent = r.lettre; p.className = ""; }
    else {
      var pr = d.agenda && d.agenda.prochain, t = "Résumé indisponible.";
      if (pr) t += " Prochain : " + titreCourt(pr.titre) + " à " + hq(deb(pr)) + ".";
      p.textContent = t; p.className = "discret";
    }
    ajuster(p, 20);
  }

  /* Réduit la taille d'un texte (jusqu'à min px) tant qu'il dépasse de son cadre. */
  function ajuster(el, min) {
    el.style.fontSize = "";
    var cadre = el.parentNode, taille = parseFloat(getComputedStyle(el).fontSize);
    while (cadre.scrollHeight > cadre.clientHeight + 1 && taille > min) { taille -= 1; el.style.fontSize = taille + "px"; }
  }

  /* ---------- Ligne du temps ---------- */
  function rendreLigneTemps(d, mode) {
    var debutH = mode === "soir" ? 16 : 7, finH = mode === "soir" ? 24 : 21, pas = 2;
    var maintenant = window.maintenantSimule(), jour = new Date(maintenant); jour.setHours(0, 0, 0, 0);
    var t0 = jour.getTime() + debutH * 3600e3, t1 = jour.getTime() + finH * 3600e3, LARG = 1168;
    function x(t) { return Math.max(0, Math.min(1, (t - t0) / (t1 - t0))) * LARG; }
    // Chaque étiquette est centrée sur son heure, sur la même échelle que le curseur (la première et la dernière
    // restent dans le cadre : alignées à gauche et à droite).
    var etiquettes = [];
    for (var h = debutH; h <= finH; h += pas) {
      var cote = h === debutH ? " debut" : h === finH ? " fin" : "";
      etiquettes.push('<span class="' + cote.trim() + '" style="left:' + x(jour.getTime() + h * 3600e3) + 'px">' + (h === 24 ? "minuit" : h + "h") + "</span>");
    }
    $("lt-heures").innerHTML = etiquettes.join("");
    var html = ['<div class="lt-axe"></div>'];
    var evs = ((d.agenda && d.agenda.aujourdhui) || []).filter(function (ev) {
      return !ev.journee_entiere && date(ev.fin).getTime() > t0 && deb(ev).getTime() < t1;
    }).map(function (ev) {
      return { ev: ev, a: deb(ev).getTime(), b: date(ev.fin).getTime() };
    }).sort(function (p, q) { return p.a - q.a; });
    // Chaque événement est placé exactement sur ses heures. Ceux qui se chevauchent se partagent la hauteur
    // (deux rangées d'une ligne) au lieu de se pousser les uns les autres.
    var groupe = [], finGroupe = 0;
    function placerGroupe() {
      var rangs = [];
      groupe.forEach(function (p) {
        var r = 0;
        while (r < rangs.length && rangs[r] > p.a) r++;
        if (r >= 2) r = rangs[0] <= rangs[1] ? 0 : 1;   // au-delà de deux : la rangée qui se libère le plus tôt
        rangs[r] = Math.max(rangs[r] || 0, p.b);
        p.rang = r;
      });
      groupe.forEach(function (p) { p.demi = rangs.length > 1; });
      groupe = [];
    }
    evs.forEach(function (p) {
      if (groupe.length && p.a >= finGroupe) placerGroupe();
      groupe.push(p);
      finGroupe = groupe.length === 1 ? p.b : Math.max(finGroupe, p.b);
    });
    placerGroupe();
    evs.forEach(function (p) {
      var g = x(p.a) + 2, l = Math.max(6, x(p.b) - x(p.a) - 4);
      var encours = p.a <= maintenant && maintenant < p.b;
      var heures = hm(deb(p.ev)) + (!p.demi && l >= 150 && p.b - p.a > 45 * 60e3 ? " – " + hm(date(p.ev.fin)) : "");
      html.push('<div class="lt-ev' + (p.demi ? " demi" : "") + '" style="left:' + g + "px;width:" + l + "px" +
        (p.demi ? ";top:" + (4 + p.rang * 39) + "px" : "") + '"><span' + (encours ? ' class="encours"' : "") + ">" +
        heures + "</span><b>" + esc(titreCourt(p.ev.titre)) + "</b></div>");
    });
    if (mode === "soir" && d.coucher_conseille) {
      var c = date(d.coucher_conseille).getTime();
      if (c > t0 && c <= t1) {
        html.push('<div class="lt-coucher" style="left:' + x(c) + 'px"></div>');
        html.push('<div class="lt-coucher-txt" style="left:' + Math.max(0, x(c) - 312) + 'px"><span>' + hm(date(d.coucher_conseille)) + " · </span><b>Coucher conseillé</b></div>");
      }
    }
    var n = maintenant.getTime();
    if (n >= t0 && n <= t1) html.push('<div class="lt-maintenant" style="left:' + x(n) + 'px"></div>');
    $("lt-piste").innerHTML = html.join("");
  }

  /* ---------- Modules choisis par Claude ---------- */
  var TITRES = {
    courriels: ["courriel", "Courriels importants", "Courriels à traiter"], depart: ["depart", "Heure de départ"],
    tenue: ["tenue", "Conseil tenue"], anniversaires: ["cadeau", "Anniversaires"], dates: ["etoile", "Dates spéciales"],
    musique: ["musique", "Musique pour la soirée"], demain: ["agenda", "Demain"], coucher: ["lit", "Heure de coucher"],
    absence: ["maison", "Pendant ton absence"], reste_soiree: ["horloge", "Reste de la soirée"], souper: ["souper", "Idée de souper"],
    colis: ["colis", "Colis livré"], preparer_demain: ["agenda", "Préparer demain"], idee_soiree: ["film", "Idée de soirée"],
    // Modules de Muse : leur contenu vient de donnees.muse (fichiers d'état poussés par Muse), jamais de Claude.
    taches: ["coche", "Tâches du jour"], prochaine_echeance: ["sablier", "Prochaine échéance"], rappels: ["cloche", "Rappels"],
    focus_jour: ["cible", "Focus du jour"], sante_jour: ["coeur", "Santé du jour"], checklist: ["liste", "Checklist"],
    temps_libre: ["lampe", "Temps libre"], habitudes: ["flamme", "Habitudes"], progression_objectif: ["montee", "Objectif en cours"],
    messages_a_traiter: ["bulle", "Messages à traiter"], projet_en_cours: ["dossier", "Projet en cours"]
  };
  var MUSE = { taches: 1, prochaine_echeance: 1, rappels: 1, focus_jour: 1, sante_jour: 1, checklist: 1, temps_libre: 1,
    habitudes: 1, progression_objectif: 1, messages_a_traiter: 1, projet_en_cours: 1 };

  /* ---------- Rendu des modules de Muse ---------- */
  // 1 240, 2,7 : séparateur de milliers insécable, virgule décimale.
  function nombre(n) {
    var r = Math.round(n * 10) / 10, neg = r < 0, a = Math.abs(r), e = Math.floor(a), d = Math.round((a - e) * 10);
    var t = String(e).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
    return (neg ? "−" : "") + t + (d ? "," + d : "");
  }
  function avecUnite(n, u) { return nombre(n) + (u ? "\u00a0" + u : ""); }
  function pluriel(n, un, plusieurs) { return n + " " + (n > 1 ? plusieurs : un); }
  function plus(n) { return '<span class="c-plus">+ ' + pluriel(n, "autre", "autres") + "</span>"; }
  function rang(texte, fait, droite, icone) {
    return '<div class="c-rang' + (fait ? " fait" : "") + '">' + (icone === false ? "" : ic(fait ? "coche" : "case", 22)) +
      '<span class="c-rang-t">' + esc(texte) + "</span>" + (droite || "") + "</div>";
  }
  // Une liste qui garde « places » lignes : au-delà, la dernière place devient « + N autres ».
  function liste(elements, places, ligne) {
    var h = [], n = elements.length, montre = n > places ? places - 1 : n;
    for (var i = 0; i < montre; i++) h.push(ligne(elements[i]));
    if (n > montre) h.push(plus(n - montre));
    return h.join("");
  }
  function joursAvant(iso) {
    var p = String(iso).split("-"), cible = new Date(+p[0], +p[1] - 1, +p[2]), auj = window.maintenantSimule();
    auj = new Date(auj.getFullYear(), auj.getMonth(), auj.getDate());
    return Math.round((cible - auj) / 864e5);
  }
  function dateLongue(iso) {
    var p = String(iso).split("-"), x = new Date(+p[0], +p[1] - 1, +p[2]);
    return JOURS[x.getDay()] + " " + x.getDate() + " " + MOIS[x.getMonth()];
  }

  function corpsMuse(id, x, mode, large, conf) {
    var h = [], el = (x && x.elements) || [];
    if (!x) return null;
    if (id === "taches") {
      var ts = (x.taches || []).map(function (t, i) { return { t: t, i: i }; });
      if (!ts.length) return null;
      // Non faites d'abord, par priorité puis dans l'ordre reçu ; puis les faites.
      ts.sort(function (a, b) {
        var fa = a.t.statut === "faite", fb = b.t.statut === "faite";
        return fa !== fb ? (fa ? 1 : -1) : ((a.t.priorite || 3) - (b.t.priorite || 3)) || a.i - b.i;
      });
      ts = ts.map(function (p) { return p.t; });
      var faites = ts.filter(function (t) { return t.statut === "faite"; }).length;
      var reportees = ts.filter(function (t) { return t.reportee && t.statut !== "faite"; }).length;
      function ligneTache(avecEcheance) {
        return function (t) {
          var fait = t.statut === "faite";
          return rang(t.titre, fait, (t.reportee && !fait ? '<span class="c-reportee">reportée</span>' : "") +
            (avecEcheance && t.echeance && !fait ? '<span class="c-rang-v">' + esc(t.echeance) + "</span>" : ""));
        };
      }
      if (faites === ts.length) {
        if (mode === "soir") return null;    // le soir, rien n'attend : la case disparaît
        return '<span class="c-moyen">Tout est fait</span><span class="c-sous c-ellipse">' +
          pluriel(faites, "tâche cochée", "tâches cochées") + " aujourd’hui</span>";
      }
      if (large) {
        return '<span class="c-sous c-ellipse">' + faites + " sur " + ts.length + " faite" + (faites > 1 ? "s" : "") +
          (reportees ? " · " + pluriel(reportees, "reportée", "reportées") : "") + "</span>" +
          '<div class="c-colonnes">' + liste(ts, 8, ligneTache(true)) + "</div>";
      }
      if (ts.length === 1) {
        var t1 = ts[0], sous = [];
        if (t1.echeance) sous.push(esc(t1.echeance));
        if (t1.reportee) sous.push('<span class="c-reportee">reportée</span>');
        return '<span class="c-moyen">' + esc(t1.titre) + "</span>" + (sous.length ? '<span class="c-sous c-ellipse">' + sous.join(" · ") + "</span>" : "");
      }
      return liste(ts, conf.max_taches || 5, ligneTache(false));
    }
    if (id === "prochaine_echeance") {
      var av = el.map(function (e) { return { quoi: e.quoi, date: e.date, j: joursAvant(e.date) }; })
        .filter(function (e) { return e.j >= 0; }).sort(function (a, b) { return a.j - b.j; });
      if (!av.length) return null;
      var p0 = av[0];
      h.push('<span class="c-grand">' + (p0.j === 0 ? "Aujourd’hui" : p0.j === 1 ? "Demain" : "Dans " + p0.j + " jours") + "</span>");
      h.push('<span class="c-sous c-ellipse">' + esc(p0.quoi) + " · " + esc(dateLongue(p0.date)) + "</span>");
      av.slice(1, 3).forEach(function (e) {
        h.push(rang(e.quoi, false, '<span class="c-rang-v">' + (e.j === 0 ? "aujourd’hui" : e.j === 1 ? "demain" : "dans " + e.j + "&nbsp;j") + "</span>", false));
      });
      return h.join("");
    }
    if (id === "rappels") {
      if (!el.length) return null;
      if (el.length === 1) return '<span class="c-moyen">' + esc(el[0].texte) + "</span>" + (el[0].quand ? '<span class="c-texte">' + esc(el[0].quand) + "</span>" : "");
      return liste(el, 3, function (e) { return '<div class="c-ligne"><b>' + esc(e.texte) + "</b>" + (e.quand ? "<span>" + esc(e.quand) + "</span>" : "") + "</div>"; });
    }
    if (id === "focus_jour") {
      if (!x.texte) return null;
      h.push('<span class="c-focus' + (x.fait ? " fait" : "") + '">' + esc(x.texte) + "</span>");
      if (x.fait) h.push(rang(x.fait_a ? "Fait à " + x.fait_a : "Fait", true));
      else if (x.detail) h.push('<span class="c-sous c-ellipse">' + esc(x.detail) + "</span>");
      return h.join("");
    }
    if (id === "sante_jour") {
      if (x.kcal == null) return null;
      var cible = x.kcal_cible || 2000;
      h.push('<span class="c-grand">' + nombre(x.kcal) + "<small>sur " + nombre(cible) + " kcal</small></span>");
      h.push('<div class="c-barre"><i style="width:' + Math.max(0, Math.min(100, Math.round(x.kcal / cible * 100))) + '%"></i></div>');
      if (x.proteines_g != null)
        h.push(rang("Protéines", false, '<span class="c-rang-v">' + nombre(x.proteines_g) + (x.proteines_cible_g ? " sur " + nombre(x.proteines_cible_g) : "") + "&nbsp;g</span>", false));
      if (x.seance) {
        var s = x.seance;
        h.push(rang(s.libelle || "Séance", false, s.faite ? '<span class="c-rang-v ok">faite</span>' :
          '<span class="c-rang-v">' + (s.heure ? "prévue à " + esc(s.heure) : "prévue") + "</span>", false));
      }
      return h.join("");
    }
    if (id === "checklist") {
      if (!el.length) return null;
      var faits = el.filter(function (e) { return e.fait; }), afaire = el.filter(function (e) { return !e.fait; });
      var compte = esc(x.nom || "Liste") + " · " + faits.length + " sur " + el.length;
      if (!afaire.length) return '<span class="c-moyen">Tout est prêt</span><span class="c-sous c-ellipse">' + compte + "</span>";
      return '<span class="c-sous c-ellipse">' + compte + "</span>" +
        liste(afaire.concat(faits), 4, function (e) { return rang(e.texte, e.fait); });
    }
    if (id === "temps_libre") {
      if (!el.length) return null;
      var a = el[0], sousT = [capitale(a.type)];
      if (a.duree) sousT.push(a.duree);
      if (a.liste) sousT.push("ta liste « " + a.liste + " »");
      h.push('<span class="c-moyen">' + esc(a.titre) + "</span>");
      h.push('<span class="c-sous c-ellipse">' + esc(sousT.join(" · ")) + "</span>");
      if (el[1]) h.push('<div class="c-rang"><span class="c-rang-v">Sinon</span><span class="c-rang-t">' + esc(el[1].titre) +
        '</span><span class="c-rang-v">' + esc(el[1].type) + "</span></div>");
      return h.join("");
    }
    if (id === "habitudes") {
      if (!el.length) return null;
      return liste(el, 5, function (e) {
        return rang(e.nom, e.fait, e.serie_jours > 0 ? '<span class="c-rang-v">' + ic("flamme", 20) + e.serie_jours + "&nbsp;j</span>" : "");
      });
    }
    if (id === "progression_objectif") {
      if (x.cible == null || x.actuel == null) return null;
      var dep = x.depart || 0, u = x.unite || "";
      var pct = x.cible === dep ? (x.actuel >= x.cible ? 100 : 0) : Math.round((x.actuel - dep) / (x.cible - dep) * 100);
      pct = Math.max(0, Math.min(100, pct));
      var atteint = pct >= 100, reste = Math.abs(x.cible - x.actuel);
      var detail = atteint ? "objectif atteint" : "reste " + avecUnite(reste, u);
      var barre = '<div class="c-barre"><i style="width:' + pct + '%"></i></div>';
      var echelle = '<div class="c-echelle"><span>départ ' + esc(avecUnite(dep, u)) + "</span><span>cible " + esc(avecUnite(x.cible, u)) + "</span></div>";
      if (large) return '<div class="c-tete"><span class="c-moyen">' + esc(x.nom || "") + '</span><span class="c-grand">' + pct + "&nbsp;%</span></div>" +
        '<span class="c-sous c-ellipse">' + esc(avecUnite(x.actuel, u) + " sur " + avecUnite(x.cible, u) + " · " + detail) + "</span>" + barre + echelle;
      return (x.nom ? '<span class="c-moyen">' + esc(x.nom) + "</span>" : "") +
        '<span class="c-grand">' + pct + "&nbsp;%<small>" + esc(detail) + "</small></span>" + barre + echelle;
    }
    if (id === "messages_a_traiter") {
      if (!el.length) return null;
      return liste(el, 3, function (e) {
        return '<div class="c-msg">' + ic(e.canal === "courriel" ? "courriel" : "bulle", 22) + '<div class="c-ligne"><b>' + esc(e.qui) + "</b>" +
          (e.quoi ? "<span>" + esc(e.quoi) + "</span>" : "") + "</div></div>";
      });
    }
    if (id === "projet_en_cours") {
      if (!x.nom) return null;
      h.push('<span class="c-moyen">' + esc(x.nom) + "</span>");
      if (x.termine) { h.push(rang("Projet terminé", true)); return h.join(""); }
      if (x.etape) h.push('<div class="c-ligne"><span>En cours' + (x.numero ? " · étape " + x.numero + (x.total ? " sur " + x.total : "") : "") +
        "</span><b>" + esc(x.etape) + "</b></div>");
      if (x.suivante) h.push('<div class="c-ligne"><span>Ensuite</span><b>' + esc(x.suivante) + "</b></div>");
      return h.join("");
    }
    return null;
  }

  function tenueRepli(m) {
    var t = m.heures_jour || {}, pluie = (t.pluie_max_pct || 0) >= 40, min = t.min;
    if (min == null) return null;
    var v = min < 0 ? "Manteau d’hiver, tuque et gants" : min < 8 ? "Manteau chaud" : min < 15 ? "Manteau léger" : min < 21 ? "Veste légère" : "Tenue légère";
    return { titre: v + (pluie ? " et parapluie" : ""), texte: "Entre " + t.min + "° et " + t.max + "° aujourd’hui" + (pluie ? ", " + t.pluie_max_pct + " % de risque de pluie." : ".") };
  }

  function corpsModule(mod, d, mode) {
    var id = mod.id, txt = mod.texte, h = [];
    if (id === "courriels") {
      var el = mod.elements && mod.elements.length ? mod.elements :
        ((d.courriels && d.courriels.importants_par_defaut) || []).map(function (c) { return { expediteur: c.expediteur, resume: c.sujet }; });
      if (!el.length) return null;
      el.slice(0, 3).forEach(function (c) { h.push('<div class="c-ligne"><b>' + esc(c.expediteur) + "</b><span>" + esc(c.resume) + "</span></div>"); });
      return h.join("");
    }
    if (id === "depart" || (id === "preparer_demain" && !mod.titre && d.depart_demain)) {
      var dep = id === "depart" ? d.depart : d.depart_demain;
      if (!dep || !dep.partir_a) return null;
      h.push('<span class="c-grand">Pars à ' + esc(hq(date(dep.partir_a))).replace(/ /g, "&nbsp;") + "</span>");
      h.push('<span class="c-texte">' + esc(txt || (titreCourt(dep.evenement) + " à " + hq(date(dep.debut)) + ". Environ " + dep.duree_min + " minutes " + (dep.mode === "pied" ? "à pied." : "de trajet."))) + "</span>");
      return h.join("");
    }
    if (id === "demain") {
      var evs = ((d.agenda && d.agenda.demain) || []).filter(function (e) { return !e.journee_entiere; });
      var reveil = d.reveil && d.reveil.demain;
      if (!evs.length && !reveil) return null;
      h.push('<span class="c-demain">' + (evs.length ? esc(hm(deb(evs[0])) + " · " + titreCourt(evs[0].titre)) : "Réveil à " + esc(reveil.replace(":", " h "))) + "</span>");
      var md = (d.meteo || {}).matin_demain;
      h.push('<span class="c-texte">' + esc(txt || ((reveil ? "Réveil à " + reveil.replace(":", " h ") + ". " : "") + (md ? "Le matin : " + md.min + "° à " + md.max + "°." : ""))) + "</span>");
      return h.join("");
    }
    if (id === "coucher") {
      if (!d.coucher_conseille) return null;
      h.push('<span class="c-grand">' + esc(hq(date(d.coucher_conseille))).replace(/ /g, "&nbsp;") + "</span>");
      h.push('<span class="c-texte">' + esc(txt || "Pour te lever à " + (d.reveil && d.reveil.demain || "").replace(":", " h ") + " en forme.") + "</span>");
      return h.join("");
    }
    if (id === "absence") {
      var a = (d.absence && d.absence.evenements) || [];
      if (!a.length) return null;
      a.slice(0, 3).forEach(function (x) { h.push('<div class="c-ligne"><b>' + esc(x.quoi) + "</b><span>" + esc(hm(date(x.quand))) + "</span></div>"); });
      if (txt) h.push('<span class="c-texte">' + esc(txt) + "</span>");
      return h.join("");
    }
    if (id === "musique") {
      if (!mod.titre || !mod.artiste) return null;
      h.push('<span class="c-moyen">' + esc(mod.titre) + "</span>");
      h.push('<span class="c-sous">' + esc(mod.artiste) + (txt ? " · " + esc(minuscule(txt)) : "") + "</span>");
      h.push('<span class="c-phrase">Dis&nbsp;: « Dis Siri, joue ' + esc(mod.titre) + " de " + esc(mod.artiste) + " »</span>");
      return h.join("");
    }
    if (id === "tenue" && !mod.titre) {
      var t = tenueRepli(d.meteo || {});
      if (!t) return null;
      mod = { titre: t.titre }; txt = t.texte;
    }
    if (id === "dates" && !mod.titre) {
      var s = (d.dates_speciales || [])[0];
      if (!s) return null;
      mod = { titre: s.quoi }; txt = s.dans_jours === 0 ? "Aujourd’hui." : s.dans_jours === 1 ? "Demain." : "Dans " + s.dans_jours + " jours.";
    }
    if (id === "anniversaires" && !mod.titre) {
      var an = (d.anniversaires || [])[0];
      if (!an) return null;
      mod = { titre: an.qui }; txt = an.dans_jours === 0 ? "C’est aujourd’hui !" : "Dans " + an.dans_jours + " jours.";
    }
    if (!mod.titre && !txt) return null;
    if (mod.titre) h.push('<span class="c-moyen">' + esc(mod.titre) + "</span>");
    if (txt) h.push('<span class="c-texte">' + esc(txt) + "</span>");
    return h.join("");
  }

  function caseModule(mod, d, mode, choisi, large, conf) {
    var corps = MUSE[mod.id] ? corpsMuse(mod.id, (d.muse || {})[mod.id], mode, large, conf) : corpsModule(mod, d, mode);
    if (!corps) return null;
    var t = TITRES[mod.id] || ["etoile", mod.id], nom = mod.id === "courriels" && mode === "soir" ? t[2] : t[1];
    return '<section class="case' + (large ? " large" : "") + '"><h2><span>' + ic(t[0], 20) + esc(nom) + "</span>" + (choisi ? '<small title="choisi par Claude">' + ic("etincelle", 20) + "</small>" : "") + '</h2><div class="c-corps">' + corps + "</div></section>";
  }

  function caseMaison(d) {
    var m = d.meteo || {}, ma = d.maison || {}, ch = ma.chambre || {}, h = [];
    h.push("<h2><span>" + ic("maison", 20) + "Maison</span></h2>");
    if (ch.qualite_air) h.push('<div class="m-ligne">' + ic("air", 24, "", "#7FD4A0") + "<span>Qualité de l’air</span><span class=\"m-val\">" + esc(capitale(ch.qualite_air)) + "</span></div>");
    else if (m.air_exterieur) {
      var c = couleurAir(m.air_exterieur.qualite);
      h.push('<div class="m-ligne">' + ic("air", 24, "", c) + "<span>Air extérieur</span><span class=\"m-val\" style=\"color:" + c + '">' + esc(capitale(m.air_exterieur.qualite)) + "</span></div>");
    }
    if (ch.temperature != null) h.push('<div class="m-ligne">' + ic("thermo", 24, "", "#A3A9B5") + "<span>Chambre</span><span>" + ch.temperature + "°" + (ch.humidite != null ? " · " + ch.humidite + "&nbsp;%" : "") + "</span></div>");
    else if (m.actuel && m.actuel.temperature != null) h.push('<div class="m-ligne">' + ic("thermo", 24, "", "#A3A9B5") + "<span>Extérieur</span><span>" + m.actuel.temperature + "°" + (m.actuel.humidite != null ? " · " + m.actuel.humidite + "&nbsp;%" : "") + "</span></div>");
    h.push('<div class="m-sep"></div>');
    var hp = ma.homepod;
    var visuel = hp && hp.pochette ? '<img class="m-pochette" src="/api/pochette?c=' + esc(hp.pochette) + '" alt="" onerror="this.style.visibility=\'hidden\'">' : '<span class="m-pochette vide">' + ic("musique", 44, "accent") + "</span>";
    h.push('<div class="m-lecture">' + visuel + "<span>" +
      (hp ? "<b>" + esc(hp.titre) + "</b>" + (hp.artiste ? "<em>" + esc(hp.artiste) + "</em>" : "") : '<b class="rien">Rien en lecture</b>') + "</span></div>");
    return '<section class="case maison">' + h.join("") + "</section>";
  }

  function sansEspaces(s) { return String(s || "").toLowerCase().replace(/\s+/g, ""); }

  function rendreCases(e, mode) {
    var d = e.donnees, r = e.resume, cases = [];
    var conf = e.modules || { ordre: [], larges: [], max_taches: 5 }, ordre = conf.ordre || [];
    var muse = d.muse || {};
    // Ordre : les modules de Muse qui ont des données (dans l'ordre de [modules]), puis ceux de Claude (s'ils sont
    // encore dans la liste), puis les modules de repli du serveur. Un module qui ne rend rien laisse sa place au
    // suivant, pour garder deux cases. Un module large, s'il arrive en premier, occupe 2 colonnes et reste seul.
    var modules = ordre.filter(function (id) { return MUSE[id] && muse[id]; }).map(function (id) { return { id: id, muse: true }; })
      .concat(((r && r.modules) || []).filter(function (m) { return !ordre.length || ordre.indexOf(m.id) >= 0; }))
      .concat((e.repli || []).map(function (id) { return { id: id, repli: true }; }));
    var vus = {}, exclus = {}, large = false, sansExpediteurs = {};
    modules.forEach(function (mod) {
      if (large || cases.length >= 2 || vus[mod.id] || exclus[mod.id]) return;
      if (mod.id === "courriels" && Object.keys(sansExpediteurs).length) {
        // Un expéditeur déjà dans « Messages à traiter » est retiré des courriels (casse et espaces ignorées).
        var garder = function (c) { return !sansExpediteurs[sansEspaces(c.expediteur)]; };
        var dd = d.courriels ? Object.assign({}, d, { courriels: Object.assign({}, d.courriels,
          { importants_par_defaut: (d.courriels.importants_par_defaut || []).filter(garder) }) }) : d;
        var avant = (mod.elements || []).length;
        mod = Object.assign({}, mod, { elements: (mod.elements || []).filter(garder) });
        if (avant && !mod.elements.length) return;     // tous déjà dans Messages à traiter : la case laisse sa place
        var cc = caseModule(mod, dd, mode, !!r && !mod.repli, false, conf);
        if (cc) { cases.push(cc); vus.courriels = true; }
        return;
      }
      var estLarge = cases.length === 0 && (conf.larges || []).indexOf(mod.id) >= 0;
      var c = caseModule(mod, d, mode, mod.muse || (!!r && !mod.repli), estLarge, conf);
      if (!c) return;
      cases.push(c); vus[mod.id] = true; large = estLarge;
      // Recoupements : Temps libre remplace Idée de soirée et Musique ce cycle-là.
      if (mod.id === "temps_libre") { exclus.idee_soiree = true; exclus.musique = true; }
      if (mod.id === "messages_a_traiter") (muse.messages_a_traiter.elements || []).forEach(function (m) { sansExpediteurs[sansEspaces(m.qui)] = true; });
    });
    cases.push(caseMaison(d));
    var conteneur = $("j-cases");
    // Avec une case large, la grille garde ses 3 colonnes : la case large prend les 2 premières, Maison la 3e.
    conteneur.className = "cases" + (large ? "" : cases.length === 2 ? " deux" : cases.length === 1 ? " une" : "");
    conteneur.innerHTML = cases.join("");
    ajusterCases();
  }

  /* Chaque case reste dans son cadre : grand titre sur une ligne (réduit jusqu'à 26 px), texte coupé
     à la dernière ligne entière avec « … », éléments de liste qui ne tiennent pas masqués en entier. */
  function ajusterCases() {
    var corps = document.querySelectorAll(".c-corps");
    for (var i = 0; i < corps.length; i++) {
      var c = corps[i], enfants = c.children, j;
      // Chaque grande ligne (Santé et Objectif en ont deux), pas seulement la première.
      var titres = c.querySelectorAll(".c-grand, .c-moyen, .c-demain");
      for (var k = 0; k < titres.length; k++) {
        var titre = titres[k];
        titre.style.fontSize = "";
        var t = parseFloat(getComputedStyle(titre).fontSize);
        while (titre.scrollWidth > titre.clientWidth + 1 && t > 26) { t -= 1; titre.style.fontSize = t + "px"; }
      }
      for (j = 0; j < enfants.length; j++) { enfants[j].style.display = ""; enfants[j].style.webkitLineClamp = ""; }
      var texte = c.querySelector(".c-texte");
      if (texte) {
        var lh = parseFloat(getComputedStyle(texte).lineHeight), autres = 0, ecart = 10;
        for (j = 0; j < enfants.length; j++) if (enfants[j] !== texte) autres += enfants[j].offsetHeight + ecart;
        var lignes = Math.floor((c.clientHeight - autres) / lh);
        if (lignes < 1) texte.style.display = "none"; else texte.style.webkitLineClamp = String(lignes);
      }
      for (j = 0; j < enfants.length; j++) {
        var e = enfants[j];
        if (e.style.display !== "none" && e.offsetTop - c.offsetTop + e.offsetHeight > c.clientHeight + 1) e.style.display = "none";
      }
    }
  }

  /* ---------- Rendu général ---------- */
  function rendre() {
    if (!dernier) return;
    if (MODE !== "auto") AFFICHE = MODE;
    document.body.setAttribute("data-mode", AFFICHE);
    $("attente").hidden = true;
    if (AFFICHE === "focus") {
      $("focus").hidden = false; $("journee").hidden = true;
      rendreFocus(dernier);
    } else {
      $("focus").hidden = true; $("journee").hidden = false;
      rendreEntete(dernier.donnees, AFFICHE);
      rendreLettre(dernier);
      rendreLigneTemps(dernier.donnees, AFFICHE);
      rendreCases(dernier, AFFICHE);
    }
  }

  var reessai = null;
  function charger() {
    var x = new XMLHttpRequest();
    x.open("GET", "/api/ecran?mode=" + API + "&ou=" + OU + (SIMULE ? "&heure=" + SIMULE + (params.get("apercu_claude") ? "&apercu_claude=true" : "") : ""));
    x.timeout = 50000;
    function echec() {
      // Avec des données déjà affichées, on les garde ; sinon, un message clair. Nouvel essai dans 30 s.
      if (!dernier) $("attente").textContent = "Ma journée ne répond pas. Nouvel essai dans 30 secondes…";
      clearTimeout(reessai);
      reessai = setTimeout(charger, 30000);
    }
    x.onload = function () {
      if (x.status !== 200) return echec();
      try {
        dernier = JSON.parse(x.responseText);
        if (MODE === "auto" && dernier.mode) AFFICHE = dernier.mode;
        rendre();
      } catch (err) { echec(); }
    };
    x.onerror = echec;
    x.ontimeout = echec;
    x.send();
  }

  // L'écran A laisse la place, au bout de 10 minutes, à l'écran qui convient à l'heure (B, ou C après 16 h 30).
  function minuteur() {
    if (MODE === "focus" && Date.now() - DEBUT >= 10 * 60e3) {
      MODE = "auto"; API = "auto";
      charger();
    }
  }

  window.addEventListener("resize", echelle);
  // Les mesures dépendent des polices : on réajuste une fois qu'elles sont chargées.
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { rendre(); });
  echelle();
  charger();
  // Calé sur le changement de minute : l'heure change à l'écran dès hh:mm:00, puis les données sont relues
  // (le serveur les garde 60 s en cache). Le délai est recalculé à chaque fois : aucune dérive ne s'accumule.
  function aLaMinute() {
    var reste = 60000 - window.maintenantSimule().getTime() % 60000;
    setTimeout(function () { minuteur(); rendre(); charger(); aLaMinute(); }, reste + 50);
  }
  aLaMinute();
})();
