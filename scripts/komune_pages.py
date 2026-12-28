#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Genere, sur komunemedia.fr :
   - une page par article      /articles/<identifiant>/
   - une page par journaliste  /journalistes/<nom>/
   - la liste des journalistes /journalistes/
   et met le plan du site a jour.

Le corps de chaque article est recupere une seule fois depuis Substack puis
conserve dans data/corps/. Les passages suivants ne retelechargent que les
articles nouveaux.
"""
import html
RETIRES = ("test-3-les-femmes-qui-portent-le",)
import hashlib
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
import corps_substack  # noqa: E402
import page_articles as pa  # noqa: E402

RACINE = ICI.parent
SITE = "https://www.komunemedia.fr"

# Comptage des visites, sans cookie (GoatCounter). Vide : aucun comptage, le site le dit tel quel. Renseigne avec le
# nom du compte (« komune » pour komune.goatcounter.com) : toutes les pages chargent le compteur, et le pied de page
# comme les mentions legales le disent. Le site ne doit jamais affirmer le contraire de ce qu'il fait : ces textes
# suivent cette seule valeur, ici et dans build.py (qui la lit dans ce fichier).
COMPTEUR = ""
COMPTEUR_SCRIPT = "https://gc.zgo.at/count.js"


def phrase_traceurs():
    """La phrase du pied de page sur les cookies et le comptage des visites."""
    if COMPTEUR:
        return "Ce site ne dépose aucun cookie. Les visites sont comptées de façon anonyme."
    return "Ce site ne dépose aucun cookie et ne mesure pas l'audience."


def balise_compteur():
    """La balise du compteur de visites, ou rien."""
    if not COMPTEUR:
        return ""
    return ('\n    <script data-goatcounter="https://%s.goatcounter.com/count" async src="%s"></script>'
            % (COMPTEUR, COMPTEUR_SCRIPT))
DATA = RACINE / "data"
CORPS = DATA / "corps"
DOSSIER_ARTICLES = RACINE / "articles"
DOSSIER_JOURNALISTES = RACINE / "journalistes"
SITEMAP = RACINE / "sitemap.xml"

ORG = {"@type": "NewsMediaOrganization", "@id": SITE + "/#organisation", "name": "Komune Média",
       "url": SITE + "/", "sameAs": ["https://komunemedia.substack.com/",
                                     "https://www.instagram.com/komune.media/"],
       "logo": {"@type": "ImageObject", "url": SITE + "/img/logo-komune.png"}}


# ---------------------------------------------------------------- outils
def e(v):
    return html.escape(str(v or ""), quote=True)


def slugue(n):
    x = unicodedata.normalize("NFD", n or "")
    x = "".join(c for c in x if unicodedata.category(c) != "Mn").lower()
    x = x.replace("’", " ").replace("'", " ").replace(".", " ")
    return re.sub(r"[^a-z0-9]+", "-", x).strip("-")


def identifiant(article):
    """L'identifiant de l'article, repris de son adresse Substack."""
    return (article.get("url") or "").rstrip("/").rsplit("/p/", 1)[-1]


def initiales(nom):
    bouts = [m for m in re.split(r"[ \-]+", nom or "") if m]
    return "".join(b[0].upper() for b in bouts[:2])


def texte_nu(h, limite=None):
    t = re.sub(r"<[^>]+>", " ", h or "")
    t = html.unescape(t)
    t = re.sub(r"\s+", " ", t).strip()
    return (t[:limite].rsplit(" ", 1)[0] + "…") if limite and len(t) > limite else t


def charge(nom, defaut):
    f = DATA / nom
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else defaut


# ---------------------------------------------------------------- donnees
def registre():
    """Les journalistes, et qui signe quoi."""
    aut = charge("auteurs.json", {"fusions": {}, "auteurs": {}})
    sig = charge("signatures.json", {})
    fus = aut.get("fusions", {})
    par_article = {k: [fus.get(n, n) for n in pa.noms_signature(v)] for k, v in sig.items()}
    return aut.get("auteurs", {}), par_article


def fiche(auteurs, nom):
    o = auteurs.get(nom) or {}
    return {"nom": nom, "slug": o.get("slug") or slugue(nom),
            "role": o.get("role") or "Journaliste",
            "bio": o.get("bio") or [], "photo": o.get("photo") or "",
            "liens": o.get("liens") or []}


# ---------------------------------------------------------------- morceaux communs
def nav(ou, profondeur=2):
    """L'en-tete du site : le meme que sur les pages ecrites a la main (accueil, comparateur...)."""
    r = "../" * profondeur
    liens = [("", "Accueil"), ("articles/", "Articles"),
             ("comparateur/", "Le comparateur 2027"),
             ("la-parole-aux-concernes/", "La parole aux concernés"),
             ("equipe/", "L'équipe")]
    out = []
    for cible, nom in liens:
        actif = bool(ou) and (cible.rstrip("/") == ou)
        out.append('<a href="%s%s"%s>%s</a>' % (
            r, cible, ' class="ici" aria-current="page"' if actif else "", e(nom)))
    out.append('<details class="sous%s"><summary>Studio</summary><div class="sous-menu">'
               '<a href="%sevenements/"%s>Événementiel</a><a href="%sprestations/"%s>Création de site</a></div></details>' % (
                   ' ici' if ou in ("evenements", "prestations") else "", r,
                   ' aria-current="page"' if ou == "evenements" else "", r,
                   ' aria-current="page"' if ou == "prestations" else ""))
    out.append('<a class="don" href="%ssoutenir/">Nous soutenir</a>' % r)
    return ('    <a class="saut" href="#contenu">Aller au contenu</a>\n'
            '    <header class="tete"><div class="wrap">\n'
            '      <a class="logo" href="%s" aria-label="Komune Média, retour à l\'accueil">'
            '<img src="%simg/logo-komune.webp" alt="Komune Média" width="600" height="229"></a>\n'
            '      <button class="burger" type="button" aria-expanded="false" aria-controls="nav-site" '
            'aria-label="Menu du site"><span></span></button>\n'
            '      <nav class="nav-site" id="nav-site" aria-label="Navigation du site">%s</nav>\n'
            '    </div></header>' % (r, r, "".join(out)))


