"""
Hook PreToolUse (Bash et PowerShell) : bloque les commandes dangereuses AVANT qu'elles s'exécutent.

Bloqué :
  - suppressions en masse : rm -r / -rf, Remove-Item -Recurse, rd /s, del /s, find -delete ;
  - réécriture ou perte d'historique : git push --force (et -f, --force-with-lease, +branche),
    git reset --hard, git clean -f, git rebase (sauf --continue/--abort/--skip), git commit --amend,
    git filter-branch / filter-repo, git checkout -- . / git restore . (jette tout le travail en cours),
    suppression de la branche main ;
  - écriture directe dans un fichier de données généré (>, >>, tee, sed -i, Set-Content, Out-File…).

Autorisé : git pull --rebase (c'est la règle du projet avant chaque push).
"""
import re
import sys

from commun import DONNEES_GENEREES, EDITABLES_A_LA_MAIN, bloquer, lire_entree

# (motif, raison expliquée à Claude)
DANGERS = [
    (r"\brm\s+(-[a-zA-Z]*[rR][a-zA-Z]*|--recursive)\b",
     "suppression récursive (rm -r / rm -rf)"),
    (r"\bRemove-Item\b[^|;&]*-Recurse", "suppression récursive (Remove-Item -Recurse)"),
    (r"\b(rd|rmdir)\s+/s\b", "suppression récursive (rd /s)"),
    (r"\bdel\s+(/[a-z]\s+)*/s\b", "suppression en masse (del /s)"),
    (r"\bfind\b[^|;&]*\s-delete\b", "suppression en masse (find -delete)"),
    (r"\bgit\b[^|;&]*\bpush\b[^|;&]*(\s--force(-with-lease)?\b|\s-[a-zA-Z]*f\b|\s\+\S)",
     "git push forcé : il écrase l'historique distant (les robots poussent sur main en permanence)"),
    (r"\bgit\b[^|;&]*\breset\b[^|;&]*--hard\b", "git reset --hard : il jette le travail non committé"),
    (r"\bgit\b[^|;&]*\bclean\b[^|;&]*\s-[a-zA-Z]*f", "git clean -f : il supprime les fichiers non suivis"),
    (r"\bgit\b[^|;&]*\brebase\b(?![^|;&]*--(continue|abort|skip|quit)\b)",
     "git rebase : réécriture d'historique (seul « git pull --rebase » est prévu par le projet)"),
    (r"\bgit\b[^|;&]*\bcommit\b[^|;&]*--amend\b", "git commit --amend : réécriture d'historique"),
    (r"\bgit\b[^|;&]*\b(filter-branch|filter-repo)\b", "réécriture complète de l'historique"),
    (r"\bgit\b[^|;&]*\b(checkout|restore)\b[^|;&]*\s(--\s+)?\.(\s|$)",
     "git checkout/restore sur tout le dépôt : il jette tout le travail en cours"),
    (r"\bgit\b[^|;&]*\bbranch\b[^|;&]*\s-D\s+main\b", "suppression de la branche main"),
    (r"\bgit\b[^|;&]*\bpush\b[^|;&]*(--delete|\s:)\s*main\b", "suppression de main sur GitHub"),
]

# « git pull --rebase » contient le mot rebase mais est la commande recommandée : on l'efface avant l'analyse.
AUTORISE = re.compile(r"\bgit\b(\s+-[cC]\s+\S+)*\s+pull\b[^|;&]*--rebase\b[^|;&]*")


def ecriture_donnees(commande):
    """Renvoie le fichier de données généré visé par une écriture shell, ou None."""
    for fichier in DONNEES_GENEREES:
        motif_fichier = re.escape(fichier) + (r"[^\s'\"]*" if fichier.endswith("/") else r"\b")
        ecritures = [
            r">>?\s*['\"]?\.?/?" + motif_fichier,                      # > fichier, >> fichier
            r"\btee\b[^|;&]*\s['\"]?\.?/?" + motif_fichier,             # tee fichier
            r"\bsed\b[^|;&]*\s-i[^|;&]*" + motif_fichier,               # sed -i … fichier
            r"\b(Set-Content|Add-Content|Out-File)\b[^|;&]*" + motif_fichier,
            r"\b(cp|mv|Copy-Item|Move-Item)\b[^|;&]*\s['\"]?\.?/?" + motif_fichier + r"['\"]?\s*($|[|;&])",
        ]
        for e in ecritures:
            m = re.search(e, commande, re.I)
            if m and not any(ok in m.group(0) for ok in EDITABLES_A_LA_MAIN):
                return fichier
    return None


def main():
    entree = lire_entree()
    commande = (entree.get("tool_input") or {}).get("command") or ""
    if not commande:
        sys.exit(0)
    analysee = AUTORISE.sub(" ", commande)

    for motif, raison in DANGERS:
        if re.search(motif, analysee, re.I):
            bloquer(f"⛔ Commande bloquée par le hook du projet : {raison}.\n"
                    f"Commande : {commande[:200]}\n"
                    "Si c'est vraiment nécessaire, explique pourquoi à l'utilisateur et laisse-le la lancer lui-même.")

    fichier = ecriture_donnees(commande)
    if fichier:
        bloquer(f"⛔ Écriture bloquée : « {fichier} » est un fichier de données généré par les robots "
                "(voir CLAUDE.md, section Données). Il ne se modifie pas à la main : corrige le code "
                "qui le produit, il sera régénéré au prochain passage.")
    sys.exit(0)


if __name__ == "__main__":
    main()
