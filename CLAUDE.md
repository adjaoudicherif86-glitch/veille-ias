# CLAUDE.md : veille-ias

Un seul dépôt, trois produits gratuits qui tournent sur GitHub Actions et sont publiés par GitHub Pages (`main`, dossier `/docs`) :

- **Flair** : veille IA (collecte → IA → regroupement → histoires), site `docs/index.html`.
- **Flair FM** : podcast quotidien lu par « Rocco », construit à partir des données de Flair, onglet du même site.
- **Pièce Unique** : promos mode homme et relais de bons plans (dont X), site `docs/mode/index.html`.

Tout est en Python 3.12, sans framework ; quelques tests unitaires dans `tests/` (unittest, sans dépendance). Code, commentaires, commits et textes du site sont **en français**.

## Comment les parties s'enchaînent

```
sources.json ─► veille.py (toutes les 4 h, veille.yml)
                 ├─ primaires.py   notes de version, GitHub, Hugging Face
                 ├─ semantique.py  empreintes Gemini + arbitrage IA des doublons (zone 0,80–0,93)
                 ├─ analyse IA, brief du jour, 5 sujets à suivre
                 └─ histoires.py   rattache les actus à des histoires suivies
               ─► docs/data/items.json, meta.json, histoires.json  (+ mémoire dans etat/)

docs/data/* ─► podcast/episode.py (6 h 41 Paris, podcast.yml) ─► MP3 en Release + docs/podcast/episodes.json

mode/boutiques.json ─► mode/collecte.py + relais.py (toutes les heures, mode.yml) ─► docs/mode/data.json, relais.json
navigateur X ─► x_lecture.js ─► x_fusion.py ─► etat/x-brut.json (push) ─► comptes.yml ─► docs/mode/camino.json
```

Détails par partie :
- Flair FM : @.claude/contexte/flair-fm.md
- Pièce Unique (et relais X) : @.claude/contexte/piece-unique.md
- Pièges déjà rencontrés : @.claude/contexte/pieges.md

## Commandes locales

Syntaxe bash (Git Bash) ; sous PowerShell, les jokers `mode/*.py` ne sont pas développés.

```bash
pip install -r requirements.txt                        # Flair (feedparser, requests, trafilatura)
pip install requests numpy scipy lameenc               # Flair FM ; Pièce Unique n'a besoin que de requests
python -m py_compile veille.py histoires.py semantique.py primaires.py mode/*.py podcast/*.py   # vérification minimale, à lancer après toute modif
python -X utf8 -m unittest discover -s tests           # tests (modeles.py, réparation des fils d'histoire)
python veille.py                                       # sans LLM_API_KEY : collecte + regroupement par titres, sans IA
python mode/collecte.py                                # promos (FORCE_IA=1 pour forcer la notation IA)
python podcast/episode.py                              # épisode dans podcast/sortie/ (ignoré par Git), clé obligatoire
cd docs && python -m http.server 8000                  # site sur http://localhost:8000 et /mode/
```

- Clé en local : `$env:LLM_API_KEY="..."` (PowerShell), jamais écrite dans un fichier du dépôt.
- Lancer un script en local **réécrit les fichiers de données** : vérifier le résultat, puis `git restore docs/ etat/` avant de committer du code.
- Après une modif du site : ouvrir la page, contrôler la console du navigateur et l'affichage mobile (largeur 375 px).

## Règles du projet