def pied(profondeur=2, note=False):
    """Le pied du site. note=True ajoute l'adresse de signalement en toutes lettres, pour les
    pages d'article : elles sont reprises et transferees, le lien seul ne suffit
    pas toujours."""
    r = "../" * profondeur
    return ('    <footer class="pied"><div class="wrap">\n'
            '      <div>\n'
            '        <img src="%simg/logo-komune.webp" alt="Komune Média" width="600" height="229" loading="lazy">\n'
            '        <p>Média indépendant qui décrypte la société avec un regard antiraciste.</p>\n'
            '        <p>%s</p>\n'
            '%s'
            '      </div>\n'
            '      <div>\n'
            '        <h3>Nous suivre</h3>\n'
            '        <a href="https://komunemedia.substack.com/" target="_blank" rel="noopener">La newsletter</a>\n'
            '        <a href="https://www.instagram.com/komune.media/" target="_blank" rel="noopener">Instagram</a>\n'
            '        <a href="https://www.youtube.com/@komune4882" target="_blank" rel="noopener">YouTube</a>\n'
            '        <a href="https://www.tiktok.com/@komune.media" target="_blank" rel="noopener">TikTok</a>\n'
            '        <a href="https://open.spotify.com/show/6PRIhaKZNhTfmutTcKahdt" target="_blank" rel="noopener">Le podcast</a>\n'
            '      </div>\n'
            '      <div>\n'
            '        <h3>Nous écrire</h3>\n'
            '        <a href="mailto:komune.contact@gmail.com">komune.contact@gmail.com</a>\n'
            '        <a href="%smentions-legales/">Mentions légales</a>\n'
            '        <a href="%ssignaler/">Signaler un contenu</a>\n'
            '      </div>\n'
            '    </div></footer>\n'
            '    <script src="%sassets/komune.js?v=%s"></script>%s' % (
                r, phrase_traceurs(),
                ('        <p>Signaler un contenu : <a href="%ssignaler/" style="display:inline;text-decoration:underline">'
                 'komunemedia.fr/signaler</a></p>\n' % r) if note else "",
                r, r, r, empreinte_js(), balise_compteur()))


def tete(titre, description, url, image, extra_meta="", profondeur=2, robots="index, follow, max-image-preview:large, max-snippet:-1"):
    r = "../" * profondeur
    img = image or (SITE + "/img/logo-komune.png")
    return (
        '<!doctype html>\n<html lang="fr">\n<head>\n'
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '  <meta name="format-detection" content="telephone=no">\n'
        '  <meta name="description" content="%s">\n'
        '  <title>%s</title>\n'
        '  <link rel="canonical" href="%s">\n'
        '  <meta name="robots" content="%s">\n'
        '  <meta property="og:site_name" content="Komune Média">\n'
        '  <meta property="og:locale" content="fr_FR">\n'
        '  <meta property="og:url" content="%s">\n'
        '  <meta property="og:title" content="%s">\n'
        '  <meta property="og:description" content="%s">\n'
        '  <meta property="og:image" content="%s">\n'
        '  <meta name="twitter:card" content="summary_large_image">\n'
        '  <meta name="twitter:image" content="%s">\n'
        '%s'
        '  <link rel="icon" type="image/png" href="%simg/favicon.png">\n'
        '  <link rel="apple-touch-icon" href="%simg/favicon.png">\n'
        '  <link rel="alternate" type="application/rss+xml" title="La newsletter de Komune Média" href="https://komunemedia.substack.com/feed">\n'
        '  <link rel="preconnect" href="https://fonts.googleapis.com">\n'
        '  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
        '  <link rel="preconnect" href="https://substackcdn.com" crossorigin>\n'
        '  <link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400..800&family=Oswald:wght@400;500;700&display=swap" rel="stylesheet">\n'
        '  <link rel="stylesheet" href="%sarticles/article.css?v=%s">\n'
        % (e(description), e(titre), e(url), robots, e(url), e(titre), e(description),
           e(img), e(img), extra_meta, r, r, r, empreinte_css()))


_EMPREINTE = []


def empreinte_css():
    """Huit caracteres tires du contenu de la feuille de style."""
    if not _EMPREINTE:
        f = RACINE / "articles" / "article.css"
        brut = f.read_bytes() if f.exists() else b""
        _EMPREINTE.append(hashlib.sha256(brut).hexdigest()[:8])
    return _EMPREINTE[0]


_EMPREINTE_JS = []


def empreinte_js():
    """Huit caracteres tires du contenu du script commun (menu du site)."""
    if not _EMPREINTE_JS:
        f = RACINE / "assets" / "komune.js"
        brut = f.read_bytes() if f.exists() else b""
        _EMPREINTE_JS.append(hashlib.sha256(brut).hexdigest()[:8])
    return _EMPREINTE_JS[0]


def ld(graphe):
    return ('  <script type="application/ld+json">\n'
            + json.dumps(graphe, ensure_ascii=False, indent=2) + "\n  </script>\n")


def fil(elements, profondeur=2):
    r = "../" * profondeur
    out = []
    for i, (lien, nom) in enumerate(elements):
        if lien is None:
            out.append('<span aria-current="page">%s</span>' % e(nom))
        else:
            out.append('<a href="%s%s">%s</a>' % (r, lien, e(nom)))
        if i < len(elements) - 1:
            out.append('<span aria-hidden="true">›</span>')
    return '    <nav class="fil" aria-label="Fil d\'Ariane">%s</nav>' % "".join(out)


def signature_html(fiches, profondeur=2):
    r = "../" * profondeur
    out = []
    for f in fiches:
        rond = ('<img src="%s" alt="" width="40" height="40" loading="lazy" decoding="async">' % e(f["photo"])
                if f["photo"] else '<span class="ini" aria-hidden="true">%s</span>' % e(initiales(f["nom"])))
        out.append('<a class="art-signature" href="%sjournalistes/%s/" rel="author">%s'
                   '<span>%s<small>%s</small></span></a>' % (r, e(f["slug"]), rond, e(f["nom"]), e(f["role"])))
    return "".join(out)


def a_sa_page(article):
    """La page de l'article existe-t-elle sur le site ? Elle n'est ecrite que si son corps a pu etre recupere."""
    return (CORPS / (identifiant(article) + ".html")).exists()


def carte(article, auteurs, par_article, profondeur=2):
    r = "../" * profondeur
    ident = identifiant(article)
    img = pa.vignette(article.get("image"), 560)
    vis = ('<div class="carte-img"><img src="%s" alt="" loading="lazy" decoding="async"></div>' % e(img)) if img else ""
    noms = [fiche(auteurs, n)["nom"] for n in par_article.get(ident, [])]
    # un article dont la page n'existe pas encore sur le site (corps pas encore recupere) ouvre la newsletter
    if a_sa_page(article):
        lien = '%sarticles/%s/"' % (r, e(ident))
    else:
        lien = '%s" target="_blank" rel="noopener"' % e(article.get("url") or "")
    return ('<a class="carte" href="%s>%s<div class="carte-corps">'
            '<span class="carte-date">%s</span>'
            '<span class="carte-titre">%s</span>'
            '%s</div></a>' % (
                lien, vis, e(pa.date_lisible((article.get("date") or "")[:10])),
                e(article.get("title") or ""),
                ('<span class="carte-sig">%s</span>' % e(" et ".join(noms))) if noms else ""))


