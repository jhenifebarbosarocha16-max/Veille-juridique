# ⚖️ Veille juridique automatique — 🔴 DED & 🔵 DS

Collecte automatiquement, en **droit des entreprises en difficulté** (rouge) et en
**droit des sociétés** (bleu) :

- **les arrêts de la Cour de cassation** (source officielle Judilibre) avec, pour chacun :
  titrage, **sommaire officiel**, **« Réponse de la Cour »** (motivation), dispositif,
  **indice de portée** (★ à ★★★★ selon la publication au Bulletin / Rapport / Lettre,
  la formation et la solution) et, en option, une **analyse IA « question posée / réponse / portée »** ;
- **les actualités** juridiques (Google Actualités, Dalloz Actualité, Village de la Justice…).

Le tout dans une page interactive (`docs/index.html`) qui se met à jour toute seule.

## 🔑 Activer les arrêts (clé Judilibre, gratuite)
1. Créez un compte sur **piste.gouv.fr** (portail officiel des API de l'État).
2. Acceptez les conditions d'utilisation de l'API **JUDILIBRE** (environnement *Production*).
3. Menu **Applications → Créer une application** (Production), cochez l'API **JUDILIBRE**, validez.
4. Ouvrez l'application et copiez sa **clé API** (*API Key / KeyId*).
5. Sur GitHub, dans votre dépôt : **Settings → Secrets and variables → Actions → New repository secret**
   - Name : `JUDILIBRE_API_KEY` — Secret : la clé copiée → **Add secret**.
6. Onglet **Actions → Veille juridique automatique → Run workflow**.

## 🤖 (Facultatif) Analyse de la portée par IA
Sans cette option, la page affiche déjà le sommaire officiel, la motivation et l'indice de portée.
Avec, chaque arrêt reçoit en plus un résumé « ❓ question / ⚖️ réponse / 🎯 portée / 💡 apport en une phrase ».
1. Créez un compte sur **platform.claude.com** (service payant, à l'usage : quelques centimes par arrêt,
   soit en général quelques euros par mois ; 25 arrêts maximum analysés par collecte, réglable).
2. Créez une **clé API**, puis ajoutez-la dans GitHub comme ci-dessus sous le nom `ANTHROPIC_API_KEY`.
L'IA se fonde uniquement sur le texte de l'arrêt ; son analyse reste une aide à relire, pas un avis juridique.

## Fichiers
| Fichier | Rôle |
|---|---|
| `veille.py` | Le robot : lit les flux RSS, classe DED/DS par mots-clés, garde l'historique, génère la page |
| `arrets.py` | Récupère les arrêts (Judilibre), extrait sommaire / « Réponse de la Cour » / dispositif, calcule la portée, analyse IA facultative |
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
- rubrique `arrets` : niveaux de publication suivis (`b` Bulletin, `r` Rapport, `l` Lettre, `c` communiqué, `n` non publiés), durée, modèle IA et plafond d'analyses ;
- ajoutez un flux : `{"nom": "...", "categorie": "DED" | "DS" | "auto", "url": "https://.../feed"}`
- un article n'est gardé que s'il contient au moins un mot-clé « fort » (pas dans `mots_faibles`) ;
- `mots_faibles` : mots trop généraux pour suffire seuls (associé, dirigeant, fusion…) ;
- `sources_exclues` : noms de sources à ignorer, ex. `["Nom du site"]` ;
- complétez les listes `mots_cles.DED` et `mots_cles.DS` (les sigles en MAJUSCULES sont sensibles à la casse) ;
- les changements de mots-clés s'appliquent aussi aux articles déjà collectés ;
- `jours_conserves` : durée de l'historique (180 jours par défaut).

Une source en panne n'arrête pas les autres : elle apparaît en ❌ dans « État des sources ».
