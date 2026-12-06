"""Teste une boutique Shopify AVANT de l'ajouter à mode/boutiques.json, avec les vraies règles de mode/collecte.py.
Lecture seule : aucun fichier écrit, aucun appel Gemini.

Usage (depuis la racine du dépôt) :
  python -X utf8 .claude/skills/ajouter-boutique-piece-unique/scripts/tester_boutique.py domaine.com [--nom "Nom affiché"] [--collection sale] [--mixte] [--origine UE|UK|US]
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(RACINE / "mode"))
import collecte as c  # noqa: E402  (main() n'est pas lancé à l'import)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("domaine")
    ap.add_argument("--nom", default=None, help="nom affiché, comme dans boutiques.json (compte pour MARQUES_CONNUES)")
    ap.add_argument("--collection", default=None)
    ap.add_argument("--mixte", action="store_true")
    ap.add_argument("--origine", default="UE", choices=["UE", "UK", "US"])
    a = ap.parse_args()
    dom = a.domaine.removeprefix("https://").removeprefix("http://").strip("/")

    cfg = json.loads((RACINE / "mode/boutiques.json").read_text(encoding="utf-8"))
    for liste, msg in (("boutiques", "déjà déclarée"), ("ecartees", "ÉCARTÉE")):
        for x in cfg.get(liste, []):
            if x["domaine"] == dom:
                print(f"⚠ {dom} {msg} : {x.get('raison', x['nom'])}")

    dev, pays, livre_fr = c.boutique_meta(dom)
    print(f"Boutique : devise {dev}, pays {pays}, livre la France : {livre_fr if livre_fr is not None else 'inconnu'}")
    if livre_fr is False:
        sys.exit("⛔ Ne livre pas la France : collecte.py l'ignorerait.")

    nom = a.nom or dom.split(".")[0].capitalize()
    b = {"nom": nom, "domaine": dom, "collection": a.collection, "origine": a.origine, "mixte": a.mixte}
    brut = c.produits(b)
    if not brut:
        sys.exit("⛔ /products.json vide ou bloqué : pas Shopify, collection inexistante ou site qui refuse les robots.")
    hommes = c.ids_homme(b) or set() if a.mixte else None
    taux = c.taux_eur()
    gardes = [x for x in (c.analyser(p, b, dev, taux, hommes=hommes) for p in brut) if x]
    remises = [p for p in brut if any(float(v.get("compare_at_price") or 0) > float(v["price"]) for v in p.get("variants", []))]
    print(f"Catalogue : {len(brut)} produits, {len(remises)} avec un prix barré, {len(gardes)} gardés par les règles "
          f"(remise ≥ {c.REMISE_MIN} %, ≥ 2 tailles, ≤ {c.PRIX_MAX_EUR} €, pas de sport ni d'exclus)")
    if a.mixte:
        print(f"Genre : {Counter(x['genre'] for x in gardes)}")
    print(f"Catégories : {dict(Counter(x['categorie'] for x in gardes))}")
    for x in gardes[:8]:
        print(f"  {x['remise']:3} %  {x['prix_eur']:7.2f} €  {x['categorie']:11} {c.zone(x | {'enseigne': None}):9} {x['marque'][:18]:18} {x['nom'][:50]}")
    connue = c.MARQUES_CONNUES.search(" ".join({x["marque"] for x in gardes}) + " " + nom)
    print(f"MARQUES_CONNUES : {'oui (' + connue.group(0) + ')' if connue else 'non -> articles en onglet « pointu » sauf ajout à la regex'}")

    if gardes:
        verif = c.verifier_fr([dict(x) for x in gardes[:15]], taux)
        print(f"Prix France (15 premiers) : {len(verif)}/{min(15, len(gardes))} confirmés")
    marques = Counter(p.get("vendor") for p in brut).most_common(5)
    print(f"Multimarque ? marques principales : {marques}")


if __name__ == "__main__":
    main()
