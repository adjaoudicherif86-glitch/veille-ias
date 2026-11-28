"""
Outils partagés par les hooks du projet veille-ias.

Un hook reçoit un JSON sur son entrée standard (stdin) et répond par :
  - code de sortie 0 : tout va bien (rien n'est bloqué) ;
  - code de sortie 2 : on BLOQUE l'action, et le texte écrit sur stderr est renvoyé à Claude ;
  - un JSON sur stdout pour les réponses plus fines (ex. empêcher Claude de s'arrêter).
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

# Piège Windows : sans ça, Python écrit en cp1252 et plante sur les accents ou les emojis.
for _flux in (sys.stdout, sys.stderr):
    try:
        _flux.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

# Racine du dépôt : Claude Code fournit CLAUDE_PROJECT_DIR, sinon on remonte depuis ce fichier.
RACINE = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])

# Fichiers écrits par les robots (GitHub Actions) : jamais modifiés à la main (voir CLAUDE.md).
DONNEES_GENEREES = [
    "docs/data/items.json",
    "docs/data/meta.json",
    "docs/data/histoires.json",
    "docs/mode/data.json",
    "docs/mode/relais.json",
    "docs/mode/camino.json",
    "docs/mode/fiabilite.json",
    "docs/podcast/episodes.json",
    "docs/podcast/essais/",   # extraits d'essai produits par podcast/essais.py
    "etat/",                  # mémoire des robots (empreintes, arbitrages, prix suivis…)
]
# Fichiers de configuration qu'on modifie vraiment à la main : toujours autorisés.
EDITABLES_A_LA_MAIN = [
    "docs/mode/blackfriday.json",
    "mode/avis.json",
    "mode/boutiques.json",
    "sources.json",
    "docs/data/societes.json",
    "docs/data/annuaire.json",
    "docs/data/controle.json",
]


def lire_entree():
    """Lit le JSON envoyé par Claude Code (dictionnaire vide si absent ou illisible)."""
    try:
        return json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return {}


def chemin_relatif(chemin):
    """Chemin du fichier relatif au dépôt, avec des « / » (Windows envoie des « \\ »)."""
    if not chemin:
        return ""
    p = Path(chemin)
    if not p.is_absolute():
        p = RACINE / p
    try:
        rel = p.resolve().relative_to(RACINE.resolve())
    except ValueError:
        return ""  # fichier hors du dépôt : pas concerné
    return rel.as_posix()


def est_donnee_generee(rel):
    """Vrai si ce chemin (relatif, en « / ») est un fichier généré par les robots."""
    if not rel or rel in EDITABLES_A_LA_MAIN:
        return False
    return any(rel == g or (g.endswith("/") and rel.startswith(g)) for g in DONNEES_GENEREES)


def bloquer(message):
    """Bloque l'action : code 2, et le message part vers Claude (stderr)."""
    sys.stderr.write(message.rstrip() + "\n")
    sys.exit(2)


# Petit fichier d'état propre à chaque session (hors du dépôt, dans le dossier temporaire).
def _fichier_etat(session_id):
    nom = re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "sans-session")
    return Path(tempfile.gettempdir()) / "veille-ias-hooks" / f"{nom}.json"


def lire_etat(session_id):
    try:
        return json.loads(_fichier_etat(session_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ecrire_etat(session_id, etat):
    f = _fichier_etat(session_id)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(etat, ensure_ascii=False), encoding="utf-8")
