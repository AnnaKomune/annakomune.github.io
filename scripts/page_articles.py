#!/usr/bin/env python3
"""Regenere la liste d'articles de /articles/ a partir de data/articles.json.

La page est ecrite en dur (et non remplie par du JavaScript) pour que les
moteurs de recherche voient les titres, les extraits, les dates et les
couvertures sans avoir a executer de script.

Deux zones de la page sont remplacees, entre balises reperes :
  <!-- ARTICLES:DEBUT --> ... <!-- ARTICLES:FIN -->        la liste visible
  <!-- ARTICLES-LD:DEBUT --> ... <!-- ARTICLES-LD:FIN -->  les donnees structurees
Tout le reste de la page (design, textes, navigation) est laisse intact.

Utilisable seul :  python3 scripts/page_articles.py
"""
import html
RETIRES = ("test-3-les-femmes-qui-portent-le",)
import json
import re
import unicodedata
import urllib.parse
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DATA_FILE = RACINE / "data" / "articles.json"
PAGE_FILE = RACINE / "articles" / "index.html"
SITEMAP_FILE = RACINE / "sitemap.xml"

SITE = "https://www.komunemedia.fr"
DEBUT = "<!-- ARTICLES:DEBUT (genere par scripts/page_articles.py) -->"
FIN = "<!-- ARTICLES:FIN -->"
LD_DEBUT = "<!-- ARTICLES-LD:DEBUT (genere par scripts/page_articles.py) -->"
LD_FIN = "<!-- ARTICLES-LD:FIN -->"

CDN = "https://substackcdn.com/image/fetch/"
MOIS = ("janvier", "fevrier", "mars", "avril", "mai", "juin",
        "juillet", "aout", "septembre", "octobre", "novembre", "decembre")
MOIS_FR = ("janvier", "février", "mars", "avril", "mai", "juin",
           "juillet", "août", "septembre", "octobre", "novembre", "décembre")


def identifiant(article):
    """L'identifiant de l'article, repris de son adresse Substack."""
    return (article.get("url") or "").rstrip("/").rsplit("/p/", 1)[-1]


def adresse(article):
    """L'adresse de lecture : notre page quand elle existe, Substack sinon."""
    ident = identifiant(article)
    if ident and (RACINE / "articles" / ident / "index.html").exists():
        return "../articles/%s/" % ident, False
    return (article.get("url") or "").strip(), True


def noms_signature(valeur):
    """Les noms d'une signature, toujours sous forme de liste.

    data/signatures.json contient normalement une liste par article. La synchro
    Substack a deja ecrit une chaine (« Anna Jégo »), que le reste du code
    parcourait lettre par lettre : une fausse journaliste par lettre.
    """
    if isinstance(valeur, (list, tuple)):
        noms = valeur
    else:
        noms = re.split(r"\s*(?:,|&|\bet\b)\s*", str(valeur or ""))
    return [n.strip() for n in noms if n and n.strip()]


def _signatures():
    f = RACINE / "data" / "signatures.json"
    g = RACINE / "data" / "auteurs.json"
    sig = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    aut = json.loads(g.read_text(encoding="utf-8")) if g.exists() else {}
    fus = aut.get("fusions", {})
    fiches = aut.get("auteurs", {})
    out = {}
    for slug, noms in sig.items():
        propres = [fus.get(x, x) for x in noms_signature(noms)]
        out[slug] = [(nom, (fiches.get(nom) or {}).get("slug") or sans_accent(nom).replace(" ", "-"))
                     for nom in propres]
    return out


SIGNATURES = None


def signature_de(article):
    global SIGNATURES
    if SIGNATURES is None:
        SIGNATURES = _signatures()
    return SIGNATURES.get(identifiant(article), [])


def vignette(url, largeur):
    """Demande au CDN de Substack une version redimensionnee de la couverture.

    L'adresse d'origine n'est jamais modifiee dans data/articles.json : on ne
    fabrique ici que l'adresse d'affichage, pour ne pas charger des images de
    2 Mo dans une grille de vignettes."""
    if not url:
        return ""
    if url.startswith(CDN):
        return CDN + "w_%d,c_limit," % largeur + url[len(CDN):]
    if url.startswith("https://substackcdn.com/"):
        return url  # deja une vignette (miniatures YouTube par exemple)
    return CDN + "w_%d,c_limit,f_auto,q_auto:good,fl_progressive:steep/" % largeur + urllib.parse.quote(url, safe="")


