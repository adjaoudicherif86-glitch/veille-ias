"""
Hook PreToolUse (Bash et PowerShell) : avant un « git commit », cherche des secrets dans ce qui va être
committé, et refuse le commit s'il en trouve.

Ce qui est examiné :
  - les changements déjà indexés (git diff --cached) ;
  - si la commande indexe elle-même (git add … && git commit, ou git commit -a) : aussi les changements
    non indexés et les nouveaux fichiers non ignorés, car le hook passe AVANT le « git add ».
Seules les lignes ajoutées comptent. Les secrets sont masqués dans le message (jamais réaffichés en clair).
"""
import re
import subprocess
import sys

from commun import RACINE, bloquer, lire_entree

GIT_COMMIT = re.compile(r"\bgit\b(\s+-[cC]\s+\S+)*\s+commit\b")
INDEXE_AUSSI = re.compile(r"\bgit\b[^|;&]*\badd\b|\bgit\b[^|;&]*\bcommit\b[^|;&]*\s-[a-zA-Z]*a")

SECRETS = [
    ("clé API Google / Gemini", r"AIza[0-9A-Za-z_-]{35}"),
    ("jeton de bot Telegram", r"\b\d{8,10}:AA[0-9A-Za-z_-]{33}\b"),
    ("jeton GitHub", r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})\b"),
    ("clé Anthropic", r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    ("clé OpenAI / compatible", r"\bsk-(proj-)?[A-Za-z0-9_-]{32,}"),
    ("clé AWS", r"\bAKIA[0-9A-Z]{16}\b"),
    ("clé Slack", r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    ("clé privée", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("jeton X / Bearer", r"\bAAAAAAAAAAAAAAAAAAAAA[A-Za-z0-9%]{30,}"),
    # « cle = "…long…" » : tout ce qui ressemble à une clé affectée en dur
    ("valeur qui ressemble à une clé",
     # le nom peut être composé : CLE_GEMINI, api_key, GITHUB_TOKEN, telegramToken…
     r"(?i)\b\w*(api[_-]?key|secret|token|jeton|password|passwd|mot_de_passe|bearer|cle|key)\w*[\"']?\s*[:=]\s*[\"'][A-Za-z0-9_\-+/=.]{20,}[\"']"),
]
# Faux positifs connus : références à un secret, pas sa valeur.
IGNORER = re.compile(r"\$\{\{\s*secrets\.|os\.(getenv|environ)|<[A-Z_-]+>|x{8,}|\*{6,}", re.I)


def git(*args):
    r = subprocess.run(["git", *args], cwd=RACINE, capture_output=True, timeout=60)
    return r.stdout.decode("utf-8", errors="replace")


def lignes_ajoutees(indexe_aussi):
    """(fichier, ligne) pour chaque ligne ajoutée qui sera committée."""
    diff = git("diff", "--cached", "-U0", "--no-color")
    if indexe_aussi:
        diff += git("diff", "-U0", "--no-color")
    fichier = "?"
    for ligne in diff.splitlines():
        if ligne.startswith("+++ "):
            fichier = ligne[6:] if ligne.startswith("+++ b/") else ligne[4:]
        elif ligne.startswith("+") and not ligne.startswith("+++"):
            yield fichier, ligne[1:]
    if indexe_aussi:  # nouveaux fichiers pas encore suivis (ils seront ajoutés par « git add »)
        for nom in git("ls-files", "--others", "--exclude-standard").splitlines():
            try:
                texte = (RACINE / nom).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for l in texte.splitlines():
                yield nom, l


def masquer(valeur):
    return valeur[:4] + "…" + f"({len(valeur)} caractères)"


def main():
    commande = ((lire_entree().get("tool_input") or {}).get("command") or "")
    if not GIT_COMMIT.search(commande):
        sys.exit(0)

    trouves = []
    for fichier, ligne in lignes_ajoutees(bool(INDEXE_AUSSI.search(commande))):
        if len(ligne) > 5000 or IGNORER.search(ligne):  # lignes de données JSON géantes, ou références
            continue
        for nom, motif in SECRETS:
            m = re.search(motif, ligne)
            if m:
                trouves.append(f"  - {fichier} : {nom} ({masquer(m.group(0))})")
                break
        if len(trouves) >= 10:
            break

    if trouves:
        bloquer("⛔ Commit refusé : des secrets semblent être dans les changements.\n" + "\n".join(trouves) +
                "\nRetire-les du code (les clés vont dans les secrets GitHub ou une variable d'environnement, "
                "lues avec os.getenv), désindexe le fichier (git restore --staged <fichier>), puis recommence.")
    sys.exit(0)


if __name__ == "__main__":
    main()
