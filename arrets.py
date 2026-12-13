"""
Arrêts de la Cour de cassation (source officielle : API Judilibre, via PISTE).

Pour chaque arrêt en droit des entreprises en difficulté (DED) ou en droit
des sociétés (DS) : titrage, sommaire, « Réponse de la Cour » (motivation),
dispositif, indice de portée (niveau de publication, formation, solution)
et, si une clé Anthropic est fournie, une analyse « question / réponse / portée ».

Variables d'environnement (secrets GitHub) :
  JUDILIBRE_API_KEY   clé « KeyId » de l'application PISTE (obligatoire)
  ANTHROPIC_API_KEY   facultatif : active l'analyse automatique de la portée
"""
import json
import os
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from datetime import date, timedelta

URL_JUDILIBRE = os.environ.get("JUDILIBRE_API_URL", "https://api.piste.gouv.fr/cassation/judilibre/v1.0")


def _norm(t) -> str:
    t = unicodedata.normalize("NFD", str(t or ""))
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower()


def _cle(v):
    """Judilibre renvoie soit une clé ('b'), soit un libellé ('Publié au Bulletin')."""
    n = _norm(v)
    table = {"bulletin": "b", "rapport": "r", "lettre": "l", "communique": "c", "non publie": "n",
             "pleniere": "fp", "mixte": "fm", "section": "fs", "restreinte": "f"}
    for mot, k in table.items():
        if mot in n:
            return k
    return n