def sans_accent(valeur):
    valeur = unicodedata.normalize("NFD", valeur or "")
    valeur = "".join(c for c in valeur if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", valeur).strip().lower()


def e(valeur):
    return html.escape(valeur or "", quote=True)


def date_lisible(iso):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", iso or "")
    if not m:
        return ""
    an, mois, jour = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return "%d %s %d" % (jour, MOIS_FR[mois - 1], an)


def extrait_court(valeur, limite=190):
    texte = re.sub(r"\s+", " ", (valeur or "")).strip()
    if len(texte) > limite:
        return texte[:limite - 3].rstrip() + "…"
    return texte


def carte(article, rang, vedette):
    """Une carte d'article. La premiere (vedette) est plus grande et porte l'extrait."""
    titre = (article.get("title") or "").strip()
    image = (article.get("image") or "").strip()
    extrait = extrait_court(article.get("excerpt") or "", 260)
    iso = (article.get("date") or "")[:10]

    if image:
        couverture = '<span class="cover"><img src="%s" alt="" %s decoding="async"></span>' % (
            e(vignette(image, 900 if vedette else 560)),
            'fetchpriority="high"' if rang == 0 else 'loading="lazy"')
    else:
        couverture = '<span class="cover"></span>'

    gens = signature_de(article)
    lien, dehors = adresse(article)
    return (
        '<a class="art%s" href="%s"%s>%s<span class="corps">%s<strong>%s</strong>%s%s</span></a>'
    ) % (" grande" if vedette else "", e(lien),
         ' target="_blank" rel="noopener"' if dehors else "", couverture,
         ('<time datetime="%s">%s</time>' % (e(iso), e(date_lisible(iso)))) if iso else "",
         e(titre),
         ("<span>%s</span>" % e(extrait)) if (vedette and extrait) else "",
         ("<em>Par %s</em>" % " et ".join(e(nom) for nom, _ in gens)) if gens else "")


def bloc_liste(articles):
    """La liste visible : le dernier article en grand, puis tous les autres en grille."""
    if not articles:
        return '  <div id="une"></div>\n  <div id="liste" class="grille-art" style="margin-top:22px"></div>'
    reste = "\n".join(carte(a, i, False) for i, a in enumerate(articles[1:], start=1))
    return ('  <div id="une">%s</div>\n'
            '  <div id="liste" class="grille-art" style="margin-top:22px">%s</div>'
            % (carte(articles[0], 0, True), reste))


def bloc_donnees(articles):
    """Donnees structurees : le blog, le fil d'Ariane, et la liste ordonnee des articles."""
    liste = []
    for i, article in enumerate(articles, start=1):
        ident = identifiant(article)
        interne = (RACINE / "articles" / ident / "index.html").exists()
        entree = {"@type": "ListItem", "position": i,
                  "url": (SITE + "/articles/%s/" % ident) if interne
                         else (article.get("url") or "").strip(),
                  "name": (article.get("title") or "").strip()}
        liste.append(entree)

    graphe = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Blog",
                "@id": SITE + "/articles/#blog",
                "url": SITE + "/articles/",
                "name": "Les articles de Komune Média",
                "description": "Des récits, des reportages et des décryptages pour mieux comprendre la société et la regarder autrement.",
                "inLanguage": "fr-FR",
                "publisher": {
                    "@type": "Organization",
                    "name": "Komune Média",
                    "url": SITE + "/",
                    "logo": {"@type": "ImageObject", "url": SITE + "/img/logo-komune.png"},
                },
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Accueil", "item": SITE + "/"},
                    {"@type": "ListItem", "position": 2, "name": "Nos articles", "item": SITE + "/articles/"},
                ],
            },
            {
                "@type": "ItemList",
                "@id": SITE + "/articles/#liste",
                "name": "Tous les articles de Komune Média",
                "numberOfItems": len(articles),
                "itemListOrder": "https://schema.org/ItemListOrderDescending",
                "itemListElement": liste,
            },
        ],
    }
    return ('  <script type="application/ld+json">\n' +
            json.dumps(graphe, ensure_ascii=False, indent=2) + "\n  </script>")


def remplacer(page, debut, fin, contenu, ou):
    i = page.find(debut)
    j = page.find(fin)
    if i < 0 or j < 0 or j < i:
        raise SystemExit("Balises reperes introuvables dans articles/index.html (%s)." % ou)
    return page[:i + len(debut)] + "\n" + contenu + "\n" + page[j:]


def maj_sitemap(articles):
    if not SITEMAP_FILE.exists() or not articles:
        return False
    recent = max((a.get("date") or "")[:10] for a in articles)
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", recent):
        return False
    texte = SITEMAP_FILE.read_text(encoding="utf-8")
    motif = re.compile(r"(<loc>%s/articles/</loc>\s*<lastmod>)(\d{4}-\d{2}-\d{2})(</lastmod>)" % re.escape(SITE))
    neuf = motif.sub(lambda m: m.group(1) + recent + m.group(3), texte, count=1)
    if neuf != texte:
        SITEMAP_FILE.write_text(neuf, encoding="utf-8")
        return True
    return False


def ecrire_page(articles=None):
    if articles is None:
        articles = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    articles = [a for a in articles if (a.get("title") or "").strip() and (a.get("url") or "").strip()]
    # articles retires du site : brouillons publies par erreur (voir outils/redirections.py)
    articles = [a for a in articles if not any(("/p/" + s) in (a.get("url") or "") for s in RETIRES)]
    articles.sort(key=lambda a: (a.get("date") or ""), reverse=True)

    page = PAGE_FILE.read_text(encoding="utf-8")
    page = remplacer(page, DEBUT, FIN, bloc_liste(articles), "liste")
    page = remplacer(page, LD_DEBUT, LD_FIN, bloc_donnees(articles), "donnees structurees")
    # Le compteur affiche sous la barre de recherche.
    page = re.sub(r'(<span id="compte-total">)\d+(</span>)', r"\g<1>%d\g<2>" % len(articles), page)
    # L'image de partage : la couverture du dernier article publie.
    derniere = next((vignette(a.get("image"), 1200) for a in articles if (a.get("image") or "").strip()), "")
    if derniere:
        for cle in ('property="og:image"', 'name="twitter:image"'):
            page = re.sub(r'(<meta %s content=")[^"]*(">)' % re.escape(cle),
                          lambda m: m.group(1) + html.escape(derniere, quote=True) + m.group(2), page, count=1)

    change = False
    if page != PAGE_FILE.read_text(encoding="utf-8"):
        PAGE_FILE.write_text(page, encoding="utf-8")
        change = True
    if maj_sitemap(articles):
        change = True
    print("articles/index.html : %d articles écrits en dur." % len(articles))
    return change


if __name__ == "__main__":
    ecrire_page()
