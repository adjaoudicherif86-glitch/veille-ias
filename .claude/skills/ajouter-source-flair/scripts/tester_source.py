"""Teste une source d'actus IA AVANT de l'ajouter à sources.json, sans rien écrire ni appeler Gemini.

Usage (depuis la racine du dépôt) :
  python -X utf8 .claude/skills/ajouter-source-flair/scripts/tester_source.py '{"nom": "X", "url": "https://.../feed", "type": "presse"}'
  python -X utf8 .claude/skills/ajouter-source-flair/scripts/tester_source.py "Nom d'une source déjà déclarée"
"""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(RACINE))
import veille  # noqa: E402  (le module ne lance rien à l'import)
import primaires  # noqa: E402

# Le test lit le vrai etat/ (pages et modèles déjà vus) mais n'y écrit jamais :
# sinon le vrai passage suivant croirait la source déjà vue, et etat/ serait modifié.
primaires._sauver = lambda nom, valeur: None

TYPES = {"officiel", "presse", "recherche", "communaute", "fr", "primaire"}
KINDS = {"rss", "github", "hf_modeles", "hf_papiers", "page"}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    arg = sys.argv[1]
    sources = json.loads((RACINE / "sources.json").read_text(encoding="utf-8"))["sources"]
    if arg.lstrip().startswith("{"):
        src = json.loads(arg)
    else:
        src = next((s for s in sources if s["nom"].lower() == arg.lower()), None) or sys.exit(f"Source inconnue : {arg}")

    # 1. Format
    pb = []
    kind = src.get("kind", "rss")
    if not src.get("nom"):
        pb.append("« nom » manquant")
    if kind not in KINDS:
        pb.append(f"kind « {kind} » inconnu ({', '.join(sorted(KINDS))})")
    if src.get("type", "presse") not in TYPES:
        pb.append(f"type « {src.get('type')} » inconnu ({', '.join(sorted(TYPES))})")
    if kind == "github" and not src.get("repo"):
        pb.append("kind github : « repo » (propriétaire/nom) obligatoire")
    if kind in ("rss", "page") and not src.get("url"):
        pb.append("« url » obligatoire")
    if arg.lstrip().startswith("{"):
        if any(s["nom"].lower() == src.get("nom", "").lower() for s in sources):
            pb.append("une source porte déjà ce nom")
        if src.get("url") and any(s.get("url") == src["url"] for s in sources):
            pb.append("cette url est déjà déclarée")
    print("Format :", "OK" if not pb else "PROBLÈME")
    for p in pb:
        print("  -", p)

    # 2. Collecte réelle (réseau, sans IA, sans écriture)
    trouves, ok, ko = veille.chasser([src])
    if ko:
        print(f"Collecte : ÉCHEC -> {ko[0]['erreur']}")
        sys.exit(1)
    print(f"Collecte : {len(trouves)} article(s) gardé(s) (max {src.get('max', 25)})")
    for a in trouves[:8]:
        print(f"  {a['date'][:10]}  {a['titre'][:100]}")

    # 3. Pertinence et doublons
    hors_ia = [a for a in trouves if not veille.MOTS_IA.search(f"{a['titre']} {a['extrait']}")]
    if hors_ia and not src.get("filtre_ia"):
        print(f"Hors sujet IA : {len(hors_ia)}/{len(trouves)} -> envisager \"filtre_ia\": true")
    try:
        connus = {i["lien"] for i in json.loads((RACINE / "docs/data/items.json").read_text(encoding="utf-8"))}
    except (OSError, ValueError, KeyError):
        connus = set()
    deja = sum(a["lien"] in connus for a in trouves)
    print(f"Déjà dans Flair (même lien) : {deja}/{len(trouves)}")

    # 4. Coût en quota Gemini (estimation du premier passage)
    neufs = len(trouves) - deja
    print(f"Quota : ~{neufs} empreinte(s) (lots de 20) au premier passage ; analyses plafonnées à "
          f"MAX_ANALYSES={veille.MAX_ANALYSES} par passage, partagées avec les {len(sources)} sources.")


if __name__ == "__main__":
    main()
