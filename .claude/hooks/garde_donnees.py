"""
Hook PreToolUse (Edit, Write, NotebookEdit) : interdit de modifier à la main un fichier de données
généré par les robots (docs/data/items.json, etat/…). La liste est dans commun.py, tirée de CLAUDE.md
et des workflows (.github/workflows/*.yml : fichiers passés à « git add » par les robots).

Les fichiers de configuration modifiés à la main (blackfriday.json, avis.json, sources.json…) restent autorisés.
"""
import sys

from commun import bloquer, chemin_relatif, est_donnee_generee, lire_entree


def main():
    entree = lire_entree()
    outil = entree.get("tool_input") or {}
    rel = chemin_relatif(outil.get("file_path") or outil.get("notebook_path"))
    if est_donnee_generee(rel):
        bloquer(f"⛔ Modification bloquée : « {rel} » est un fichier de données généré par les robots "
                "(GitHub Actions). Le modifier à la main serait écrasé au prochain passage, ou mélangerait "
                "des données fausses avec les vraies.\n"
                "À faire : corriger le script qui le produit (veille.py, histoires.py, mode/*.py, podcast/*.py). "
                "Si les données existantes doivent être réparées, c'est le code qui doit le faire au prochain passage.")
    sys.exit(0)


if __name__ == "__main__":
    main()