# ---------------------------------------------------------------- page d'article
# Extraits Substack qui ne resument pas l'article : signature, presentation de la ou du stagiaire...
PRESENTATION_AUTEUR = re.compile(
    r"^\W*(\u270d|bonjour|je suis |je m.appelle|c.est \w+, stagiaire|aujourd.hui, c.est moi|cette semaine, c.est)"
    r"|stagiaire|journaliste \w+ (chez|pour|a|\u00e0) komune|fondatrice de komune|directrice des publications",
    re.I)


# Paragraphes d'introduction a la premiere personne, avant le sujet lui-meme.
INTRO_PERSO = re.compile(
    r"^\W*(ayant un vif int|j.esp\u00e8re que cet article|j.ai souhait\u00e9 aborder|bonne lecture|si vous avez des questions)", re.I)


def resume_pour_google(chapo, corps, limite=158):
    """La description des moteurs de recherche : l'extrait, sauf s'il ne parle que de l'auteur.
    Sinon, le debut du texte de l'article (les paragraphes de presentation sont sautes)."""
    if chapo and not PRESENTATION_AUTEUR.search(chapo):
        return texte_nu(chapo, limite)
    morceaux = []
    for para in re.findall(r"<p[^>]*>(.*?)</p>", corps or "", re.S):
        t = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", " ", para)))
        t = re.sub(r"\s+", " ", t).strip()
        if len(t) < 40 or PRESENTATION_AUTEUR.search(t[:140]) or INTRO_PERSO.search(t):
            continue
        morceaux.append(t)
        if sum(len(m) for m in morceaux) > limite:
            break
    return texte_nu(" ".join(morceaux), limite) or texte_nu(chapo, limite)


def alt_des_images(corps):
    """Texte alternatif des images du corps : la legende quand il y en a une, sinon image decorative."""
    def figure(m):
        bloc = m.group(0)
        legende = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", bloc, re.S)
        alt = texte_nu(legende.group(1)) if legende else ""
        return re.sub(r"<img\b(?![^>]*\balt=)", lambda _: '<img alt="%s"' % e(alt), bloc)
    corps = re.sub(r"<figure\b.*?</figure>", figure, corps or "", flags=re.S)
    return re.sub(r"<img\b(?![^>]*\balt=)", '<img alt=""', corps)


def page_article(article, corps, auteurs, par_article, precedent, suivant, memes):
    ident = identifiant(article)
    titre = (article.get("title") or "").strip()
    chapo = (article.get("excerpt") or "").strip()
    iso = (article.get("date") or "")[:10]
    image = (article.get("image") or "").strip()
    url = "%s/articles/%s/" % (SITE, ident)
    fiches = [fiche(auteurs, n) for n in par_article.get(ident, [])]

    description = resume_pour_google(chapo, corps) or titre
    # titre court pour Google : le nom de l'autrice ou de l'auteur reste sur la page et dans les donnees structurees
    titre_page = "%s - Komune Média" % titre
    corps = alt_des_images(corps)

    # meme @id que la fiche de la page journaliste : Google relie le nom de l'autrice a ses articles
    auteurs_ld = [dict({"@type": "Person",
                        "@id": "%s/journalistes/%s/#personne" % (SITE, f["slug"]),
                        "name": f["nom"],
                        "url": "%s/journalistes/%s/" % (SITE, f["slug"]),
                        "jobTitle": f["role"],
                        "worksFor": {"@id": SITE + "/#organisation"}},
                       **({"sameAs": f["liens"]} if f.get("liens") else {})) for f in fiches]
    if not auteurs_ld:
        auteurs_ld = [{"@type": "Organization", "name": "Komune Média", "url": SITE + "/"}]

    graphe = {"@context": "https://schema.org", "@graph": [ORG, {
        "@type": "NewsArticle",
        "@id": url + "#article",
        "headline": titre[:110],
        "name": titre,
        "description": description,
        "url": url,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "datePublished": iso,
        "dateModified": iso,
        "inLanguage": "fr-FR",
        "isAccessibleForFree": True,
        "author": auteurs_ld,
        "publisher": {"@id": SITE + "/#organisation"},
        "articleSection": "Société",
        "wordCount": len(texte_nu(corps).split()),
    }, {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Accueil", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Nos articles", "item": SITE + "/articles/"},
            {"@type": "ListItem", "position": 3, "name": titre, "item": url}]}]}
    if image:
        graphe["@graph"][1]["image"] = [pa.vignette(image, 1200)]

    meta = ('  <meta property="og:type" content="article">\n'
            '  <meta property="article:published_time" content="%s">\n' % e(iso))
    for f in fiches:
        meta += '  <meta property="article:author" content="%s">\n' % e(f["nom"])
    if precedent:
        meta += '  <link rel="prev" href="%s/articles/%s/">\n' % (SITE, identifiant(precedent))
    if suivant:
        meta += '  <link rel="next" href="%s/articles/%s/">\n' % (SITE, identifiant(suivant))

    couverture = ""
    if image:
        couverture = ('      <figure class="art-couverture"><img src="%s" srcset="%s 900w, %s 1400w" '
                      'sizes="(max-width: 1100px) 94vw, 1100px" alt="" '
                      'fetchpriority="high" decoding="async"></figure>\n' % (
                          e(pa.vignette(image, 1400)), e(pa.vignette(image, 900)), e(pa.vignette(image, 1400))))

    voisins = []
    if precedent:
        voisins.append('      <a class="voisin" href="../%s/"><p class="eyebrow">Article précédent</p>'
                       '<b>%s</b></a>' % (e(identifiant(precedent)), e(precedent.get("title") or "")))
    if suivant:
        voisins.append('      <a class="voisin" href="../%s/"><p class="eyebrow">Article suivant</p>'
                       '<b>%s</b></a>' % (e(identifiant(suivant)), e(suivant.get("title") or "")))

    suite = ""
    if memes:
        suite = ('    <section class="suite">\n      <h2>Du même auteur</h2>\n'
                 '      <div class="cartes">\n        %s\n      </div>\n    </section>\n'
                 % "\n        ".join(carte(a, auteurs, par_article) for a in memes))

    return (
        tete(titre_page, description, url, pa.vignette(image, 1200) if image else "", meta)
        + ld(graphe)
        + "</head>\n<body>\n  <div class=\"page\">\n"
        + nav("articles") + "\n"
        + fil([("", "Accueil"), ("articles/", "Nos articles"), (None, titre)]) + "\n"
        + '    <main class="canvas" id="contenu">\n'
        + '      <article>\n'
        + '      <header class="art-tete panel">\n'
        + '        <p class="eyebrow">Article de Komune Média</p>\n'
        + '        <h1>%s</h1>\n' % e(titre)
        + ('        <p class="art-chapo">%s</p>\n' % e(chapo) if chapo else "")
        + '        <div class="art-meta">%s<time class="art-date" datetime="%s">%s</time></div>\n' % (
            signature_html(fiches), e(iso), e(pa.date_lisible(iso)))
        + '      </header>\n'
        + couverture
        + '      <div class="art-corps panel">\n%s\n      </div>\n' % corps
        + '      </article>\n'
        + '      <div class="art-pied">\n'
        + '        <div class="encart sombre"><h2>Cet article vous a appris quelque chose&nbsp;?</h2>'
        + '<p>Komune est un média indépendant, sans publicité et sans actionnaire. Nos enquêtes vivent de vos dons.</p>'
        + '<a class="bouton" href="../../soutenir/">Nous soutenir</a></div>\n'
        + '        <div class="encart jaune"><h2>La newsletter</h2>'
        + '<p>Chaque semaine, on décortique l\'actualité, les récits dominants et les mécanismes qui façonnent notre société.</p>'
        + '<a class="bouton" href="https://komunemedia.substack.com/subscribe" target="_blank" rel="noopener noreferrer">S\'abonner gratuitement</a></div>\n'
        + '        <div class="encart blanc"><h2>Lire ailleurs</h2>'
        + '<p>Cet article a d\'abord paru dans notre newsletter. Vous pouvez le lire et le commenter là-bas.</p>'
        + '<a class="bouton clair" href="%s" target="_blank" rel="noopener noreferrer">Voir sur Substack ↗</a></div>\n' % e(article.get("url") or "")
        + '      </div>\n'
        + ('      <div class="voisins">\n%s\n      </div>\n' % "\n".join(voisins) if voisins else "")
        + suite
        + '    </main>\n'
        + pied(note=True) + "\n  </div>\n</body>\n</html>\n")