# ------------------------------------------------------------------ Judilibre
def _appel(chemin, params, cle):
    url = f"{URL_JUDILIBRE}/{chemin}?" + urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(url, headers={"KeyId": cle, "Accept": "application/json",
                                               "User-Agent": "VeilleJuridique/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def _exporter(cle, debut, fin, publications):
    lot, tout = 0, []
    while True:
        rep = _appel("export", {
            "jurisdiction": "cc", "type": "arret", "publication": publications,
            "date_start": debut.isoformat(), "date_end": fin.isoformat(),
            "batch_size": 1000, "batch": lot, "resolve_references": "true", "order": "desc",
        }, cle)
        tout += rep.get("results", [])
        if not rep.get("next_batch") or not rep.get("results"):
            return tout
        lot += 1


# ------------------------------------------------------------------ extraction
def _zone(d, nom):
    txt, zones = d.get("text") or "", (d.get("zones") or {}).get(nom) or []
    return "\n".join(txt[z["start"]:z["end"]].strip() for z in zones if "start" in z and "end" in z).strip()


def _reponse_de_la_cour(motivation: str) -> str:
    """Garde les passages « Réponse de la Cour » (rédaction des arrêts depuis 2019) ; sinon toute la motivation."""
    morceaux = re.split(r"\n\s*R[ée]ponse de la Cour\s*\n", "\n" + motivation + "\n")
    if len(morceaux) == 1:
        return motivation.strip()
    sorties = []
    for m in morceaux[1:]:
        m = re.split(r"\n\s*(?:Sur (?:le|la|les) .{0,80}moyens?|Enoncé du moyen|Énoncé du moyen|PAR CES MOTIFS)", m)[0]
        sorties.append(m.strip())
    return "\n\n[…]\n\n".join(sorties)


def _classer(d, regles_texte):
    titrage = " ".join(t.get("title", "") for t in d.get("titlesAndSummaries") or []) + " " + " ".join(map(str, d.get("themes") or []))
    t = _norm(titrage)
    if "entreprise en difficulte" in t or "entreprises en difficulte" in t:
        return "DED"
    if re.search(r"\b(societe|societes|groupement d'interet economique)\b", t):
        return "DS"
    # repli : mots-clés sur le titrage + sommaire
    return regles_texte(titrage + " " + (d.get("summary") or ""))


def _portee(pubs, formation, solution):
    etoiles, raisons = 1, []
    if "r" in pubs or "c" in pubs:
        etoiles = 4
        raisons.append("publié au Rapport annuel" if "r" in pubs else "accompagné d'un communiqué de la Cour")
    if "b" in pubs:
        etoiles = max(etoiles, 2)
        raisons.append("publié au Bulletin")
    if "l" in pubs:
        etoiles = max(etoiles, 2)
        raisons.append("signalé dans la Lettre de chambre")
    if formation in ("fs", "fp", "fm"):
        etoiles = min(4, max(etoiles, 2) + 1)
        raisons.append({"fs": "rendu en formation de section", "fp": "rendu en formation plénière de chambre",
                        "fm": "rendu en formation mixte"}[formation])
    if not raisons:
        raisons.append("non publié (arrêt d'espèce)")
    libelle = {1: "Faible", 2: "Notable", 3: "Forte", 4: "Majeure"}[etoiles]
    if solution and "cassation" in _norm(solution):
        raisons.append("cassation : la Cour censure la cour d'appel et énonce la règle")
    return {"etoiles": etoiles, "libelle": libelle, "explication": " · ".join(raisons)}


def _fiche(d, cat):
    pubs = sorted({_cle(p) for p in (d.get("publication") or [])})
    formation = _cle(d.get("formation"))
    solution = d.get("solution_alt") or d.get("solution") or ""
    ts = d.get("titlesAndSummaries") or []
    titrage = " ; ".join(t.get("title", "") for t in ts if t.get("title")) or " - ".join(map(str, d.get("themes") or []))
    sommaire = d.get("summary") or "\n\n".join(t.get("summary", "") for t in ts if t.get("summary"))
    motivation = _zone(d, "motivations")
    return {
        "id": d["id"], "cat": cat,
        "date": d.get("decision_date", ""), "numero": d.get("number", ""),
        "chambre": d.get("chamber") or "", "formation": d.get("formation") or "",
        "solution": str(solution).capitalize(), "publication": pubs, "ecli": d.get("ecli") or "",
        "titrage": titrage.strip(), "sommaire": sommaire.strip(),
        "reponse": _reponse_de_la_cour(motivation)[:6000],
        "dispositif": _zone(d, "dispositif")[:1500],
        "portee": _portee(pubs, formation, solution),
        "lien": f"https://www.courdecassation.fr/decision/{d['id']}",
        "_motivation": motivation,  # envoyée à l'IA, non stockée
    }


# ------------------------------------------------------------------ analyse IA (facultative)
SCHEMA_IA = {
    "type": "object",
    "properties": {
        "probleme": {"type": "string"},
        "reponse": {"type": "string"},
        "portee": {"type": "string"},
        "en_une_phrase": {"type": "string"},
    },
    "required": ["probleme", "reponse", "portee", "en_une_phrase"],
    "additionalProperties": False,
}

CONSIGNE_IA = (
    "Tu es juriste, spécialiste du droit des entreprises en difficulté et du droit des sociétés. "
    "On te donne un arrêt de la Cour de cassation (métadonnées, titrage, sommaire, motivation). "
    "Réponds en français, de façon précise et sobre, en te fondant uniquement sur le texte fourni :\n"
    "- probleme : la question de droit posée à la Cour (1 à 2 phrases) ;\n"
    "- reponse : la réponse de la Cour et la solution (rejet/cassation), avec les textes visés (2 à 4 phrases) ;\n"
    "- portee : la portée de l'arrêt (principe nouveau, confirmation, précision, revirement, arrêt d'espèce), "
    "en tenant compte du niveau de publication et de la formation, et ses conséquences pratiques (2 à 4 phrases). "
    "Si la portée est incertaine au vu du seul texte, dis-le plutôt que d'extrapoler ;\n"
    "- en_une_phrase : l'apport de l'arrêt en une phrase."
)


def _analyser(client, modele, a):
    contenu = (
        f"Date : {a['date']} — Pourvoi n° {a['numero']} — {a['chambre']} — {a['formation']}\n"
        f"Solution : {a['solution']} — Publication : {', '.join(a['publication']) or 'non publié'}\n\n"
        f"TITRAGE :\n{a['titrage']}\n\nSOMMAIRE :\n{a['sommaire'] or '(aucun)'}\n\n"
        f"MOTIVATION :\n{a['_motivation']}\n\nDISPOSITIF :\n{a['dispositif']}"
    )
    rep = client.beta.messages.create(
        model=modele,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA_IA}},
        system=CONSIGNE_IA,
        messages=[{"role": "user", "content": contenu}],
    )
    if rep.stop_reason != "end_turn":
        raise RuntimeError(f"réponse incomplète ({rep.stop_reason})")
    texte = next(b.text for b in rep.content if b.type == "text")
    return json.loads(texte)


