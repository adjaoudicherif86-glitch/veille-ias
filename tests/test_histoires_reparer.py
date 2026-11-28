"""Tests de histoires.reparer sur des données fabriquées en mémoire (aucune écriture, aucun appel IA)."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import histoires as H  # noqa: E402


def ep(i, titre, fil="même annonce précise", jour=1):
    return {"id": f"e{i}", "date": f"2026-11-{jour:02d}T10:00:00+00:00", "titre": titre, "fil": fil, "neuf": "x", "source": "s", "lien": "l"}


def monde(titre_fil, episodes):
    hist = {"h1": {"id": "h1", "titre": titre_fil, "resume": "", "maj": "2026-11-22T00:00:00+00:00", "statut": "active", "episodes": episodes}}
    items = [{"id": e["id"], "titre": e["titre"], "date": e["date"], "histoire": "h1"} for e in episodes]
    return hist, items


class Reparer(unittest.TestCase):
    def test_veto_modele_et_fil_vague(self):
        hist, items = monde("Lancement de Claude Fable 5.5", [
            ep(1, "Claude Fable 5.5 disponible"), ep(2, "Claude Haiku 5.5 arrive"),
            ep(3, "Anthropic précise ses prix", fil="même gamme de modèles Claude"), ep(4, "Fable 5.5 : premiers tests")])
        H.reparer(hist, {}, items, {}, None)
        self.assertEqual([e["id"] for e in hist["h1"]["episodes"]], ["e1", "e4"])
        self.assertTrue(items[1]["histoire_vu"] is False and "histoire" not in items[1])   # renvoyés à l'IA
        self.assertTrue(items[2]["histoire_vu"] is False)

    def test_fantome_absorbe(self):
        hist, items = monde("Affaire X", [ep(1, "Titre A"), ep(2, "Titre B")])
        items = [items[0], {"id": "chef", "titre": "Titre B", "date": "2026-11-01T10:00:00+00:00", "anciens_ids": ["e2"]}]
        H.reparer(hist, {}, items, {}, None)
        ids = [e["id"] for e in hist["h1"]["episodes"]]
        self.assertEqual(ids, ["e1", "chef"])

    def test_fantome_deja_present(self):
        hist, items = monde("Affaire X", [ep(1, "Titre A"), ep(2, "Titre B")])
        items = [items[0], {"id": "e1b", "titre": "x", "date": "2026-11-01T10:00:00+00:00", "anciens_ids": ["e1", "e2"]}]
        H.reparer(hist, {}, items, {}, None)
        self.assertLessEqual(len(hist["h1"]["episodes"]), 2)
        self.assertEqual(len({e["id"] for e in hist["h1"]["episodes"]}), len(hist["h1"]["episodes"]))

    def test_idempotent(self):
        hist, items = monde("Lancement de Claude Fable 5.5", [ep(1, "Claude Fable 5.5"), ep(2, "Claude Haiku 5.5")])
        H.reparer(hist, {}, items, {}, None)
        avant = [e["id"] for e in hist["h1"]["episodes"]]
        H.reparer(hist, {}, items, {}, None)
        self.assertEqual(avant, [e["id"] for e in hist["h1"]["episodes"]])


class Audit(unittest.TestCase):
    def grand(self, n=123):
        return monde("Enquête sur un sujet", [ep(i, f"Épisode {i}", jour=1 + i // 5) for i in range(n)])

    def numeros(self, message):
        return [int(m.group(1)) for m in re.finditer(r"^(\d+) \| ", message, re.M)]

    def test_audit_marque_et_plafonne(self):
        hist, items = self.grand(123)
        appels = []

        def d(consigne, message):
            appels.append(1)
            return {"hors_sujet": [self.numeros(message)[1]], "redites": [self.numeros(message)[3]]}
        H.reparer(hist, {}, items, {}, d)
        self.assertLessEqual(len(appels), H.AUDITS_MAX)
        self.assertEqual(hist["h1"]["audit"]["n"], len(hist["h1"]["episodes"]))
        self.assertEqual(len(hist["h1"]["episodes"]), 123 - 2 * len(appels))
        self.assertNotIn("audit_en_cours", hist["h1"])

    def test_hors_sujet_retire_avec_refus(self):
        hist, items = self.grand(123)
        H.reparer(hist, {}, items, {}, lambda c, m: {"hors_sujet": [self.numeros(m)[1]], "redites": []})
        refuses = [it for it in items if "h1" in it.get("histoire_refus", [])]
        self.assertEqual(len(refuses), 2)
        for it in refuses:
            self.assertNotIn("histoire", it)
            self.assertIs(it["histoire_vu"], False)

    def test_pas_de_reaudit_immediat(self):
        hist, items = self.grand(123)
        n = []
        d = lambda c, m: (n.append(1), {"hors_sujet": [], "redites": []})[1]
        H.reparer(hist, {}, items, {}, d)
        premier = len(n)
        H.reparer(hist, {}, items, {}, d)
        self.assertEqual(len(n), premier)

    def test_reponse_illisible_marque_echec(self):
        for rep in ("texte illisible", [1, 2], {"hors_sujet": ["x"], "redites": 3}):
            hist, items = self.grand(123)
            appels = []
            d = lambda c, m, r=rep: (appels.append(1), r)[1]
            H.reparer(hist, {}, items, {}, d)
            self.assertEqual(len(hist["h1"]["episodes"]), 123, repr(rep))
            self.assertTrue(hist["h1"]["audit"].get("echec"), repr(rep))
            n = len(appels)
            H.reparer(hist, {}, items, {}, d)
            self.assertEqual(len(appels), n, f"réaudit en boucle : {rep!r}")

    def test_api_indisponible_rien_ecrit(self):
        hist, items = self.grand(123)
        H.reparer(hist, {}, items, {}, lambda c, m: None)
        self.assertEqual(len(hist["h1"]["episodes"]), 123)
        self.assertNotIn("audit", hist["h1"])

    def test_tout_hors_sujet_echec_sans_retrait(self):
        hist, items = self.grand(123)
        appels = []
        d = lambda c, m: (appels.append(1), {"hors_sujet": self.numeros(m), "redites": []})[1]
        H.reparer(hist, {}, items, {}, d)
        self.assertEqual(len(hist["h1"]["episodes"]), 123)
        self.assertTrue(hist["h1"]["audit"].get("echec"))
        self.assertFalse(any("histoire_refus" in it for it in items))
        n = len(appels)
        H.reparer(hist, {}, items, {}, d)
        self.assertEqual(len(appels), n)

    def test_gros_fil_multi_passes(self):
        hist, items = self.grand(303)      # 300 épisodes à contrôler = 5 blocs de 60 > 4 requêtes
        appels = []
        d = lambda c, m: (appels.append(1), {"hors_sujet": [], "redites": []})[1]
        passes = 0
        while "audit" not in hist["h1"] and passes < 6:
            avant = len(appels)
            H.reparer(hist, {}, items, {}, d)
            passes += 1
            self.assertLessEqual(len(appels) - avant, H.AUDITS_MAX)
        self.assertEqual((passes, len(appels)), (2, 5))
        self.assertNotIn("audit_en_cours", hist["h1"])

    def test_blocs_dernier_court(self):
        for n in (60, 63, 66, 67, 70, 100, 127, 200, 224):
            blocs = H._blocs(list(range(n)))
            self.assertEqual(sorted(x for b in blocs for x in b), list(range(n)), n)

    def test_demander_vide_puis_none_deux_fois(self):
        hist, items = self.grand(123)
        H.reparer(hist, {}, items, {}, lambda c, m: {})            # JSON illisible : {}
        self.assertEqual(len(hist["h1"]["episodes"]), 123)
        self.assertTrue(hist["h1"]["audit"].get("echec"))
        hist, items = self.grand(123)
        appels = []
        d = lambda c, m: (appels.append(1), None)[1]                # réseau / quota
        H.reparer(hist, {}, items, {}, d)
        self.assertNotIn("echec", hist["h1"].get("audit", {}))
        H.reparer(hist, {}, items, {}, d)
        self.assertTrue(hist["h1"].get("audit", {}).get("echec"), "2 None de suite : echec attendu")
        self.assertEqual(len(hist["h1"]["episodes"]), 123)


class Refus(unittest.TestCase):
    def test_histoire_refus_respecte(self):
        hist, items = monde("Affaire X", [ep(1, "Titre A"), ep(2, "Titre B")])
        nouveau = {"id": "n1", "titre": "Titre C", "date": "2026-11-05T10:00:00+00:00", "source": "s", "lien": "l", "histoire_refus": ["h1"]}
        rep = {"affectations": [{"actu": "n1", "histoire": "h1", "fil": "même affaire précise X", "neuf": "x"}]}
        H._appliquer(rep, [nouveau], hist, {}, {}, {"n1": nouveau}, {"h1"})
        self.assertEqual(len(hist["h1"]["episodes"]), 2)
        nouveau["histoire_refus"] = []
        H._appliquer(rep, [nouveau], hist, {}, {}, {"n1": nouveau}, {"h1"})
        self.assertEqual(len(hist["h1"]["episodes"]), 3)


if __name__ == "__main__":
    unittest.main()