# ---------------------------------------------------------------- pages journalistes
def page_journaliste(f, articles, auteurs, par_article):
    url = "%s/journalistes/%s/" % (SITE, f["slug"])
    n = len(articles)

    description = ("%s, %s à Komune Média. %d article%s publié%s : %s." % (
        f["nom"], f["role"].lower(), n, "s" if n > 1 else "", "s" if n > 1 else "",
        texte_nu(", ".join(a.get("title") or "" for a in articles[:3]), 90)))[:158]

    personne = {"@type": "Person", "@id": url + "#personne", "name": f["nom"],
                "url": url, "jobTitle": f["role"],
                "worksFor": {"@id": SITE + "/#organisation"},
                "knowsAbout": ["immigration", "racisme", "antiracisme", "discriminations",
                               "droits LGBT", "féminisme", "droits humains"]}
    if f["photo"]:
        personne["image"] = f["photo"]
    if f["bio"]:
        personne["description"] = texte_nu(" ".join(f["bio"]), 280)
    if f["liens"]:
        personne["sameAs"] = f["liens"]

    graphe = {"@context": "https://schema.org", "@graph": [ORG, personne, {
        "@type": "ProfilePage",
        "@id": url + "#page",
        "url": url,
        "name": "%s - journaliste à Komune Média" % f["nom"],
        "mainEntity": {"@id": url + "#personne"},
        "inLanguage": "fr-FR"}, {
        "@type": "ItemList",
        "name": "Les articles de %s" % f["nom"],
        "numberOfItems": n,
        "itemListOrder": "https://schema.org/ItemListOrderDescending",
        "itemListElement": [{"@type": "ListItem", "position": i + 1,
                             "url": "%s/articles/%s/" % (SITE, identifiant(a)),
                             "name": a.get("title") or ""} for i, a in enumerate(articles)]}, {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Accueil", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "L'\u00e9quipe", "item": SITE + "/equipe/"},
            {"@type": "ListItem", "position": 3, "name": f["nom"], "item": url}]}]}

    rond = ('<img src="%s" alt="%s" width="170" height="170" decoding="async">' % (e(f["photo"]), e(f["nom"]))
            if f["photo"] else '<span class="ini" aria-hidden="true">%s</span>' % e(initiales(f["nom"])))
    bio = "".join('<p>%s</p>' % e(p) for p in f["bio"])

    return (
        tete("%s : ses articles chez Komune Média" % f["nom"], description, url,
             f["photo"] or "", '  <meta property="og:type" content="profile">\n')
        + ld(graphe)
        + "</head>\n<body>\n  <div class=\"page\">\n"
        + nav("equipe") + "\n"
        + fil([("", "Accueil"), ("equipe/", "L'équipe"), (None, f["nom"])]) + "\n"
        + '    <main class="canvas" id="contenu">\n'
        + '      <header class="jour-tete panel">\n'
        + '        <div class="jour-photo">%s</div>\n' % rond
        # le surtitre reprend la fonction de la personne (« Présidente et journaliste »), pas « Journaliste » pour tout le monde
        + '        <div>\n          <p class="eyebrow">%s · Komune Média</p>\n' % e(f["role"])
        + '          <h1>%s</h1>\n' % e(f["nom"])
        + ('          <div class="jour-bio">%s</div>\n' % bio if bio else "")
        + '          <p class="jour-compte">%d article%s publié%s sur komunemedia.fr</p>\n' % (
            n, "s" if n > 1 else "", "s" if n > 1 else "")
        + '        </div>\n      </header>\n'
        + '      <section class="suite">\n        <h2>Ses articles</h2>\n'
        + '        <div class="cartes">\n          %s\n        </div>\n      </section>\n'
        % "\n          ".join(carte(a, auteurs, par_article) for a in articles)
        + '    </main>\n'
        + pied() + "\n  </div>\n</body>\n</html>\n")


