"""
Hook SessionStart : au début de chaque session, donne à Claude un court état du projet.
  - branche, avance / retard sur GitHub (d'après le dernier « git fetch ») ;
  - fichiers modifiés non publiés et commits non poussés ;
  - les 3 derniers échecs des workflows GitHub Actions (avec gh, si disponible).
Le texte affiché sur stdout est ajouté au contexte de Claude. Ce hook ne bloque jamais rien.
"""
import json
import shutil
import subprocess

from commun import RACINE


def lancer(*cmd, delai=20):
    try:
        r = subprocess.run(cmd, cwd=RACINE, capture_output=True, timeout=delai)
        return r.stdout.decode("utf-8", errors="replace").strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def main():
    lignes = ["📋 État du projet veille-ias au démarrage (hook SessionStart) :"]

    entete = lancer("git", "status", "-sb").splitlines()
    if entete:
        lignes.append(f"- Branche : {entete[0].lstrip('# ')}")
        modifs = entete[1:]
        if modifs:
            apercu = ", ".join(m[3:] for m in modifs[:8]) + (" …" if len(modifs) > 8 else "")
            lignes.append(f"- {len(modifs)} fichier(s) modifié(s) non publiés : {apercu}")
        else:
            lignes.append("- Aucun fichier modifié.")
    non_pousses = lancer("git", "log", "--oneline", "@{u}..HEAD").splitlines()
    if non_pousses:
        lignes.append(f"- {len(non_pousses)} commit(s) non poussé(s) : " + " | ".join(non_pousses[:3]))

    if shutil.which("gh"):
        brut = lancer("gh", "run", "list", "--status", "failure", "--limit", "3",
                      "--json", "workflowName,displayTitle,createdAt,url")
        try:
            echecs = json.loads(brut) if brut else []
        except ValueError:
            echecs = []
        if echecs:
            lignes.append("- 3 derniers échecs GitHub Actions :")
            for e in echecs:
                lignes.append(f"  · {e['createdAt'][:16].replace('T', ' ')} — {e['workflowName']} "
                              f"({e['displayTitle'][:60]}) {e['url']}")
        elif brut:
            lignes.append("- Aucun échec récent dans GitHub Actions.")
        else:
            lignes.append("- Échecs GitHub Actions : gh n'a pas répondu (hors ligne ou non connecté).")

    lignes.append("Rappel : les robots poussent sur main en permanence → git pull --rebase avant git push.")
    print("\n".join(lignes))


if __name__ == "__main__":
    main()
