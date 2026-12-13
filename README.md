# ⚖️ Veille juridique automatique — 🔴 DED & 🔵 DS

Collecte automatiquement les actualités en **droit des entreprises en difficulté** (rouge)
et en **droit des sociétés** (bleu), et les rassemble dans une page interactive
(`docs/index.html`) qui se met à jour toute seule.

## Fichiers
| Fichier | Rôle |
|---|---|
| `veille.py` | Le robot : lit les flux RSS, classe DED/DS par mots-clés, garde l'historique, génère la page |
| `config.json` | **À personnaliser** : sources (flux RSS) et mots-clés |
| `gabarit.html` | Modèle de la page (couleurs, filtres…) |
| `.github/workflows/veille.yml` | Lance le robot 3×/jour sur GitHub, gratuitement |
| `docs/` | Résultat : `index.html` (la page) + `news.json` (les données) |

## Mise en ligne (une seule fois, ~5 min, gratuit)
1. Créez un compte sur github.com puis un **nouveau dépôt** (ex. `veille-juridique`).
2. Glissez-déposez tous les fichiers de ce dossier dans le dépôt (bouton *Add file → Upload files*).
   ⚠️ Le dossier `.github/workflows/` doit être inclus.
3. Onglet **Settings → Pages** : *Source = Deploy from a branch*, branche `main`, dossier `/docs`.
4. Onglet **Actions** → « Veille juridique automatique » → **Run workflow** (première collecte).
5. Votre page est en ligne sur `https://<votre-pseudo>.github.io/veille-juridique/` 🎉
   Elle se remplit ensuite toute seule à 6 h, 12 h et 18 h (heure de Paris en hiver),
   et la page ouverte se rafraîchit d'elle-même toutes les 15 min.

## Utilisation en local (sans GitHub)
```bash
python3 veille.py        # puis ouvrez docs/index.html dans votre navigateur
```
Pour l'automatiser : planificateur de tâches (Windows) ou `crontab -e` (Mac/Linux) :
`0 */6 * * * cd /chemin/veille-juridique && python3 veille.py`

## Fonctions de la page
- Cartes cliquables 🔴 DED / 🔵 DS / Tout / ✨ Nouveaux depuis votre dernière visite
- Recherche instantanée, filtres par période et par source, tri
- ⭐ Favoris et ✅ « lu / non lu » (mémorisés dans votre navigateur)
- Mots-clés cliquables, mode sombre 🌙, état de chaque source en bas de page

## Personnaliser
Dans `config.json` :
- ajoutez un flux : `{"nom": "...", "categorie": "DED" | "DS" | "auto", "url": "https://.../feed"}`
- un article n'est gardé que s'il contient au moins un mot-clé « fort » (pas dans `mots_faibles`) ;
- `mots_faibles` : mots trop généraux pour suffire seuls (associé, dirigeant, fusion…) ;
- `sources_exclues` : noms de sources à ignorer, ex. `["Nom du site"]` ;
- complétez les listes `mots_cles.DED` et `mots_cles.DS` (les sigles en MAJUSCULES sont sensibles à la casse) ;
- les changements de mots-clés s'appliquent aussi aux articles déjà collectés ;
- `jours_conserves` : durée de l'historique (180 jours par défaut).

Une source en panne n'arrête pas les autres : elle apparaît en ❌ dans « État des sources ».