def page_liste_journalistes(fiches_comptees):
    url = SITE + "/journalistes/"
    noms = ", ".join(f["nom"] for f, _ in fiches_comptees[:8])
    description = ("Les journalistes de Komune Média : %s et %d autres. Qui écrit quoi, article par article."
                   % (noms, max(0, len(fiches_comptees) - 8)))[:158]
    graphe = {"@context": "https://schema.org", "@graph": [ORG, {
        "@type": "CollectionPage", "@id": url + "#page", "url": url,
        "name": "Les journalistes de Komune Média", "inLanguage": "fr-FR",
        "about": [{"@type": "Person", "name": f["nom"],
                   "url": "%s/journalistes/%s/" % (SITE, f["slug"])} for f, _ in fiches_comptees]}, {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Accueil", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Nos journalistes", "item": url}]}]}

    # Anna a demande que l'annuaire ne soit plus visible. On garde l'adresse
    # pour ne casser aucun lien, mais elle renvoie vers la page de l'equipe et
    # n'est plus indexee. Les 25 pages individuelles restent publiques.
    return (
        '<!DOCTYPE html>\n<html lang="fr">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<title>L\u2019\u00e9quipe de Komune M\u00e9dia</title>\n'
        '<link rel="canonical" href="%s/equipe/">\n'
        '<meta name="robots" content="noindex, follow">\n'
        '<meta http-equiv="refresh" content="0; url=%s/equipe/">\n'
        '<style>body{margin:0;min-height:100vh;display:grid;place-items:center;'
        'background:#fcf7e8;color:#1a1a1a;font-family:ui-sans-serif,system-ui,'
        '"Helvetica Neue",Arial,sans-serif;text-align:center;padding:24px}'
        'a{color:#332e32}</style>\n'
        '</head>\n<body>\n'
        '<p>Rendez-vous sur <a href="%s/equipe/">la page de l\u2019\u00e9quipe</a>.</p>\n'
        '</body>\n</html>\n' % (SITE, SITE, SITE))


# ---------------------------------------------------------------- signalement
ADRESSE_SIGNALEMENT = "komune.contact@gmail.com"

MOTIFS = [
    u"Injure",
    u"Diffamation",
    u"Incitation \u00e0 la haine ou \u00e0 la violence",
    u"Atteinte \u00e0 la vie priv\u00e9e",
    u"Harc\u00e8lement",
    u"Contenu mettant en danger un mineur",
    u"Autre contenu que j\u2019estime illicite",
]


def page_signaler():
    """La page qui explique comment nous signaler un contenu illicite."""
    url = SITE + "/signaler/"
    description = (u"Signaler \u00e0 Komune M\u00e9dia un commentaire ou un contenu que vous estimez "
                   u"illicite. Accus\u00e9 de r\u00e9ception et r\u00e9ponse sous 48 heures.")
    graphe = {"@context": "https://schema.org", "@graph": [ORG, {
        "@type": "WebPage", "@id": url + "#page", "url": url,
        "name": u"Signaler un contenu", "description": description,
        "inLanguage": "fr-FR", "isPartOf": {"@id": SITE + "/#organisation"}}, {
        "@type": "BreadcrumbList", "@id": url + "#fil", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Accueil", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": u"Signaler un contenu", "item": url}]}]}

    options = "".join(u'<option>%s</option>' % e(m) for m in MOTIFS)

    return (
        tete(u"Signaler un contenu", description, url, "", "", profondeur=1)
        + ld(graphe)
        + "</head>\n<body>\n  <div class=\"page\">\n"
        + nav("", profondeur=1) + "\n"
        + fil([("", "Accueil"), (None, u"Signaler un contenu")], profondeur=1) + "\n"
        + '    <main class="canvas" id="contenu">\n'
        + '      <header class="art-tete panel">\n'
        + '        <p class="eyebrow">Komune M\u00e9dia</p>\n'
        + '        <h1>Signaler un contenu</h1>\n'
        + '        <p class="art-chapo">Un commentaire ou un contenu publi\u00e9 par Komune vous para\u00eet '
          u'illicite ? Dites-le-nous. Nous accusons r\u00e9ception et nous retirons le contenu, ou nous vous '
          u'r\u00e9pondons, sous 48 heures.</p>\n'
        + '      </header>\n'
        + '      <div class="art-corps panel">\n'
        + '        <h2>Qui peut signaler</h2>\n'
        + '        <p>Tout le monde. Il n\u2019est pas n\u00e9cessaire d\u2019\u00eatre abonn\u00e9, inscrit, '
          u'ni d\u2019\u00eatre la personne vis\u00e9e par le contenu. Un signalement anonyme est recevable, mais '
          u'sans adresse de retour nous ne pourrons pas vous dire ce que nous en avons fait.</p>\n'
        + '        <h2>Ce qui peut \u00eatre signal\u00e9</h2>\n'
        + '        <p>Un commentaire ou un contenu que vous estimez illicite : injure, diffamation, '
          u'incitation \u00e0 la haine, atteinte \u00e0 la vie priv\u00e9e. Cela vaut pour les commentaires '
          u'laiss\u00e9s sous nos publications comme pour nos propres contenus, sur ce site, dans la newsletter '
          u'et sur nos r\u00e9seaux.</p>\n'
        + '        <p>Le d\u00e9saccord \u00e9ditorial n\u2019entre pas dans ce cadre. Si vous pensez qu\u2019une '
          u'information est inexacte, \u00e9crivez-nous \u00e0 la m\u00eame adresse en l\u2019indiquant : nous '
          u'traitons les corrections, mais ce n\u2019est pas la m\u00eame proc\u00e9dure.</p>\n'
        + '        <h2>Comment signaler</h2>\n'
        + '        <p>Par le formulaire ci-dessous, ou directement par courriel \u00e0 '
          u'<a href="mailto:%s">%s</a>. Dans les deux cas, donnez-nous <strong>le lien du contenu</strong> et '
          u'<strong>le motif</strong> : ce sont les deux \u00e9l\u00e9ments sans lesquels nous ne pouvons rien '
          u'faire.</p>\n' % (ADRESSE_SIGNALEMENT, ADRESSE_SIGNALEMENT)
        + '        <form class="signal-form" id="signal-form" novalidate>\n'
        + '          <p class="signal-champ"><label for="signal-lien">Lien du contenu</label>\n'
          '            <input type="url" id="signal-lien" name="lien" required '
          'placeholder="https://..." autocomplete="url"></p>\n'
        + '          <p class="signal-champ"><label for="signal-motif">Motif</label>\n'
          '            <select id="signal-motif" name="motif">%s</select></p>\n' % options
        + '          <p class="signal-champ"><label for="signal-texte">Pr\u00e9cisions '
          u'<span>(facultatif)</span></label>\n'
          '            <textarea id="signal-texte" name="texte" rows="5" '
          'placeholder="Ce qui vous para\u00eet illicite, et pourquoi."></textarea></p>\n'
        + '          <p class="signal-envoi"><button type="submit">Pr\u00e9parer le signalement</button></p>\n'
        + '          <p class="signal-note">Ce formulaire n\u2019envoie rien tout seul : il ouvre votre '
          u'logiciel de courrier avec le message d\u00e9j\u00e0 r\u00e9dig\u00e9, que vous relisez avant '
          u'd\u2019envoyer. Aucune donn\u00e9e ne quitte votre navigateur avant cela.</p>\n'
        + '        </form>\n'
        + '        <h2>Ce que nous nous engageons \u00e0 faire</h2>\n'
        + '        <p>Nous accusons r\u00e9ception de votre signalement, puis nous retirons le contenu ou '
          u'nous vous r\u00e9pondons en expliquant pourquoi nous ne le retirons pas. Dans les deux cas, '
          u'<strong>sous 48 heures</strong>.</p>\n'
        + '        <p>Les commentaires publi\u00e9s sous nos contenus sont mod\u00e9r\u00e9s par la '
          u'r\u00e9daction. Cette proc\u00e9dure de signalement s\u2019inscrit dans l\u2019article 6 de la '
          u'loi du 21 juin 2004 pour la confiance dans l\u2019\u00e9conomie num\u00e9rique.</p>\n'
        + '      </div>\n'
        + '    </main>\n'
        + '    <script>\n'
        + '      (function () {\n'
        + '        var f = document.getElementById("signal-form");\n'
        + '        if (!f) { return; }\n'
        + '        f.addEventListener("submit", function (ev) {\n'
        + '          ev.preventDefault();\n'
        + '          var lien = f.lien.value.trim();\n'
        + '          var motif = f.motif.value;\n'
        + '          var texte = f.texte.value.trim();\n'
        + '          var saut = String.fromCharCode(10);\n'
        + '          var corps = "Lien du contenu : " + (lien || "(a completer)") + saut\n'
        + '            + "Motif : " + motif + saut + saut\n'
        + '            + (texte ? "Precisions :" + saut + texte + saut + saut : "")\n'
        + '            + "Signale depuis komunemedia.fr/signaler";\n'
        + '          window.location.href = "mailto:%s"\n' % ADRESSE_SIGNALEMENT
        + '            + "?subject=" + encodeURIComponent("Signalement de contenu")\n'
        + '            + "&body=" + encodeURIComponent(corps);\n'
        + '        });\n'
        + '      }());\n'
        + '    </script>\n'
        + pied(profondeur=1) + "\n  </div>\n</body>\n</html>\n")


