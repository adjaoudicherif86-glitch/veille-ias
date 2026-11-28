"""
Hook PostToolUse (Edit, Write) : juste après la modification d'un fichier Python, on le vérifie.
  1. compilation (erreurs de syntaxe) ;
  2. si ruff est installé : erreurs graves seulement (noms non définis, syntaxe), pas de remarques de style.
En cas d'erreur : code 2, et le détail est renvoyé à Claude pour qu'il corrige tout de suite.
Il note aussi « du code a changé » pour le hook de fin (tests_avant_fin.py).
"""
import py_compile
import shutil
import subprocess
import sys

from commun import RACINE, chemin_relatif, ecrire_etat, lire_entree, lire_etat


def main():
    entree = lire_entree()
    rel = chemin_relatif((entree.get("tool_input") or {}).get("file_path"))
    if not rel.endswith(".py"):
        sys.exit(0)

    # Mémorise qu'un fichier Python a changé pendant cette session.
    etat = lire_etat(entree.get("session_id"))
    etat["code_modifie"] = True
    ecrire_etat(entree.get("session_id"), etat)

    erreurs = []
    try:
        py_compile.compile(str(RACINE / rel), doraise=True)
    except py_compile.PyCompileError as e:
        erreurs.append(f"Erreur de syntaxe :\n{e.msg}")

    ruff = shutil.which("ruff")
    if ruff and not erreurs:
        # E9 = erreurs de syntaxe/IO, F63/F7 = erreurs de logique, F82 = nom non défini
        r = subprocess.run([ruff, "check", "--quiet", "--no-cache", "--select", "E9,F63,F7,F82", rel],
                           cwd=RACINE, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        if r.returncode != 0 and r.stdout.strip():
            erreurs.append("ruff :\n" + r.stdout.strip()[:3000])

    if erreurs:
        sys.stderr.write(f"❌ Vérification de {rel} : à corriger tout de suite.\n" + "\n".join(erreurs) + "\n")
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
