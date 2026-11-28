"""Tests de modeles.py (veto « modèles différents »). Lancer : python -m unittest discover -s tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from modeles import modeles, modeles_differents  # noqa: E402


class VetoModeles(unittest.TestCase):
    def veto(self, a, b):
        r1, r2 = modeles_differents(a, b), modeles_differents(b, a)
        self.assertEqual(r1, r2, f"asymétrique : {a!r} / {b!r}")
        return r1

    # cas obligatoires
    def test_meme_modele_avec_complement(self):
        self.assertFalse(self.veto("Fable and Mythos 5.2", "Fable 5.2"))

    def test_variantes_apres_numero(self):
        self.assertTrue(self.veto("Gemini 4 Argon", "Gemini 4 Carbon"))

    def test_variantes_avant_numero(self):
        self.assertTrue(self.veto("Claude Haiku 5.5", "Claude Fable 5.5"))

    def test_versions_logiciel(self):
        self.assertTrue(self.veto("Claude Code v2.1.328", "Claude Code v2.1.329"))

    def test_meme_modele_phrase(self):
        self.assertFalse(self.veto("Gemini 4 Argon", "L'API Gemini 4 Argon doublera ses tarifs"))

    # pièges
    def test_titres_sans_modele(self):
        self.assertFalse(self.veto("L'introduction en Bourse d'Anthropic", "OpenAI lève des fonds"))
        self.assertFalse(self.veto("Gemini 4 Argon", "OpenAI lève des fonds"))

    def test_annees_et_pourcentages(self):
        self.assertEqual(modeles("Les prévisions IA en 2026"), set())
        self.assertEqual(modeles("Les ventes progressent de 40% en 2026"), set())
        self.assertFalse(self.veto("Rapport IA 2026 : Gemini 4 Argon", "Rapport IA 2025 : Gemini 4 Argon"))

    def test_gpt_et_variante(self):
        self.assertFalse(self.veto("GPT-6", "GPT-6 Astra"))  # le modèle de base reste présent : pas de veto
        self.assertTrue(self.veto("GPT-6 Astra", "GPT-6 Sol"))
        self.assertTrue(self.veto("GPT-6", "GPT-5"))
        self.assertFalse(self.veto("GPT-6", "GPT-6 arrive en Europe"))

    def test_qwen(self):
        self.assertTrue(self.veto("Qwen4-Max", "Qwen4-Coder"))
        self.assertFalse(self.veto("Qwen4-Max", "Alibaba dévoile Qwen4-Max"))

    def test_francais(self):
        self.assertTrue(self.veto("Anthropic lance Claude Haiku 5.5", "Anthropic dévoile Claude Fable 5.5"))
        self.assertFalse(self.veto("Anthropic lance Claude Haiku 5.5", "Claude Haiku 5.5 disponible en France"))
        self.assertFalse(self.veto("Les 5 outils IA de la semaine", "Top 10 des IA en 2026"))

    def test_vetos_de_version(self):
        self.assertTrue(self.veto("Mise à jour v2.1.314 de Claude Code", "Claude Code v2.1.316"))
        self.assertTrue(self.veto("Mise à jour v2.11.0 du SDK Anthropic", "SDK Anthropic v2.12.0"))
        self.assertTrue(self.veto("Gemini 4 Argon", "Gemini Robotics 2.5"))
        self.assertFalse(self.veto("Anthropic Releases Opus 5.5", "Claude Opus 5.5 is here"))

    def test_titres_avec_marque_seule(self):
        self.assertFalse(self.veto("Anthropic lance Opus 5.5", "Claude Opus 5.5 est disponible"))
        self.assertFalse(self.veto("OpenAI Says ChatGPT Has 800 Million Weekly Users", "ChatGPT Hits 800 Million Weekly Users"))


if __name__ == "__main__":
    unittest.main()