# ---------------------------------------------------------------- mentions legales
# Les informations que seule la redaction peut fournir sont rassemblees ici.
# Tant qu'une valeur vaut None, la page affiche la mention a completer plutot
# qu'une information inventee.
IDENTITE = {
    "denomination": u"KOMUNE.MEDIA",
    "forme": u"soci\u00e9t\u00e9 par actions simplifi\u00e9e au capital de 1 000 euros",
    "siege": u"61 rue de Lyon, 75012 Paris",
    "immatriculation": u"RCS Paris 948 729 272",
    "publication": u"Anna J\u00e9go, pr\u00e9sidente",
    "redaction": u"Jeannette Mari\u00e9",
    "cppap": u"1026 Z 95337",
    "telephone": u"07 77 06 64 32",
}


def _valeur(cle):
    v = IDENTITE.get(cle)
    return e(v) if v else '<span class="a-completer">\u00c0 compl\u00e9ter</span>'


def page_mentions():
    """Mentions legales du site."""
    url = SITE + "/mentions-legales/"
    description = (u"Mentions l\u00e9gales de Komune M\u00e9dia : \u00e9diteur, directeur de la publication, "
                   u"h\u00e9bergeur, traceurs, et mod\u00e9ration des commentaires.")
    graphe = {"@context": "https://schema.org", "@graph": [ORG, {
        "@type": "WebPage", "@id": url + "#page", "url": url,
        "name": u"Mentions l\u00e9gales", "description": description,
        "inLanguage": "fr-FR", "isPartOf": {"@id": SITE + "/#organisation"}}, {
        "@type": "BreadcrumbList", "@id": url + "#fil", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Accueil", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": u"Mentions l\u00e9gales", "item": url}]}]}

    cppap = ('        <h2>Service de presse en ligne</h2>\n'
             '        <p>Komune M\u00e9dia est reconnu service de presse en ligne par la Commission '
             u'paritaire des publications et agences de presse, certificat n\u00b0 %s.</p>\n'
             % e(IDENTITE["cppap"]) if IDENTITE["cppap"] else "")

    return (
        tete(u"Mentions l\u00e9gales", description, url, "", "", profondeur=1)
        + ld(graphe)
        + "</head>\n<body>\n  <div class=\"page\">\n"
        + nav("", profondeur=1) + "\n"
        + fil([("", "Accueil"), (None, u"Mentions l\u00e9gales")], profondeur=1) + "\n"
        + '    <main class="canvas" id="contenu">\n'
        + '      <header class="art-tete panel">\n'
        + '        <p class="eyebrow">Komune M\u00e9dia</p>\n'
        + '        <h1>Mentions l\u00e9gales</h1>\n'
        + '        <p class="art-chapo">Qui \u00e9dite ce site, qui l\u2019h\u00e9berge, ce qu\u2019il '
          u'd\u00e9pose sur votre appareil, et comment nous signaler un contenu.</p>\n'
        + '      </header>\n'
        + '      <div class="art-corps panel">\n'
        + '        <h2>\u00c9diteur</h2>\n'
        + '        <p>Le site komunemedia.fr est \u00e9dit\u00e9 par <strong>%s</strong>, %s.</p>\n'
          % (e(IDENTITE["denomination"]), _valeur("forme"))
        + '        <p><strong>Si\u00e8ge social</strong> : %s</p>\n' % _valeur("siege")
        + '        <p><strong>Immatriculation</strong> : %s</p>\n' % _valeur("immatriculation")
        + '        <p><strong>T\u00e9l\u00e9phone</strong> : %s</p>\n'
          % ('<a href="tel:+33777066432">%s</a>' % e(IDENTITE["telephone"])
             if IDENTITE["telephone"] else _valeur("telephone"))
        + '        <p><strong>Courriel</strong> : <a href="mailto:%s">%s</a></p>\n'
          % (ADRESSE_SIGNALEMENT, ADRESSE_SIGNALEMENT)
        + '        <h2>Direction de la publication et r\u00e9daction</h2>\n'
        + '        <p><strong>Directrice de la publication</strong> : %s</p>\n' % _valeur("publication")
        + '        <p><strong>R\u00e9dactrice en chef</strong> : %s</p>\n' % _valeur("redaction")
        + cppap
        + '        <h2>H\u00e9bergement</h2>\n'
        + '        <p><strong>Le site</strong> est h\u00e9berg\u00e9 par GitHub, Inc. (GitHub Pages), '
          u'88 Colin P. Kelly Jr. Street, San Francisco, CA 94107, \u00c9tats-Unis. '
          u'T\u00e9l\u00e9phone : +1 877 448 4820.</p>\n'
        + '        <p><strong>La newsletter</strong> est diffus\u00e9e par Substack Inc., San Francisco, '
          u'\u00c9tats-Unis. <strong>Les dons</strong> passent par Donorbox.</p>\n'
        + '        <h2>Traceurs et donn\u00e9es</h2>\n'
        + (('        <p>Ce site ne d\u00e9pose aucun cookie et n\u2019utilise aucun outil de publicit\u00e9 '
            u'ou de profilage. Nous ne savons pas qui vous \u00eates : nous savons seulement combien de fois '
            u'une page a \u00e9t\u00e9 lue.</p>\n'
            u'        <p>Les visites sont compt\u00e9es de fa\u00e7on anonyme avec GoatCounter, un outil libre. Il '
            u'rel\u00e8ve la page consult\u00e9e, le site d\u2019o\u00f9 vous venez, le type de navigateur et '
            u'd\u2019appareil, la largeur de l\u2019\u00e9cran, la langue et le pays. Il ne d\u00e9pose rien '
            u'dans votre navigateur et ne conserve pas votre adresse IP. Pour ne pas compter deux fois la '
            u'm\u00eame visite, il garde en m\u00e9moire, pendant huit heures au plus, une correspondance qui '
            u'n\u2019est pas enregistr\u00e9e. Ces statistiques sont h\u00e9berg\u00e9es en Allemagne et en '
            u'Finlande (Hetzner Online GmbH) et ne sont transmises \u00e0 personne.</p>\n')
           if COMPTEUR else
           ('        <p>Ce site ne d\u00e9pose aucun cookie et n\u2019utilise aucun outil de mesure '
            u'd\u2019audience, de publicit\u00e9 ou de profilage. Nous ne savons pas qui vous \u00eates '
            u'ni ce que vous lisez.</p>\n'))
        + '        <p>Une exception, limit\u00e9e et v\u00e9rifiable : certains \u00e9l\u00e9ments sont '
          u'charg\u00e9s depuis d\u2019autres serveurs, qui re\u00e7oivent donc votre adresse IP. Les polices de '
          u'caract\u00e8res viennent de Google Fonts, les images de couverture des articles de Substack%s.</p>\n'
          % (u', les vignettes des vid\u00e9os de YouTube et le comptage des visites de GoatCounter' if COMPTEUR
             else u' et les vignettes des vid\u00e9os de YouTube')
        + '        <p>Les lecteurs vid\u00e9o YouTube et Instagram ne se chargent qu\u2019\u00e0 votre clic.</p>\n'
        + '        <h2>Commentaires et signalement</h2>\n'
        + '        <p>Les commentaires publi\u00e9s sous nos contenus sont mod\u00e9r\u00e9s par la '
          u'r\u00e9daction. Si un commentaire ou un contenu vous para\u00eet illicite, vous pouvez nous le '
          u'signaler : la marche \u00e0 suivre et nos d\u00e9lais de r\u00e9ponse sont sur la page '
          u'<a href="../signaler/">Signaler un contenu</a>.</p>\n'
        + '        <h2>Propri\u00e9t\u00e9 intellectuelle</h2>\n'
        + '        <p>Les contenus publi\u00e9s par Komune M\u00e9dia sont prot\u00e9g\u00e9s par le droit '
          u'd\u2019auteur. Toute reprise suppose notre accord, sauf courte citation avec mention de la source '
          u'et lien vers l\u2019article.</p>\n'
        + '      </div>\n'
        + '    </main>\n'
        + pied(profondeur=1) + "\n  </div>\n</body>\n</html>\n")


