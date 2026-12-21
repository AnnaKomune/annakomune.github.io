/* Komune - page « Les votes des candidat·es » : loi par loi, le vote des candidat·es élu·es et celui de leur groupe.
   Consignes : PAGE_VOTES_CANDIDATES (Jeannette Marié, 11 novembre 2026). Données : les mêmes que Promesses VS Actes. */
(function(){
  'use strict';
  /* Pastille d'accord de coalition sous le nom (base.js : champ « accord »). Définie ici plutôt que dans komune.js, chargé par tout le site. */
  window.K.pastille = window.K.pastille || function(c){ return c && c.accord ? window.K.el('span', 'pastille-accord', c.accord) : null; };
  window.K.parti = window.K.parti || function(c, cls){ var s = window.K.el('span', cls || null, c.parti), p = window.K.pastille(c); if (p){ s.appendChild(document.createTextNode(' ')); s.appendChild(p); } return s; };
  var K = window.K, B = window.K_BASE, P = window.K_PVA, CAND = K.CAND;
  function vote(c){ return c && c !== 'na'; }

  /* Les textes sans aucun vote (décrets, stratégies, plans) ne sont pas affichés ici. */
  var LOIS = P.lois.filter(function(l){
    return Object.keys(l.pos).some(function(id){ var p = l.pos[id]; return vote(p.vp && p.vp.c) || vote(p.vg && p.vg.c); });
  }).sort(function(a, b){ return a.theme - b.theme; });

  var RELEVE = {}; P.lois.forEach(function(l){ Object.keys(l.pos).forEach(function(id){ RELEVE[id] = 1; }); });
  /* l'ordre des vignettes et du tableau : les 7 candidat·es en tête des sondages, puis les autres par nom */
  var ORDRE = B.sept.concat(B.cands.map(function(c){ return c.id; }).filter(function(id){ return B.sept.indexOf(id) < 0 && RELEVE[id]; })
    .sort(function(a, b){ return K.famille(CAND[a].nom).localeCompare(K.famille(CAND[b].nom), 'fr'); }));

  var etat = {theme: 0, cand: '', choix: B.sept.slice(), q: '', n: 25};
  var zListe = document.getElementById('v-liste'), zCompte = document.getElementById('v-compte');

  /* une vignette : la photo, entourée de la couleur du vote */
  var LIB = {pour: 'Pour', contre: 'Contre', abstention: 'Abstention', npppv: "N'a pas pris part au vote", na: 'Non concerné·e', divise: 'Divisé'};
  function vignette(l, id){
    var p = l.pos[id] || {vp: {c: 'na'}}, c = p.vp.c, s = K.el('span', 'vv ' + c);
    if (l.censure && c === 'pour') s.className = 'vv censure';
    s.appendChild(K.avatar(CAND[id], 'p'));
    var lib = l.censure ? ({pour: 'a voté la censure', contre: "n'a pas voté la censure", npppv: "n'a pas voté la censure"}[c] || LIB[c]) : LIB[c];
    s.title = CAND[id].nom + ' : ' + lib + (c === 'na' && p.vp.r ? ' (' + p.vp.r + ')' : '');
    s.setAttribute('role', 'img'); s.setAttribute('aria-label', s.title);
    return s;
  }

  function tableau(l){
    var w = K.el('div', 'v-tab-w'), t = K.el('table', 'tab v-tab'), th = K.el('thead'), tr = K.el('tr');
    ['Candidat·e', 'Son vote', 'Vote de son groupe'].forEach(function(x){ tr.appendChild(K.el('th', null, x)); });
    th.appendChild(tr); t.appendChild(th);
    var tb = K.el('tbody'), absents = [];
    ORDRE.forEach(function(id){
      var p = l.pos[id]; if (!p) return;
      if (!vote(p.vp.c) && !vote(p.vg.c)){ absents.push(id); return; }
      var r = K.el('tr'), a = K.el('td'), q = K.el('span', 'v-qui'); q.appendChild(K.avatar(CAND[id], 'p')); q.appendChild(K.el('b', null, CAND[id].nom)); a.appendChild(q); a.appendChild(K.el('span', 'pet mut v-parti', CAND[id].sigle)); var pz = K.pastille(CAND[id]); if (pz) a.appendChild(pz); r.appendChild(a);
      var b = K.el('td'); b.appendChild(K.voteLoi(l, p.vp)); if (p.vp.r) b.appendChild(K.el('p', 'pet mut', p.vp.r)); r.appendChild(b);
      var c = K.el('td'); c.appendChild(K.voteLoi(l, p.vg, true)); if (p.dg) c.appendChild(K.el('p', 'pet mut', p.dg)); r.appendChild(c);
      tb.appendChild(r);
    });
    t.appendChild(tb); w.appendChild(t);
    if (absents.length){
      var d = K.el('details', 'fb-parcours v-absents'); d.appendChild(K.el('summary', null, 'Sans vote sur ce texte : ' + absents.length + ' candidat·es'));
      var ul = K.el('ul', 'v-abs');
      absents.forEach(function(id){ var p = l.pos[id], li = K.el('li'); li.appendChild(K.el('b', null, CAND[id].nom)); if (p.vp.r) li.appendChild(document.createTextNode(' : ' + p.vp.r)); ul.appendChild(li); });
      d.appendChild(ul); w.appendChild(d);
    }
    return w;
  }

  function carte(l){
    var d = K.el('details', 'pli loi'); d.id = 'vote-' + l.id;
    var s = K.el('summary'), t = K.el('div', 'pli-titre');
    t.appendChild(K.el('p', 'sur', K.surtitreLoi(l))); t.appendChild(K.el('h3', null, l.nom)); if (l.court) t.appendChild(K.el('p', null, l.court));
    s.appendChild(t);
    var droite = K.el('div', 'loi-droite v-droite'), vv = K.el('span', 'v-vignettes');
    (etat.cand && etat.choix.indexOf(etat.cand) < 0 ? [etat.cand].concat(etat.choix) : etat.choix).forEach(function(id){ if (CAND[id]) vv.appendChild(vignette(l, id)); });
    droite.appendChild(vv); droite.appendChild(K.el('span', 'puce mini', 'Voir tous les votes'));
    s.appendChild(droite); s.appendChild(K.el('span', 'chev')); d.appendChild(s);
    var corps = K.el('div', 'pli-corps'), fait = false; d.appendChild(corps);
    function remplir(){
      if (l.lot && !l.plein){ corps.appendChild(K.el('p', 'mut', 'Chargement…')); K.chargeLoi(l, function(err){ corps.innerHTML = ''; if (err){ corps.appendChild(K.el('p', null, 'Le détail de ce texte n\'a pas pu être chargé. Recharge la page pour réessayer.')); return; } remplir(); }); return; }
      corps.innerHTML = '';
      corps.appendChild(K.parcoursLoi(l));
      corps.appendChild(tableau(l));
      var bas = K.el('p', 'loi-bas sans-impression');
      var a = K.el('a', 'b fin', 'Promesses VS Actes sur ce texte'); a.href = K.racine + 'comparateur/promesses-vs-actes/#loi=' + l.id; bas.appendChild(a);
      var lien = K.el('button', 'b fin', 'Copier le lien'); lien.type = 'button'; lien.onclick = function(){ K.copie(location.origin + location.pathname + '#loi=' + l.id, lien); }; bas.appendChild(lien);
      corps.appendChild(bas);
      if (K.lexique) K.lexique(corps);
    }
    d.addEventListener('toggle', function(){ if (d.open && !fait){ fait = true; remplir(); } });
    return d;
  }

  function filtre(){
    var f = K.pli(etat.q).trim();
    return LOIS.filter(function(l){
      if (etat.theme && l.theme !== etat.theme) return false;
      if (etat.cand && !(l.pos[etat.cand] && (vote(l.pos[etat.cand].vp.c)))) return false;
      if (f.length > 1 && K.pli([l.nom, l.court, l.sous, l.tags, K.THEME[l.theme]].join(' ')).indexOf(f) < 0) return false;
      return true;
    });
  }
  function dessine(){
    var ls = filtre(); zListe.innerHTML = '';
    zCompte.textContent = ls.length + ' texte' + (ls.length > 1 ? 's' : '') + (etat.cand ? ' où ' + CAND[etat.cand].nom + ' siégeait et pouvait voter' : ' votés au Parlement') + (etat.theme ? ' · ' + K.THEME[etat.theme] : '');
    if (!ls.length){ zListe.appendChild(K.el('p', null, 'Aucun texte ne correspond pour l\'instant.')); return; }
    ls.slice(0, etat.n).forEach(function(l){ zListe.appendChild(carte(l)); });
    if (ls.length > etat.n){ var b = K.el('button', 'b fin v-plus', 'Afficher ' + Math.min(25, ls.length - etat.n) + ' textes de plus'); b.type = 'button'; b.onclick = function(){ etat.n += 25; dessine(); }; zListe.appendChild(b); }
  }

  /* ---------- filtres ---------- */
  var zThemes = document.getElementById('v-themes');
  [{n: 0, nom: 'Tous les sujets'}].concat(B.themes.filter(function(t){ return LOIS.some(function(l){ return l.theme === t.n; }); })).forEach(function(t){
    var b = K.el('button', 'puce', t.nom); b.type = 'button'; b.setAttribute('data-theme', t.n); b.setAttribute('aria-pressed', String(t.n === 0));
    b.onclick = function(){ etat.theme = t.n; etat.n = 25; [].forEach.call(zThemes.children, function(x){ x.setAttribute('aria-pressed', String(+x.getAttribute('data-theme') === t.n)); }); dessine(); };
    zThemes.appendChild(b);
  });
  var sel = document.getElementById('v-cand');
  ORDRE.forEach(function(id){ if (!LOIS.some(function(l){ return l.pos[id] && vote(l.pos[id].vp.c); })) return; var o = K.el('option', null, CAND[id].nom + ' · ' + CAND[id].sigle); o.value = id; sel.appendChild(o); });
  sel.addEventListener('change', function(){ etat.cand = sel.value; etat.n = 25; dessine(); });
  var zChoix = document.getElementById('v-choix');
  ORDRE.forEach(function(id){
    var b = K.el('button', 'puce mini'); b.type = 'button'; b.appendChild(K.avatar(CAND[id], 'p')); b.appendChild(document.createTextNode(CAND[id].court));
    b.setAttribute('aria-pressed', String(etat.choix.indexOf(id) >= 0));
    b.onclick = function(){ var i = etat.choix.indexOf(id); if (i >= 0) etat.choix.splice(i, 1); else etat.choix.push(id); b.setAttribute('aria-pressed', String(i < 0)); dessine(); };
    zChoix.appendChild(b);
  });
  var q = document.getElementById('v-q');
  q.addEventListener('input', function(){
    etat.q = q.value; etat.n = 25;
    var f = K.pli(q.value).trim(), c = f.length > 2 && ORDRE.filter(function(id){ return K.pli(CAND[id].nom).indexOf(f) >= 0; });
    if (c && c.length === 1 && sel.querySelector('option[value="' + c[0] + '"]')){ sel.value = c[0]; etat.cand = c[0]; etat.q = ''; }
    dessine();
  });

  /* lien direct : #loi=… ouvre le texte, #c=… filtre sur un·e candidat·e */
  function route(){
    var h = decodeURIComponent(location.hash.replace(/^#/, '')), o = {};
    h.split('&').forEach(function(x){ var i = x.indexOf('='); if (i > 0) o[x.slice(0, i)] = x.slice(i + 1); });
    if (o.c && CAND[o.c] && sel.querySelector('option[value="' + o.c + '"]')){ sel.value = o.c; etat.cand = o.c; }
    if (o.loi && K.LOI[o.loi]){ etat.theme = 0; var idx = filtre().indexOf(K.LOI[o.loi]); if (idx >= etat.n) etat.n = idx + 1; }
    dessine();
    if (o.loi){ var e = document.getElementById('vote-' + o.loi); if (e){ e.open = true; setTimeout(function(){ e.scrollIntoView({block: 'start'}); }, 80); } }
  }
  route(); window.addEventListener('hashchange', route);
})();