def _client_ia():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None, None
    try:
        import anthropic
    except ImportError:
        print("! ANTHROPIC_API_KEY présent mais le paquet 'anthropic' n'est pas installé", file=sys.stderr)
        return None, None
    return anthropic, anthropic.Anthropic()


# ------------------------------------------------------------------ point d'entrée
def collecter(cfg_arrets, existants, regles_texte):
    """Renvoie (liste d'arrêts mise à jour, état de la collecte)."""
    cle = os.environ.get("JUDILIBRE_API_KEY", "").strip()
    if not cle:
        return existants, {"ok": False, "erreur": "Clé JUDILIBRE_API_KEY absente : voir le README pour l'obtenir."}

    connus = {a["id"]: a for a in existants}
    fin = date.today()
    jours = cfg_arrets.get("jours", 45) if connus else cfg_arrets.get("jours_premiere_collecte", 90)
    pubs = cfg_arrets.get("publications", ["b", "r", "l", "c"])
    try:
        bruts = _exporter(cle, fin - timedelta(days=jours), fin, pubs)
    except Exception as e:
        print(f"✗ Judilibre : {e}", file=sys.stderr)
        return existants, {"ok": False, "erreur": f"Judilibre : {str(e)[:150]}"}

    nouveaux = []
    for d in bruts:
        if not d.get("id"):
            continue
        cat = _classer(d, regles_texte)
        if cat not in ("DED", "DS"):
            continue
        fiche = _fiche(d, cat)
        if d["id"] in connus:  # on garde l'analyse IA déjà faite
            fiche["ia"] = connus[d["id"]].get("ia")
        else:
            nouveaux.append(fiche)
        connus[d["id"]] = fiche

    # analyse IA des arrêts qui n'en ont pas encore (plafonnée par collecte)
    anthropic, client = _client_ia()
    analyses = 0
    if client:
        modele = cfg_arrets.get("ia_modele", "claude-opus-5-5")
        plafond = cfg_arrets.get("ia_max_par_collecte", 25)
        a_faire = sorted((a for a in connus.values() if not a.get("ia") and a.get("_motivation")),
                         key=lambda a: (a["portee"]["etoiles"], a["date"]), reverse=True)[:plafond]
        for a in a_faire:
            try:
                a["ia"] = _analyser(client, modele, a)
                analyses += 1
            except anthropic.RateLimitError:
                print("! limite de débit Anthropic atteinte, suite à la prochaine collecte", file=sys.stderr)
                break
            except anthropic.APIStatusError as e:
                print(f"! analyse {a['numero']} : erreur API {e.status_code}", file=sys.stderr)
            except anthropic.APIConnectionError as e:
                print(f"! analyse {a['numero']} : connexion impossible ({e})", file=sys.stderr)
                break
            except (RuntimeError, ValueError, StopIteration) as e:
                print(f"! analyse {a['numero']} : {e}", file=sys.stderr)

    for a in connus.values():
        a.pop("_motivation", None)
    arrets = sorted(connus.values(), key=lambda a: a["date"], reverse=True)
    print(f"✓ Judilibre : {len(bruts)} arrêts publiés lus, {len(nouveaux)} nouveaux DED/DS, {analyses} analysés par l'IA")
    return arrets, {"ok": True, "lus": len(bruts), "nouveaux": len(nouveaux), "analyses": analyses,
                    "ia": bool(client)}
