"""Diagnostic rapide des workflows GitHub Actions en échec de veille-ias. Lecture seule (gh run list / view).

Usage (depuis la racine du dépôt) :
  python -X utf8 .claude/skills/reparer-workflow/scripts/diagnostic.py            # derniers échecs (7 jours)
  python -X utf8 .claude/skills/reparer-workflow/scripts/diagnostic.py veille.yml # un workflow, 20 derniers passages
  python -X utf8 .claude/skills/reparer-workflow/scripts/diagnostic.py --run 123456789
Pour chaque échec : les lignes juste avant « ##[error] » et la cause probable, d'après les pannes déjà vues dans le dépôt.
"""
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

# (motif dans le journal, cause, piste de correction) : du plus spécifique au plus général
CAUSES = [
    (r"il manque le secret|secret \w+ (manquant|absent)",
     "secret absent ou vide", "gh secret list (noms seulement) ; l'utilisateur ajoute le secret dans Settings > Secrets"),
    (r"Aucun modèle n'a pu|RESOURCE_EXHAUSTED|\b429\b|quota",
     "quota Gemini épuisé (tous les modèles de repli refusés)",
     "attendre le passage suivant ou relancer plus tard ; vérifier la liste de repli, pas de modèle en dur"),
    (r"\b503\b|UNAVAILABLE|overloaded",
     "Gemini surchargé (503)", "relancer ; vérifier que le 503 passe bien au modèle suivant"),
    (r"\b404\b.*models/|model .* not found|is not found for API version",
     "nom de modèle Gemini disparu", "préférer les alias -latest ou la détection /models"),
    (r"Updates were rejected|failed to push some refs|non-fast-forward|fetch first",
     "conflit de push entre robots", "boucle « pull --rebase puis push » (3 essais) dans le YAML, comme mode.yml"),
    (r"pathspec .* did not match",
     "git add d'un fichier absent", "n'ajouter le fichier que s'il existe : [ -f \"$f\" ] && git add \"$f\""),
    (r"exceeded the maximum execution time|has exceeded|timed out after|The operation was canceled",
     "délai dépassé (timeout-minutes)", "traiter par lots avec chronomètre interne ; ne pas retirer timeout-minutes"),
    (r"\b(403|401)\b|Forbidden|Cloudflare|Access Denied|captcha|too many requests",
     "site source qui bloque les robots",
     "une source en panne doit rester isolée (sources_ko) : vérifier que l'erreur ne fait pas tomber le script"),
    (r"ModuleNotFoundError|ImportError|No module named",
     "dépendance manquante", "requirements.txt ou étape pip install du workflow"),
    (r"SyntaxError|IndentationError|NameError|TypeError|KeyError|AttributeError|Traceback",
     "bug Python", "reproduire en local (python -X utf8 <script>) puis corriger avec un test"),
]


def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(f"gh {' '.join(args)} : {r.stderr.strip()[:300]}")
    return r.stdout


def extrait(run_id):
    """Les lignes qui précèdent chaque « ##[error] » (le reste du journal est surtout du nettoyage)."""
    journal = gh("run", "view", str(run_id), "--log-failed")
    lignes = [re.sub(r"^[^\t]*\t[^\t]*\t\S+ ", "", l)[:240] for l in journal.splitlines()]
    blocs = []
    for i, l in enumerate(lignes):
        if "##[error]" in l:
            blocs.append([x for x in lignes[max(0, i - 8):i + 1] if x.strip() and not x.startswith("##[endgroup")])
    return blocs or [lignes[-12:]]


def cause(texte):
    for motif, nom, piste in CAUSES:
        if re.search(motif, texte, re.I | re.M):
            return nom, piste
    return "inconnue", "lire le journal complet : gh run view <id> --log-failed"


def main():
    args = sys.argv[1:]
    champs = "databaseId,workflowName,createdAt,conclusion,event,displayTitle"
    if args[:1] == ["--run"]:
        runs = [json.loads(gh("run", "view", args[1], "--json", champs))]
    elif args:
        tous = json.loads(gh("run", "list", "--workflow", args[0], "--limit", "20", "--json", champs))
        ok = sum(r["conclusion"] == "success" for r in tous)
        print(f"{args[0]} : {ok}/{len(tous)} réussis sur les 20 derniers passages")
        for r in tous[:10]:
            print(f"  {r['createdAt'][:16]}  {r['event']:17} {r['conclusion'] or 'en cours'}")
        runs = [r for r in tous if r["conclusion"] == "failure"][:3]
    else:
        depuis = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
        runs = json.loads(gh("run", "list", "--status", "failure", "--created", f">={depuis}",
                             "--limit", "10", "--json", champs))
        if not runs:
            print("Aucun échec ces 7 derniers jours (sans argument, seuls les 7 derniers jours sont lus).")
    vus = set()
    for r in runs:
        if r["workflowName"] in vus and not args:
            continue  # un seul échec (le plus récent) par workflow
        vus.add(r["workflowName"])
        blocs = extrait(r["databaseId"])
        nom, piste = cause("\n".join(sum(blocs, [])))
        print(f"\n■ {r['workflowName']} - {r['createdAt'][:16]} ({r['event']}) - run {r['databaseId']}")
        print(f"  Cause probable : {nom}\n  Piste : {piste}")
        for l in blocs[-1][-7:]:
            print(f"    | {l}")


if __name__ == "__main__":
    main()
