---
name: ajouter-source-flair
description: Ajoute une nouvelle source d'actus IA à Flair (flux RSS, blog, recherche Google News, dépôt GitHub, modèles ou papiers Hugging Face, page de changements) dans sources.json, puis la teste en local. À utiliser quand on veut suivre un nouveau site, blog, labo, média ou dépôt dans la veille IA, ou qu'on demande pourquoi une source ne remonte rien. Pas pour les boutiques de Pièce Unique.
---

# Ajouter une source à Flair

Les sources sont déclarées dans `sources.json` (fichier éditable à la main). `veille.py` les lit toutes les 4 h (`veille.yml`) via `chasser()` : une source en panne va dans `sources_ko` de `meta.json` et ne bloque jamais les autres.

## 1. Choisir le bon `kind`
| kind | Quand | Champs obligatoires | Code |
|---|---|---|---|
| `rss` (défaut) | le site a un flux RSS/Atom | `nom`, `url` | `veille.chasser` (feedparser) |
| `github` | notes de version d'un dépôt | `nom`, `repo` (`propriétaire/nom`), option `filtre` (regex) | `primaires.py` |
| `page` | page de changements sans flux | `nom`, `url` (comparée au passage précédent) | `primaires.py` |
| `hf_modeles` / `hf_papiers` | Hugging Face | voir les blocs existants (`top`, `votes_min`) | `primaires.py` |

Pas de flux ? Essayer `<site>/feed`, `/rss.xml`, `/atom.xml`, ou une recherche Google News :
`https://news.google.com/rss/search?q=MOTS+CLES&hl=fr&gl=FR&ceid=FR:fr`.

## 2. Écrire le bloc
Copier un bloc voisin du même kind. Champs utiles :
- `type` : `officiel` (annonce de la société), `presse`, `recherche`, `communaute`, `fr` (média francophone), `primaire` (GitHub, HF, pages).
- `societe` : la société dont c'est le canal officiel (aide le regroupement et le score).
- `filtre_ia: true` pour un média généraliste (garde seulement les articles qui matchent `MOTS_IA` de `veille.py`).
- `max` : articles gardés par passage (défaut 25). Rester bas (8 à 15) pour une source bavarde.
- `rubrique: "controle"` seulement pour les sources de la rubrique contrôle.

## 3. Tester AVANT de l'ajouter (réseau seulement, sans IA, n'écrit rien)
```bash
python -X utf8 .claude/skills/ajouter-source-flair/scripts/tester_source.py '{"nom": "...", "url": "...", "type": "presse", "max": 15}'
python -X utf8 .claude/skills/ajouter-source-flair/scripts/tester_source.py "Nom d'une source existante"
```
Le script vérifie le format, collecte pour de vrai, compte les articles hors sujet IA et ceux déjà présents dans Flair, et estime le coût Gemini.
Il faut `pip install -r requirements.txt`.

## 4. Effets à garder en tête
- **Quota Gemini** : chaque nouvel article coûte 1 empreinte (lots de 20, cache `etat/embeddings.json`). Les analyses restent plafonnées par `MAX_ANALYSES` (20 par passage, toutes sources confondues) : une source bavarde en prive d'autres. Ne jamais monter les plafonds pour la faire passer.
- **Regroupement** : une source qui reprend les mêmes annonces qu'une source existante crée des doublons. `semantique.py` les fusionne (≥ 0,93 direct, 0,80–0,93 arbitrage IA plafonné par `MAX_ARBITRAGES`), mais cela consomme des arbitrages. Les ajouter seulement si elle apporte un angle ou une primeur.
- `type: officiel` pèse plus dans le score : le réserver au vrai canal de la société.

## 5. Vérification finale
- [ ] Le test affiche `Format : OK` et au moins un article, avec des dates récentes.
- [ ] Les articles hors sujet IA sont rares, ou `filtre_ia: true` est ajouté.
- [ ] Le nom et l'url ne sont pas déjà dans `sources.json`. Le JSON reste valide : `python -c "import json;json.load(open('sources.json',encoding='utf-8'))"`.
- [ ] Le bloc est ajouté à la main dans `sources.json`, et rien d'autre n'est modifié (pas `docs/data/`, ni `etat/`).
- [ ] Si `python veille.py` a été lancé en local : `git restore docs/ etat/` avant de committer.
- [ ] Commit `Sources : ajout de <nom>`, puis publication avec le skill `publier-proprement`.
- [ ] Après le passage suivant de `veille.yml` : la source n'est pas dans `sources_ko` de `docs/data/meta.json`.
