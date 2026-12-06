---
name: reparer-workflow
description: À utiliser en premier dès qu'un robot GitHub Actions de veille-ias semble en panne ou qu'une publication attendue manque - « le robot a planté », « pas d'épisode ce matin », « le site n'est pas à jour », « les promos n'ont pas bougé », action en rouge, cron qui n'a pas tourné (Flair, Flair FM, Pièce Unique, relais X, notifs). Lit les journaux avec gh, distingue un cron sauté d'une vraie panne, identifie la cause, corrige, puis propose la relance.
---

# Réparer un workflow GitHub Actions

## 1. Voir ce qui a échoué
```bash
python -X utf8 .claude/skills/reparer-workflow/scripts/diagnostic.py              # derniers échecs (7 j), un par workflow
python -X utf8 .claude/skills/reparer-workflow/scripts/diagnostic.py podcast.yml  # taux de réussite d'un workflow
python -X utf8 .claude/skills/reparer-workflow/scripts/diagnostic.py --run <id>   # un passage précis
```
Le script montre les lignes juste avant `##[error]` et la cause probable. Si besoin, à la main :
`gh run list --workflow <fichier>.yml --limit 20`, `gh run view <id> --log-failed`.

« N'a pas tourné » n'est pas forcément une panne : GitHub saute ou retarde beaucoup de crons.
Comparer les passages prévus aux passages réels, avec `gh run list --workflow X --json createdAt,event` et `git log --format='%h %ci %s' -20`, avant de conclure.

## 2. Les workflows
| Fichier | Rôle | Cron (UTC) | Secrets |
|---|---|---|---|
| `veille.yml` | Flair : chasse + IA | `17 */4` | LLM_API_KEY |
| `podcast.yml` | Flair FM | `41 5`, rattrapages `41 9/14/19` | LLM_API_KEY |
| `mode.yml` | Pièce Unique : promos | toutes les heures (`23 *`) | LLM_API_KEY |
| `comptes.yml` | relais X | push de `etat/x-brut.json` | LLM_API_KEY |
| `camino.yml` | API X payante | `11 9,15,21` | X_BEARER_TOKEN (absent = ne fait rien) |
| `notifs.yml` | notifs téléphone | après `mode.yml` et `comptes.yml` (workflow_run) | VAPID_PRIVE, PU_ABONNEMENT |
| `mode-fiabilite.yml` | avis boutiques | lundi `37 6` | LLM_API_KEY |
| `mode-sonde*.yml`, `podcast-essais.yml` | essais manuels | - | - |

## 3. Causes fréquentes et correctifs
| Cause (vue dans ce dépôt) | Signe dans le journal | Correctif |
|---|---|---|
| Quota Gemini épuisé | `429`, `RESOURCE_EXHAUSTED`, « Aucun modèle n'a pu… » | Rien à coder si le script finit proprement : attendre ou relancer plus tard. S'il plante : ajouter le repli au modèle suivant et une sortie propre sans IA (règle CLAUDE.md). |
| Modèle Gemini disparu | `404` sur `models/…` | Alias `-latest` ou détection `/models`, jamais un nom en dur. |
| Conflit de push entre robots | `Updates were rejected`, `failed to push some refs` | Boucle `git pull --rebase origin main` puis `git push`, 3 essais (copier celle de `mode.yml`). |
| Secret absent | `il manque le secret X`, variable vide | `gh secret list` (noms seulement). L'utilisateur ajoute le secret lui-même dans Settings > Secrets. |
| Site source bloqué | `403`, Cloudflare, `timeout` sur une URL | Normalement isolé (`sources_ko`). Si ça fait tomber le script : `try/except` autour de la source. |
| Délai dépassé | `exceeded the maximum execution time` | Lots plus petits et chronomètre interne (ex. `comptes.py`). Ne jamais supprimer `timeout-minutes`. |
| `git add` d'un fichier absent | `pathspec … did not match` | N'ajouter le fichier que s'il existe : `[ -f "$f" ] && git add "$f"`. |
| Bug Python | `Traceback` | Reproduire en local (`python -X utf8 <script>`, sans clé si possible), corriger, ajouter un test dans `tests/`. |

Les pièges détaillés sont dans `.claude/contexte/pieges.md`.

## 4. Corriger
- Petite correction (YAML, try/except) : directement. Changement non trivial : architecte, puis accord de l'utilisateur, puis développeur.
- Ne jamais retirer un garde-fou (repli de modèle, plafond, `timeout-minutes`) pour faire passer le workflow.
- Committer `Workflows : …` (ou la partie concernée), puis publier avec le skill `publier-proprement`.

## 5. Relancer et vérifier
- Proposer la relance à l'utilisateur, ne pas la lancer sans son accord : `gh workflow run <fichier>.yml` (ou `gh run rerun <id> --failed` si le code n'a pas changé).
- Suivre : `gh run watch <id>` ou `gh run list --workflow <fichier>.yml --limit 1`.

## Vérification finale
- [ ] La cause est nommée avec l'extrait de journal (court, sans secret).
- [ ] Le correctif traite la cause, et ne se contente pas de masquer l'erreur.
- [ ] `python -m py_compile` et les tests passent en local.
- [ ] Le passage relancé (ou le suivant planifié) est vert : `diagnostic.py <fichier>.yml`.
- [ ] Les données publiées sont à jour : date de `docs/data/meta.json`, `docs/mode/data.json` ou `docs/podcast/episodes.json`.