**Gemini et quotas (offre gratuite)**
- Appels via l'endpoint compatible OpenAI `generativelanguage.googleapis.com/v1beta/openai/chat/completions`, clé `LLM_API_KEY`. `LLM_API_URL` et `LLM_MODEL` permettent de changer de fournisseur ou de modèle.
- Toujours une **liste de modèles de repli** (ex. `gemini-flash-latest` → `gemini-flash-lite-latest` → `gemini-2.5-flash-lite`) : sur 429/503, modèle suivant ou nouvel essai avec pause ; jamais un seul nom de modèle codé en dur.
- Un script doit **finir proprement sans clé ou quota épuisé** (sauter l'étape IA, garder les données précédentes), jamais planter le workflow.
- Respecter les pauses entre appels (`PAUSE_LLM`, lots de 20 pour les empreintes) et les plafonds (`MAX_ANALYSES`, `MAX_ARBITRAGES`, `HISTOIRES_LOTS_MAX`, `HISTOIRES_AUDITS_MAX`).
- Les noms de modèles Gemini changent souvent : préférer la détection automatique (`/models`) ou les alias `-latest`.

**Secrets** : uniquement dans les secrets GitHub (`LLM_API_KEY`, `X_BEARER_TOKEN`) ou des variables d'environnement locales. Jamais dans le code, un JSON, un commit ou un log.

**Données**
- Générés par les robots, **ne pas modifier à la main** : `docs/data/items.json`, `meta.json`, `histoires.json`, `docs/mode/data.json`, `relais.json`, `camino.json`, `fiabilite.json`, `docs/podcast/episodes.json`, et tout `etat/` (mémoire : ne jamais le vider).
- Éditables à la main (configuration) : `sources.json`, `docs/data/societes.json`, `annuaire.json`, `controle.json`, `mode/boutiques.json`, `mode/avis.json`, `docs/mode/blackfriday.json`.
- JSON écrits en UTF-8 avec `ensure_ascii=False`.

**Style du site**
- HTML/CSS/JS vanilla dans un seul fichier par site, aucun framework ni étape de build. Seules ressources externes : Google Fonts.
- Flair : variables CSS `--fond`, `--encre`, `--blaze` (orange), `--foret` (vert)… avec thème sombre ; polices Bricolage Grotesque (titres) et Atkinson Hyperlegible (texte).
- Pièce Unique : style média streetwear noir et blanc, `--sticker` jaune, `--rouge`, police Archivo.
- Réutiliser les variables existantes, garder le mobile d'abord, textes en français simple.

**Git** : les robots poussent sur `main` plusieurs fois par heure. Toujours `git pull --rebase origin main` juste avant `git push`. Messages de commit au format `Partie : ce qui change` (ex. `Pièce Unique : …`, `Flair FM : …`, `Regroupement : …`).

## Équipe de sous-agents (`.claude/agents/`)

Pour un changement non trivial : **architecte** (Opus, lecture seule : cause et plan) → accord de l'utilisateur → **developpeur** (Sonnet : applique le plan, rien de plus) → **testeur** (Sonnet : mesure sur copies des vraies données, sans Gemini, tests dans `tests/`) et **relecteur** (Opus, lecture seule : remarques classées par gravité) → corrections jusqu'à « OK pour commit ». **expert-actions** (Haiku) diagnostique les workflows GitHub Actions avec `gh`. Une petite modification se fait directement, sans l'équipe.

## Hooks (`.claude/settings.json`, scripts dans `.claude/hooks/`)

Garde-fous automatiques, exécutés par Claude Code (pas des consignes : ils s'appliquent toujours) :
- `demarrage.py` (SessionStart) : état du dépôt et 3 derniers échecs GitHub Actions dans le contexte.
- `garde_commandes.py` (avant Bash/PowerShell) : bloque suppressions en masse, push forcé, `reset --hard`, rebase, `--amend`, écriture shell dans un fichier généré. `git pull --rebase` reste permis.
- `garde_secrets.py` (avant `git commit`) : refuse le commit si une clé ou un jeton apparaît dans les lignes ajoutées.
- `garde_donnees.py` (avant Edit/Write) : refuse la modification d'un fichier généré (liste dans `commun.py`, à tenir à jour avec la section Données).
- `verif_python.py` (après Edit/Write d'un `.py`) : compilation (+ ruff s'il est installé) ; l'erreur revient à Claude.
- `tests_avant_fin.py` (Stop) : si du Python a changé, `python -m unittest discover -s tests` doit passer ; au plus 2 refus d'affilée.

Un message bloqué n'est pas un bug à contourner : expliquer à l'utilisateur et le laisser décider. Le hook de commandes lit tout le texte de la commande, message de commit compris : écrire le message dans un fichier et utiliser `git commit -F`. Même chose pour un script qui contient « git push » et « -f » : l'écrire avec l'outil Write, pas en heredoc.

## Skills (`.claude/skills/<nom>/SKILL.md`, chargés à la demande)

Méthodes pas à pas, avec un script d'aide dans `scripts/` (lecture seule, sans Gemini). Claude les charge seul d'après leur description, ou l'utilisateur tape `/<nom>` :
- `ajouter-source-flair` : déclarer et tester une source dans `sources.json` (`tester_source.py`).
- `ajouter-boutique-piece-unique` : boutique Shopify, enseigne ou `MARQUES_CONNUES`, test avec les vraies règles et le prix France (`tester_boutique.py`).
- `reparer-workflow` : échec GitHub Actions → cause → correctif → relance proposée (`diagnostic.py`) ; préchargé par l'agent expert-actions.
- `publier-proprement` : checklist avant commit et push (`verifier.py` : données générées, compilation, tests, secrets, doc, retard sur origin).

## Ne jamais faire

- Mettre une clé ou un jeton dans le dépôt, ou l'afficher dans un `print`.
- Modifier à la main un fichier généré, ou committer les données réécrites par un lancement local.
- Supprimer ou réinitialiser `etat/` (cache d'empreintes, arbitrages, pages déjà vues, prix suivis).
- `git push --force` sur `main` (seule exception existante : les étiquettes `audio-*` du podcast, poussées par le workflow).
- Ajouter un service payant, une dépendance lourde ou un framework front : le projet doit rester à 0 €. L'API X (`mode/camino.py`) est payante et reste désactivée tant qu'il n'y a pas de clé.
- Retirer un garde-fou (repli de modèle, plafond par passage, `timeout-minutes`, contrôle de durée des voix) pour « aller plus vite ».
- Supprimer les crédits des sources relayées (liens et codes promo Camino gardés tels quels).
