"""Contrôles automatiques avant de committer et pousser dans veille-ias. Lecture seule : ne committe ni ne pousse rien.

Usage (depuis la racine du dépôt) :
  python -X utf8 .claude/skills/publier-proprement/scripts/verifier.py
Affiche OK / ATTENTION / BLOQUANT pour chaque point, et sort avec le code 1 s'il y a un point bloquant.
"""
import py_compile
import re
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(RACINE / ".claude" / "hooks"))
import commun  # noqa: E402  (liste des fichiers générés, partagée avec les hooks)
import garde_secrets  # noqa: E402  (mêmes motifs de secrets que le hook de commit)

bloquant = 0


def git(*args):
    return subprocess.run(["git", *args], cwd=RACINE, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def dire(niveau, texte):
    global bloquant
    bloquant += niveau == "BLOQUANT"
    print(f"[{niveau}] {texte}")


def main():
    lignes = [l for l in git("status", "--porcelain", "-uall").splitlines() if l.strip()]
    fichiers = [l[3:].split(" -> ")[-1].strip('"') for l in lignes]
    if not fichiers:
        print("Rien à publier : aucun fichier modifié.")
    print(f"{len(fichiers)} fichier(s) modifié(s) : {', '.join(fichiers[:12])}{' …' if len(fichiers) > 12 else ''}")

    # 1. Données générées : réécrites par un lancement local, à ne pas committer
    generes = [f for f in fichiers if commun.est_donnee_generee(f)]
    if generes:
        dire("BLOQUANT", "données générées modifiées (lancement local ?) : " + ", ".join(generes)
             + "\n           -> vérifier, puis git restore -- <fichiers> (jamais à la main, jamais committées)")
    else:
        dire("OK", "aucune donnée générée touchée")

    # 2. Compilation des .py modifiés
    pys = [f for f in fichiers if f.endswith(".py") and (RACINE / f).exists()]
    erreurs = []
    for f in pys:
        try:
            py_compile.compile(str(RACINE / f), doraise=True)
        except py_compile.PyCompileError as e:
            erreurs.append(f"{f} : {str(e).splitlines()[-1][:160]}")
    if erreurs:
        dire("BLOQUANT", "compilation : " + " | ".join(erreurs))
    else:
        dire("OK", f"compilation de {len(pys)} fichier(s) Python")

    # 3. Tests unitaires (toujours, ils sont rapides)
    t = subprocess.run([sys.executable, "-X", "utf8", "-m", "unittest", "discover", "-s", "tests", "-q"],
                       cwd=RACINE, capture_output=True, text=True, encoding="utf-8", errors="replace")
    resume = (t.stderr.strip().splitlines() or ["?"])[-1]
    nb = re.search(r"Ran (\d+) tests?", t.stderr)
    dire("OK" if t.returncode == 0 else "BLOQUANT", f"tests : {nb.group(1) if nb else '?'} lancés, {resume}")

    # 4. Secrets dans les lignes ajoutées (mêmes motifs que le hook garde_secrets)
    trouves = []
    for fichier, ligne in garde_secrets.lignes_ajoutees(True):
        if len(ligne) > 5000 or garde_secrets.IGNORER.search(ligne):
            continue
        for nom, motif in garde_secrets.SECRETS:
            m = re.search(motif, ligne)
            if m:
                trouves.append(f"{fichier} : {nom} ({garde_secrets.masquer(m.group(0))})")
                break
    if trouves:
        dire("BLOQUANT", "secret possible : " + " | ".join(trouves[:5]))
    else:
        dire("OK", "aucun secret dans les lignes ajoutées")

    # 5. Documentation : un nouveau script, workflow ou fichier de config mérite souvent une ligne
    nouveaux = [l[3:] for l in lignes if l.startswith("??")]
    structure = [f for f in nouveaux + fichiers
                 if f.startswith((".github/workflows/", ".claude/agents/", ".claude/skills/", ".claude/hooks/"))
                 or (f.endswith(".py") and f in nouveaux)]
    doc_touchee = any(f == "CLAUDE.md" or f.startswith(".claude/contexte/") for f in fichiers)
    if structure and not doc_touchee:
        dire("ATTENTION", "nouveau script / workflow / agent / skill sans changement de CLAUDE.md ou .claude/contexte/ : "
             + ", ".join(sorted(set(structure))[:6]))
    else:
        dire("OK", "documentation")

    # 6. Position par rapport à origin/main (les robots poussent souvent)
    git("fetch", "-q", "origin", "main")
    derriere, devant = (git("rev-list", "--left-right", "--count", "origin/main...HEAD").split() + ["?", "?"])[:2]
    dire("OK" if derriere == "0" else "ATTENTION",
         f"origin/main : {derriere} commit(s) à récupérer, {devant} à pousser"
         + (" -> git pull --rebase origin main avant le push" if derriere != "0" else ""))

    print("\nRésultat :", "BLOQUÉ, corriger avant de publier" if bloquant else "prêt à committer")
    sys.exit(1 if bloquant else 0)


if __name__ == "__main__":
    main()
