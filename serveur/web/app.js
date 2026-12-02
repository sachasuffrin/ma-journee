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
    etincelle: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"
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
    ambiance: ["lampe", "Ambiance"]
  };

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

  function caseModule(mod, d, mode, choisi) {
    var corps = corpsModule(mod, d, mode);
    if (!corps) return null;
    var t = TITRES[mod.id] || ["etoile", mod.id], nom = mod.id === "courriels" && mode === "soir" ? t[2] : t[1];
    return '<section class="case"><h2><span>' + ic(t[0], 20) + esc(nom) + "</span>" + (choisi ? '<small title="choisi par Claude">' + ic("etincelle", 20) + "</small>" : "") + '</h2><div class="c-corps">' + corps + "</div></section>";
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
    var visuel = hp && hp.pochette ? '<img class="m-pochette" src="/api/pochette?c=' + esc(hp.pochette) + '" alt="">' : '<span class="m-pochette vide">' + ic("musique", 44, "accent") + "</span>";
    h.push('<div class="m-lecture">' + visuel + "<span>" +
      (hp ? "<b>" + esc(hp.titre) + "</b>" + (hp.artiste ? "<em>" + esc(hp.artiste) + "</em>" : "") : '<b class="rien">Rien en lecture</b>') + "</span></div>");
    return '<section class="case maison">' + h.join("") + "</section>";
  }

  function rendreCases(e, mode) {
    var d = e.donnees, r = e.resume, cases = [];
    var modules = r && r.modules && r.modules.length ? r.modules : (e.repli || []).map(function (id) { return { id: id, repli: true }; });
    if (!r && mode === "matin") modules = [{ id: "courriels", repli: true }, { id: "depart", repli: true }, { id: "tenue", repli: true }];
    if (!r && mode === "soir") modules = [{ id: "demain", repli: true }, { id: "coucher", repli: true }];
    modules.forEach(function (mod) {
      if (cases.length >= 2) return;
      var c = caseModule(mod, d, mode, !!r && !mod.repli);
      if (c) cases.push(c);
    });
    cases.push(caseMaison(d));
    var conteneur = $("j-cases");
    conteneur.className = "cases" + (cases.length === 2 ? " deux" : cases.length === 1 ? " une" : "");
    conteneur.innerHTML = cases.join("");
    ajusterCases();
  }

  /* Chaque case reste dans son cadre : grand titre sur une ligne (réduit jusqu'à 26 px), texte coupé
     à la dernière ligne entière avec « … », éléments de liste qui ne tiennent pas masqués en entier. */
  function ajusterCases() {
    var corps = document.querySelectorAll(".c-corps");
    for (var i = 0; i < corps.length; i++) {
      var c = corps[i], enfants = c.children, j;
      var titre = c.querySelector(".c-grand, .c-moyen, .c-demain");
      if (titre) {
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
  // L'heure suit la minute ; les données sont relues chaque minute (le serveur les garde 60 s en cache).
  setInterval(function () { minuteur(); rendre(); }, 15000);
  setInterval(charger, 60000);
})();