# ---------------------------------------------------------------- recuperation des corps
def recupere_corps(slug, chercheur):
    """Telecharge l'article sur Substack et en garde le corps nettoye."""
    brut = chercheur("https://komunemedia.substack.com/p/" + slug).decode("utf-8", "replace")
    return corps_substack.nettoie(brut), corps_substack.signature_brute(brut)


def corps_de(article, chercheur, signatures):
    """Le corps d'un article, pris dans data/corps/ ou telecharge une fois pour toutes."""
    slug = identifiant(article)
    fichier = CORPS / (slug + ".html")
    if fichier.exists() and fichier.stat().st_size > 400:
        return fichier.read_text(encoding="utf-8"), False
    if chercheur is None:
        return "", False
    try:
        corps, sig = recupere_corps(slug, chercheur)
    except Exception as exc:  # noqa: BLE001 - un article injoignable n'arrete pas le reste
        print("  %s : injoignable (%s), on reessaiera au prochain passage." % (slug, exc))
        return "", False
    if len(texte_nu(corps)) < 200:
        print("  %s : corps trop court, on ne cree pas la page." % slug)
        return "", False
    CORPS.mkdir(parents=True, exist_ok=True)
    fichier.write_text(corps, encoding="utf-8")
    if sig and slug not in signatures:
        signatures[slug] = pa.noms_signature(sig)
    return corps, True


# ---------------------------------------------------------------- plan du site
def plan_du_site(articles, fiches_comptees):
    """Reecrit sitemap.xml : les pages fixes, puis les articles et les journalistes."""
    if not SITEMAP.exists():
        return False
    texte = SITEMAP.read_text(encoding="utf-8")
    debut = texte.find("<urlset")
    fin = texte.rfind("</urlset>")
    if debut < 0 or fin < 0:
        return False
    entete = texte[debut:texte.find(">", debut) + 1]

    fixes = []
    for m in re.finditer(r"  <url>\s*<loc>(.*?)</loc>.*?</url>\n", texte, re.S):
        if "/articles/" in m.group(1) and m.group(1) != SITE + "/articles/":
            continue
        if "/journalistes/" in m.group(1):
            continue
        if m.group(1).rstrip("/").endswith(("/signaler", "/mentions-legales")):
            continue
        fixes.append(m.group(0))

    recent = max([(a.get("date") or "")[:10] for a in articles] or [""])
    bouts = list(fixes)
    # Les deux pages d'information legale, toujours presentes.
    for chemin in ("signaler", "mentions-legales"):
        bouts.append("  <url>\n    <loc>%s/%s/</loc>\n    <lastmod>%s</lastmod>\n"
                     "    <changefreq>yearly</changefreq>\n    <priority>0.3</priority>\n  </url>\n"
                     % (SITE, chemin, recent))
    for f, _ in fiches_comptees:
        bouts.append("  <url>\n    <loc>%s/journalistes/%s/</loc>\n    <lastmod>%s</lastmod>\n"
                     "    <changefreq>monthly</changefreq>\n    <priority>0.6</priority>\n  </url>\n"
                     % (SITE, f["slug"], recent))
    for a in articles:
        iso = (a.get("date") or "")[:10]
        img = ""
        if (a.get("image") or "").strip():
            img = ("    <image:image>\n      <image:loc>%s</image:loc>\n"
                   "      <image:title>%s</image:title>\n    </image:image>\n"
                   % (html.escape(pa.vignette(a["image"], 1200), quote=False),
                      html.escape(a.get("title") or "", quote=False)))
        bouts.append("  <url>\n    <loc>%s/articles/%s/</loc>\n    <lastmod>%s</lastmod>\n"
                     "    <changefreq>yearly</changefreq>\n    <priority>0.8</priority>\n%s  </url>\n"
                     % (SITE, identifiant(a), iso, img))

    neuf = ('<?xml version="1.0" encoding="UTF-8"?>\n' + entete + "\n" + "".join(bouts) + "</urlset>\n")
    if neuf != texte:
        SITEMAP.write_text(neuf, encoding="utf-8")
        return True
    return False


