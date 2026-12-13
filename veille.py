#!/usr/bin/env python3
"""
Veille juridique automatique
  - DED : droit des entreprises en difficulté (rouge)
  - DS  : droit des sociétés (bleu)

Récupère les flux RSS/Atom listés dans config.json, classe chaque article
par mots-clés, fusionne avec l'historique (docs/news.json) et régénère la
page interactive docs/index.html.

Aucune dépendance : Python 3.9+ standard uniquement.
Usage :  python veille.py            (config.json -> docs/)
         python veille.py --config autre.json --sortie dossier/
"""
import argparse
import hashlib
import html
import json
import re
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import arrets as module_arrets

ICI = Path(__file__).resolve().parent
UA = "Mozilla/5.0 (compatible; VeilleJuridique/1.0)"
MAINTENANT = datetime.now(timezone.utc)


# ---------------------------------------------------------------- utilitaires
def sans_accents(txt: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", txt) if unicodedata.category(c) != "Mn")


def nettoyer_html(txt: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", txt or "")
    txt = html.unescape(txt)
    return re.sub(r"\s+", " ", txt).strip()


def lire_date(txt: str):
    if not txt:
        return None
    txt = txt.strip()
    try:
        d = parsedate_to_datetime(txt)  # RSS (RFC 822)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(txt.replace("Z", "+00:00"))  # Atom (ISO 8601)
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def enfant(el, *noms):
    """Premier sous-élément dont le nom local correspond (ignore les namespaces)."""
    for sub in el:
        local = sub.tag.rsplit("}", 1)[-1]
        if local in noms:
            return sub
    return None


def texte(el, *noms) -> str:
    sub = enfant(el, *noms)
    return (sub.text or "").strip() if sub is not None and sub.text else ""


# ---------------------------------------------------------------- récupération
def telecharger(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, */*"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def lire_flux(contenu: bytes, nom_flux: str):
    racine = ET.fromstring(contenu)
    items = [e for e in racine.iter() if e.tag.rsplit("}", 1)[-1] in ("item", "entry")]
    for it in items:
        titre = nettoyer_html(texte(it, "title"))
        lien = texte(it, "link")
        if not lien:  # Atom : <link href="..."/>
            l = enfant(it, "link")
            lien = l.get("href", "") if l is not None else ""
        resume = nettoyer_html(texte(it, "description", "summary", "content"))
        date = lire_date(texte(it, "pubDate", "published", "updated", "date"))
        source = texte(it, "source") or nom_flux
        # Google Actualités : "Titre - Nom du site"
        if "news.google." in lien and " - " in titre:
            titre, _, src = titre.rpartition(" - ")
            source = source if source != nom_flux else src
        if resume.startswith(titre[:40]):  # Google répète souvent le titre
            resume = ""
        if titre and lien:
            yield {"titre": titre, "lien": lien, "resume": resume[:400], "date": date, "source": source}


# ---------------------------------------------------------------- classement
def compiler(mots):
    regles = []
    for m in mots:
        m = m.strip()
        if m.isupper():  # sigle : sensible à la casse (SAS, SARL, AGS…)
            regles.append((m, re.compile(r"\b" + re.escape(m) + r"\b")))
        else:
            regles.append((m, re.compile(r"\b" + re.escape(sans_accents(m.lower())) + r"\b")))
    return regles


def classer(article, regles, indice):
    brut = f"{article['titre']} {article['resume']}"
    bas = sans_accents(brut.lower())
    scores, trouves = {}, {}
    for cat, liste in regles.items():
        hits = [m for m, rx in liste if rx.search(brut if m.isupper() else bas)]
        trouves[cat] = hits
        # un mot dans le titre compte double
        titre_bas = sans_accents(article["titre"].lower())
        scores[cat] = sum(2 if (rx.search(article["titre"] if m.isupper() else titre_bas)) else 1
                          for m, rx in liste if m in hits)
    if indice in scores:
        scores[indice] += 2
    meilleur = max(scores, key=scores.get)
    if scores[meilleur] == 0:
        return None, [], 0
    tags = sorted(set(trouves["DED"] + trouves["DS"]), key=str.lower)[:8]
    forts = [m for m in tags if m.lower() not in FAIBLES]
    return meilleur, tags, len(forts)


FAIBLES = set()  # mots trop généraux pour suffire seuls (rempli depuis config.json)


def cle_titre(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", sans_accents(t.lower()))[:90]


# ---------------------------------------------------------------- programme
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(ICI / "config.json"))
    ap.add_argument("--sortie", default=str(ICI / "docs"))
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    sortie = Path(args.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    regles = {cat: compiler(m) for cat, m in cfg["mots_cles"].items()}
    FAIBLES.update(m.lower() for m in cfg.get("mots_faibles", []))
    exclues = {x.lower() for x in cfg.get("sources_exclues", [])}

    def pertinent(art, indice="auto"):
        """Catégorie si l'article est pertinent, sinon None : il faut au moins un mot-clé « fort »."""
        if art["source"].lower() in exclues:
            return None, []
        cat, tags, nb_forts = classer(art, regles, indice)
        return (cat, tags) if cat and nb_forts else (None, [])

    # historique
    fichier_json = sortie / "news.json"
    ancien, arrets_existants = {}, []
    if fichier_json.exists():
        try:
            precedent = json.loads(fichier_json.read_text(encoding="utf-8"))
            arrets_existants = precedent.get("arrets", [])
            for a in precedent.get("articles", []):
                cat, tags = pertinent(a)  # les changements de config.json s'appliquent aussi à l'historique
                if cat:
                    a["cat"], a["tags"] = cat, tags
                    ancien[a["id"]] = a
        except (ValueError, KeyError):
            print("! news.json illisible, on repart de zéro", file=sys.stderr)

    vus_titres = {cle_titre(a["titre"]) for a in ancien.values()}
    nouveaux, etat_flux = 0, []
    for flux in cfg["flux"]:
        try:
            contenu = telecharger(flux["url"])
            lus = list(lire_flux(contenu, flux["nom"]))
        except Exception as e:  # un flux en panne ne bloque pas les autres
            print(f"✗ {flux['nom']} : {e}", file=sys.stderr)
            etat_flux.append({"nom": flux["nom"], "ok": False, "erreur": str(e)[:120]})
            continue
        gardes = 0
        for art in lus:
            cat, tags = pertinent(art, flux.get("categorie", "auto"))
            if cat is None:
                continue
            ident = hashlib.sha1(art["lien"].encode()).hexdigest()[:16]
            kt = cle_titre(art["titre"])
            if ident in ancien or kt in vus_titres:
                continue
            vus_titres.add(kt)
            ancien[ident] = {
                "id": ident, "cat": cat, "titre": art["titre"], "lien": art["lien"],
                "resume": art["resume"], "source": art["source"], "tags": tags,
                "date": (art["date"] or MAINTENANT).isoformat(timespec="minutes"),
                "ajoute": MAINTENANT.isoformat(timespec="minutes"),
            }
            gardes += 1
        nouveaux += gardes
        etat_flux.append({"nom": flux["nom"], "ok": True, "lus": len(lus), "nouveaux": gardes})
        print(f"✓ {flux['nom']} : {len(lus)} lus, {gardes} nouveaux")

    # purge des articles trop anciens
    limite = MAINTENANT - timedelta(days=cfg.get("jours_conserves", 180))
    articles = [a for a in ancien.values() if lire_date(a["date"]) and lire_date(a["date"]) >= limite]
    articles.sort(key=lambda a: a["date"], reverse=True)

    # arrêts de la Cour de cassation
    def regles_texte(txt):
        cat, _, nb_forts = classer({"titre": txt, "resume": ""}, regles, "auto")
        return cat if nb_forts else None

    arrets, etat_arrets = module_arrets.collecter(cfg.get("arrets", {}), arrets_existants, regles_texte)
    limite_arrets = (MAINTENANT - timedelta(days=cfg.get("arrets", {}).get("jours_conserves", 730))).date().isoformat()
    arrets = [a for a in arrets if a["date"] >= limite_arrets]

    donnees = {"maj": MAINTENANT.isoformat(timespec="minutes"), "flux": etat_flux, "articles": articles,
               "arrets": arrets, "etat_arrets": etat_arrets}
    fichier_json.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")

    gabarit = (ICI / "gabarit.html").read_text(encoding="utf-8")
    js = json.dumps(donnees, ensure_ascii=False).replace("</", "<\\/")
    (sortie / "index.html").write_text(gabarit.replace("/*__DONNEES__*/null", js), encoding="utf-8")

    print(f"\n→ {nouveaux} nouveaux articles ({len(articles)} au total), {len(arrets)} arrêts. Page : {sortie / 'index.html'}")


if __name__ == "__main__":
    main()
