"""
Hook Stop : avant que Claude termine, si du code Python a changé pendant la session, on lance les tests
(python -m unittest discover -s tests). S'ils échouent, Claude ne peut pas s'arrêter : il reçoit l'erreur.

Garde-fou anti-boucle : au plus 2 refus d'affilée pour le même échec. Au 3e essai, on laisse Claude
s'arrêter et on prévient l'utilisateur (Claude Code a aussi sa propre limite de relances).
"""
import json
import subprocess
import sys

from commun import RACINE, ecrire_etat, lire_entree, lire_etat

REFUS_MAX = 2


def main():
    entree = lire_entree()
    session = entree.get("session_id")
    etat = lire_etat(session)
    if not etat.get("code_modifie") or not (RACINE / "tests").is_dir():
        sys.exit(0)  # rien à tester

    try:
        r = subprocess.run([sys.executable, "-X", "utf8", "-m", "unittest", "discover", "-s", "tests"],
                           cwd=RACINE, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=240)
        ok, sortie = r.returncode == 0, (r.stdout + r.stderr)
    except subprocess.TimeoutExpired:
        ok, sortie = False, "Les tests ont dépassé 4 minutes."

    if ok:
        etat.update(code_modifie=False, refus=0)  # tout est vert : plus rien à vérifier
        ecrire_etat(session, etat)
        sys.exit(0)

    refus = etat.get("refus", 0) + 1
    etat["refus"] = refus
    ecrire_etat(session, etat)
    if refus > REFUS_MAX:
        etat.update(refus=0, code_modifie=False)
        ecrire_etat(session, etat)
        print(json.dumps({"systemMessage": f"⚠️ Les tests échouent encore après {REFUS_MAX} tentatives de "
                                           "correction : Claude s'arrête quand même, à vérifier à la main."},
                         ensure_ascii=False))
        sys.exit(0)

    fin = sortie.strip()[-2500:]  # la fin de la sortie contient le résumé et les échecs
    print(json.dumps({"decision": "block",
                      "reason": f"❌ Les tests échouent (tentative {refus}/{REFUS_MAX}). Corrige avant de terminer, "
                                f"ou explique pourquoi l'échec est attendu.\n\n{fin}"}, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