SITEMAP_ACTU = RACINE / "sitemap-news.xml"


def plan_actualites(articles, jours=2):
    """sitemap-news.xml : les articles des deux derniers jours, au format Google Actualites."""
    import datetime
    limite = (datetime.date.today() - datetime.timedelta(days=jours)).isoformat()
    bouts = []
    for a in articles:
        iso = (a.get("date") or "")[:10]
        if iso and iso >= limite:
            bouts.append("  <url>\n    <loc>%s/articles/%s/</loc>\n    <news:news>\n"
                         "      <news:publication>\n        <news:name>Komune Média</news:name>\n"
                         "        <news:language>fr</news:language>\n      </news:publication>\n"
                         "      <news:publication_date>%s</news:publication_date>\n"
                         "      <news:title>%s</news:title>\n    </news:news>\n  </url>\n"
                         % (SITE, identifiant(a), iso, html.escape(a.get("title") or "", quote=False)))
    neuf = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">\n' + "".join(bouts) + "</urlset>\n")
    if not SITEMAP_ACTU.exists() or SITEMAP_ACTU.read_text(encoding="utf-8") != neuf:
        SITEMAP_ACTU.write_text(neuf, encoding="utf-8")
        return True
    return False


# ---------------------------------------------------------------- orchestration
def ecrire_tout(articles=None, chercheur=None):
    if articles is None:
        articles = json.loads((DATA / "articles.json").read_text(encoding="utf-8"))
    articles = [a for a in articles if (a.get("title") or "").strip() and (a.get("url") or "").strip()]
    # articles retires du site : brouillons publies par erreur (voir outils/redirections.py)
    articles = [a for a in articles if not any(("/p/" + s) in (a.get("url") or "") for s in RETIRES)]
    articles.sort(key=lambda a: (a.get("date") or ""), reverse=True)

    auteurs, par_article = registre()
    signatures = charge("signatures.json", {})

    # qui a ecrit quoi
    par_auteur = {}
    for a in articles:
        for nom in par_article.get(identifiant(a), []):
            par_auteur.setdefault(nom, []).append(a)

    DOSSIER_ARTICLES.mkdir(parents=True, exist_ok=True)
    DOSSIER_JOURNALISTES.mkdir(parents=True, exist_ok=True)

    # 1. le corps de chaque article ; 2. les pages. En deux temps, pour qu'une page ne renvoie (article precedent,
    # article suivant, « a lire aussi ») que vers des articles qui ont eux-memes leur page.
    neufs, ecrites = 0, 0
    corps_par_id = {}
    for a in articles:
        corps, telecharge = corps_de(a, chercheur, signatures)
        if telecharge:
            neufs += 1
            time.sleep(1.2)
        if corps:
            corps_par_id[identifiant(a)] = corps
    avec_page = [a for a in articles if identifiant(a) in corps_par_id]
    for i, a in enumerate(avec_page):
        ident = identifiant(a)
        corps = corps_par_id[ident]
        noms = par_article.get(ident, [])
        memes = []
        for nom in noms:
            for autre in par_auteur.get(nom, []):
                if identifiant(autre) != ident and identifiant(autre) in corps_par_id and autre not in memes:
                    memes.append(autre)
        page = page_article(a, corps, auteurs, par_article,
                            avec_page[i + 1] if i + 1 < len(avec_page) else None,
                            avec_page[i - 1] if i > 0 else None,
                            memes[:3])
        dossier = DOSSIER_ARTICLES / ident
        dossier.mkdir(parents=True, exist_ok=True)
        cible = dossier / "index.html"
        if not cible.exists() or cible.read_text(encoding="utf-8") != page:
            cible.write_text(page, encoding="utf-8")
            ecrites += 1

    # les signatures relevees au passage sont conservees pour la redaction
    (DATA / "signatures.json").write_text(
        json.dumps(signatures, ensure_ascii=False, indent=1), encoding="utf-8")

    fiches_comptees = sorted(
        ((fiche(auteurs, nom), len(lot)) for nom, lot in par_auteur.items()),
        key=lambda x: (-x[1], x[0]["nom"]))
    for f, _ in fiches_comptees:
        dossier = DOSSIER_JOURNALISTES / f["slug"]
        dossier.mkdir(parents=True, exist_ok=True)
        page = page_journaliste(f, par_auteur[f["nom"]], auteurs, par_article)
        cible = dossier / "index.html"
        if not cible.exists() or cible.read_text(encoding="utf-8") != page:
            cible.write_text(page, encoding="utf-8")
    (DOSSIER_JOURNALISTES / "index.html").write_text(
        page_liste_journalistes(fiches_comptees), encoding="utf-8")

    for dossier, contenu in (("signaler", page_signaler()),
                             ("mentions-legales", page_mentions())):
        d = RACINE / dossier
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(contenu, encoding="utf-8")

    plan_du_site([a for a in articles if (CORPS / (identifiant(a) + ".html")).exists()], fiches_comptees)
    plan_actualites([a for a in articles if (DOSSIER_ARTICLES / identifiant(a) / "index.html").exists()])

    print("Pages d'article ecrites : %d (dont %d corps telecharges)." % (ecrites, neufs))
    print("Pages de journaliste : %d." % len(fiches_comptees))
    return ecrites


if __name__ == "__main__":
    import sync_substack
    ecrire_tout(chercheur=sync_substack.recupere)
