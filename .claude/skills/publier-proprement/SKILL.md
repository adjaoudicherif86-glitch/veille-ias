---
name: publier-proprement
description: "À utiliser dès que l'utilisateur veut envoyer son travail sur GitHub (« envoie sur GitHub », « pousse », « push », « commit », « publie », « mets en ligne », « c'est bon, on valide ») pour un changement de veille-ias : code, config, site, agents, skills. Checklist avant publication (tests, secrets, données générées non committées, CLAUDE.md à jour, message de commit), puis pull --rebase, push et contrôle des workflows. Pas pour un robot qui n'a pas publié (épisode, promos) : voir reparer-workflow."
---

# Publier proprement

Les robots poussent sur `main` plusieurs fois par heure. Les hooks du projet bloquent déjà le pire : push forcé, secret dans un commit, données générées éditées.
Cette checklist couvre le reste.

## 1. Contrôles automatiques
```bash
python -X utf8 .claude/skills/publier-proprement/scripts/verifier.py
```
Le script fait six contrôles :
- données générées modifiées ;
- compilation des `.py` ;
- tests (`tests/`) ;
- secrets dans les lignes ajoutées (mêmes motifs que le hook) ;
- documentation oubliée ;
- retard sur `origin/main`.

Il sort avec le code 1 s'il y a un point bloquant. Corriger avant d'aller plus loin.

## 2. Relire ce qui part
- `git status` et `git diff --stat` : seulement les fichiers voulus.
- Données réécrites par un lancement local (`docs/data/*`, `docs/mode/*.json`, `docs/podcast/episodes.json`, `etat/`) : `git restore -- <fichiers>`. Ne jamais les committer, ne jamais vider `etat/`.
- Changement du site : page ouverte, console sans erreur, affichage à 375 px vérifié.
- Changement non trivial : faire passer le **relecteur** avant le commit.

## 3. Documentation
Mettre à jour `CLAUDE.md` ou `.claude/contexte/*.md` si le changement ajoute ou modifie l'un de ces éléments :
- un script, un workflow, un secret, un plafond ou une commande ;
- une règle ou un piège découvert (`pieges.md`) ;
- un agent, un hook ou un skill.

Rester court : une ligne suffit souvent.

## 4. Committer
- Ajouter les fichiers par nom (`git add fichier1 fichier2`), pas `git add -A`.
- Format du message : `Partie : ce qui change` (`Flair`, `Flair FM`, `Pièce Unique`, `Regroupement`, `Sources`, `Workflows`, `Claude Code`…), en français.
- Écrire le message dans un fichier puis `git commit -F <fichier>`, car le hook lit tout le texte de la commande.
- Pas d'identité git configurée : `git -c user.name=… -c user.email=… commit -F <fichier>`.
- Terminer par la ligne `Co-Authored-By` demandée par Claude Code.

## 5. Pousser
```bash
git pull --rebase origin main   # --autostash si des fichiers non committés traînent
git push
```
En cas de rejet (un robot vient de pousser) : refaire le pull --rebase puis le push. Jamais de `--force`.

## 6. Vérifier après le push
- `gh run list --limit 5` : les workflows déclenchés par le push (ex. `comptes.yml` pour `etat/x-brut.json`) et le prochain passage planifié sont verts.
- En cas d'échec : skill `reparer-workflow`.
- Site touché : GitHub Pages se met à jour en 1 à 2 minutes, recharger la page en ligne.

## Vérification finale
- [ ] `verifier.py` : « prêt à committer », sans point bloquant.
- [ ] Aucune donnée générée ni aucun secret dans le commit.
- [ ] Message au format `Partie : ce qui change`.
- [ ] `git status` est propre et `git log origin/main -1` montre le commit.
- [ ] Les workflows qui suivent sont verts.
