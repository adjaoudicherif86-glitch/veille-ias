"""
Noms de modèles et de versions cités dans un titre (« Gemini 4 Argon », « Claude Haiku 5.5 », « Claude Code v2.1.328 »).
Sert de veto : deux titres qui citent des modèles ou versions différents ne parlent pas du même objet.
Module à part pour éviter l'import circulaire entre veille.py et histoires.py.
"""
import re

VARIANTES = {"haiku", "sonnet", "opus", "fable", "mythos", "argon", "carbon", "hydrogen", "neon", "astra", "cyber", "sol",
             "flash", "pro", "mini", "max", "nano", "lite", "coder", "omni", "ultra", "turbo"}
# mots qui, devant un nombre, ne désignent pas un modèle (articles, mois, quantités…)
PAS_NOM = set("""the a an and or of to in on for with by from at is are its new how what why this that top cuts than over under
about only page step part phase level since until le la les un une des de du et ou en au aux pour par sur avec dans est son
ses ce cette qui que ai ia jan feb mar apr may jun jul aug sep sept oct nov dec janvier fevrier mars avril mai juin juillet
aout septembre octobre novembre decembre january february march april june july august september october november december
q top best over more less nearly about around jour jours day days version versions release build update has hits says over million billion""".split())

_JETON = re.compile(r"v?\d+(?:\.\d+)*|[A-Za-zÀ-ÿ]+")


def _jetons(titre):
    """Liste de (texte, début, fin) : nombres/versions et mots."""
    return [(m.group(), m.start(), m.end()) for m in _JETON.finditer(titre)]


def _est_version(texte, fin, titre):
    if not re.fullmatch(r"v?\d+(?:\.\d+)*", texte):
        return False
    if re.fullmatch(r"(19|20)\d\d", texte):          # une année
        return False
    suite = titre[fin:fin + 1]
    return suite not in ("%", "x") and not (suite == "," and titre[fin + 1:fin + 2].isdigit())


def modeles(titre):
    """Ensemble de (nom, version, variante) cités dans le titre. Nom ou variante peuvent être vides."""
    jetons = _jetons(titre)
    trouves = set()
    for i, (texte, debut, fin) in enumerate(jetons):
        if not _est_version(texte, fin, titre):
            continue
        version = texte.lstrip("vV")
        nom, variante = "", ""
        precedent = jetons[i - 1] if i else None
        if precedent and precedent[0][0].isalpha() and (precedent[2] == debut or titre[precedent[2]:debut].strip() in ("", "-")):
            p = precedent[0].lower()
            if p in VARIANTES:                             # « Claude Haiku 5.5 » : variante avant le numéro
                variante = p
                avant = jetons[i - 2] if i >= 2 else None
                if avant and avant[0][0].isalpha() and avant[0][0].isupper() and avant[0].lower() not in PAS_NOM and avant[0].lower() not in VARIANTES \
                        and titre[avant[2]:precedent[1]].strip() in ("", "-"):
                    nom = avant[0].lower()
            elif p not in PAS_NOM and (precedent[0][0].isupper() or titre[precedent[1] - 1:precedent[1]] == "-" or texte[0] == "v"):
                nom = p
        suivant = jetons[i + 1] if i + 1 < len(jetons) else None
        if suivant and suivant[0].lower() in VARIANTES and not variante and titre[fin:suivant[1]].strip() in ("", "-"):
            variante = suivant[0].lower()                   # « Gemini 4 Argon » : variante après le numéro
        if nom or variante:
            trouves.add((nom, version, variante))
        elif texte[0] in "vV" or version.count(".") >= 2:     # « Mise à jour v2.1.314 de… » : version précise sans nom
            trouves.add(("", version, ""))
    return trouves


def _present(modele, titre):
    """Le modèle (nom ET version isolée ET variante, quand ils existent) figure-t-il dans le titre ?"""
    nom, version, variante = modele
    t = titre.lower()
    if not re.search(r"(?<![\d.])v?" + re.escape(version) + r"(?!\d|\.\d)", t):
        return False
    for mot in ((variante,) if variante else (nom,)):   # avec variante : version + variante suffisent (« Anthropic Releases Opus 5.5 »)
        if mot and not re.search(r"(?<![a-zà-ÿ])" + re.escape(mot) + r"(?![a-zà-ÿ])", t):
            return False
    return True


def modeles_differents(ta, tb):
    """Veto : les deux titres citent un modèle, aucun modèle de l'un n'est présent dans l'autre, ET ils ont un NOM ou une
    VARIANTE en commun (Claude Haiku/Fable 5.5, Gemini 4 Argon/Carbon, Claude Code v2.1.328/329, GPT-6/GPT-5).
    Sans élément commun, ou dans le doute (un titre sans modèle) : pas de veto."""
    ma, mb = modeles(ta), modeles(tb)
    if not ma or not mb:
        return False
    if any(_present(m, tb) for m in ma) or any(_present(m, ta) for m in mb):
        return False
    def mot(m, t):
        return bool(m) and re.search(r"(?<![a-zà-ÿ])" + re.escape(m) + r"(?![a-zà-ÿ])", t.lower()) is not None
    return any((x[0] and x[0] == y[0]) or (x[2] and x[2] == y[2]) or mot(x[0], tb) or mot(y[0], ta) for x in ma for y in mb)


def cite_modele(titre_fil, titre):
    """Le titre cite-t-il le modèle du fil (nom, version isolée et variante) ? Protège un épisode d'un rejet « fil vague »."""
    return any(_present(m, titre) for m in modeles(titre_fil))
