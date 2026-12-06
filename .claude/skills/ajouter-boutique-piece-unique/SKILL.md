---
name: ajouter-boutique-piece-unique
description: Ajoute une boutique, une e-shop ou une marque de vêtements homme à Pièce Unique (site de promos mode) - bloc dans mode/boutiques.json pour Shopify, module enseignes.py pour une grande enseigne, ou MARQUES_CONNUES pour la mettre en avant - puis vérifie prix France, remises et stock. À utiliser quand on veut suivre une nouvelle marque ou boutique de mode, ou qu'une marque n'apparaît pas dans les promos. Pas pour les sources d'actus IA de Flair.
---

# Ajouter une boutique ou une marque à Pièce Unique

Collecte : `mode/collecte.py` (toutes les heures, `mode.yml`). Règles codées en haut du fichier :
- `REMISE_MIN = 30` (%) ;
- au moins 2 tailles disponibles ;
- `PRIX_MAX_EUR = 200` ;
- exclusions `EXCLURE`, `SPORT` et femme/enfant ;
- catégories `CATEGORIES` ;
- `PLAFONDS` par catégorie (chaussures 130, veste 150, surchemise et maille 100, sinon 90 €).

Pour être dans l'onglet principal, il faut les trois : marque dans `MARQUES_CONNUES`, prix sous le plafond, `origine: "UE"`. Sinon l'article va dans « Indés & pointu » (fonction `zone`).

## 1. Quel cas ?
- **Boutique Shopify** (`https://domaine/products.json` renvoie du JSON) : bloc dans `mode/boutiques.json`. C'est le cas le plus courant.
- **Grande enseigne hors Shopify** (comme Zara, Uniqlo, Carhartt WIP) : fonction dans `mode/enseignes.py`, à brancher dans la boucle `for f in (enseignes.zara, …)` de `collecte.main()`. Explorer d'abord l'API avec une sonde (`mode/sonde*.py` + `mode-sonde*.yml`) : c'est un changement non trivial, à faire avec l'architecte.
- **Marque déjà vendue par une boutique suivie** (multimarque) : seulement l'ajouter à `MARQUES_CONNUES` si elle doit être mise en avant.

## 2. Tester la boutique (lecture seule, sans IA, avec les vraies règles)
```bash
python -X utf8 .claude/skills/ajouter-boutique-piece-unique/scripts/tester_boutique.py domaine.com --nom "Nom affiché" [--collection sale] [--mixte] [--origine UE|UK|US]
```
Le script affiche :
- la devise et la livraison en France (`/meta.json`), et les produits lus ;
- les articles gardés par `analyser()`, les catégories et la zone principal ou pointu ;
- la présence dans `MARQUES_CONNUES` et la vérification au prix France (`verifier_fr`) ;
- les marques vendues (multimarque ou non) ;
- une alerte si le domaine est déjà déclaré ou dans `ecartees`.

Lecture du résultat :
- 0 produit : ce n'est pas du Shopify, ou le site bloque les robots.
- Peu d'articles gardés et beaucoup de prix barrés : remises < 30 % ou une seule taille. C'est normal, il faut ajouter `veille: true`.
- Prix France non confirmés : la promo n'existe pas sur le marché français. Ne pas ajouter la boutique.

## 3. Écrire le bloc dans `mode/boutiques.json`
Copier un bloc voisin :
```json
{"domaine": "exemple.com", "nom": "Exemple", "collection": null, "origine": "UE", "styles": ["streetwear"], "pays": "FR"}
```
- `collection` : le handle de la collection des soldes (`sale`…), ou `null` pour tout lire et garder les remises.
- `origine` : `UE`, `UK` ou `US` (frais d'import ; seule l'UE va dans l'onglet principal).
- `pays` : pays d'expédition (FR mis en avant).
- `styles` : `streetwear`, `workwear`, `minimal`, `oldmoney`… (indice pour l'IA).
- `mixte: true` si la boutique vend aussi pour femme (lecture de la collection homme).
- `multi: true` pour une boutique multimarque.
- `veille: true` si elle n'a pas de remise aujourd'hui (surveillée pour les soldes et le Black Friday).
- Avis mauvais (Trustpilot, commandes non livrées) : la mettre dans `ecartees` avec une `raison`, pas dans `boutiques`.

## 4. Mettre la marque en avant (si besoin)
Ajouter le nom à la regex `MARQUES_CONNUES` de `mode/collecte.py` : en minuscules, avec `.?` pour les variantes d'écriture. Garder le style Camino : streetwear, workwear, un peu d'old money, marques connues, pas de sport.
Ne pas toucher `REMISE_MIN`, `PRIX_MAX_EUR` ni `PLAFONDS` pour une seule boutique : ces seuils valent pour tout le site.

## 5. Vérification finale
- [ ] Le test montre des articles gardés et les prix France confirmés, ou `veille: true` si aucune remise aujourd'hui.
- [ ] La boutique livre la France (ou c'est inconnu, dans ce cas l'indiquer) et n'est pas dans `ecartees`.
- [ ] `mode/boutiques.json` est valide : `python -c "import json;json.load(open('mode/boutiques.json',encoding='utf-8'))"`.
- [ ] Si `collecte.py` a été touché : `python -m py_compile mode/collecte.py` et les tests passent.
- [ ] `docs/mode/data.json` et `etat/` ne sont pas modifiés (`git restore` après un lancement local de `collecte.py`).
- [ ] Commit `Pièce Unique : ajout de <boutique>`, publication avec `publier-proprement`, puis le passage suivant de `mode.yml` liste la boutique dans son bilan.
