"""
Fils d'histoire : relier les actus en histoires suivies dans le temps.

À chaque passage, les actus importantes pas encore traitées sont envoyées à l'IA par lots,
dans l'ordre chronologique, avec les histoires existantes les plus proches (par le sens).
L'IA décide pour chacune : épisode d'une histoire existante, début d'une nouvelle histoire,
ou actu isolée. Elle écrit ce que l'épisode change, et met à jour le résumé « où en est-on ».

Publié : docs/data/histoires.json (lu par l'appli)
Mémoire : etat/histoires_vec.json (empreinte moyenne de chaque histoire)
"""
import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from modeles import cite_modele, modeles, modeles_differents

RACINE = Path(__file__).parent
FICHIER = RACINE / "docs" / "data" / "histoires.json"
FICHIER_VEC = RACINE / "etat" / "histoires_vec.json"
MAINTENANT = datetime.now(timezone.utc)

TAILLE_LOT = int(os.getenv("HISTOIRES_LOT", "25"))        # actus par requête
LOTS_MAX = int(os.getenv("HISTOIRES_LOTS_MAX", "6"))      # requêtes par passage (rattrapage progressif)
FLAIR_MIN = int(os.getenv("HISTOIRES_FLAIR_MIN", "3"))    # en dessous, l'actu n'est pas suivie
JOURS_ACTIVE = 10                                         # sans nouvel épisode depuis : « en sommeil »
JOURS_OUBLI = 75                                          # sans nouvel épisode depuis : oubliée
SEUIL_CANDIDAT = float(os.getenv("HISTOIRES_SEUIL_CANDIDAT", "0.75"))  # présélection des fils proposés à l'IA
AUDITS_MAX = int(os.getenv("HISTOIRES_AUDITS_MAX", "4"))  # requêtes d'audit par passage
BLOC_AUDIT = 60                                           # épisodes par requête d'audit
BLOC_MIN = 20                                             # un dernier bloc plus court est rattaché au précédent
AUDIT_REFUS = 0.9                                         # audit refusé s'il signale plus de 90 % des épisodes contrôlés
REGLES = 2                                                # version des règles de tri, écrite dans histoires.json
# un « fil » qui n'est qu'une gamme, une famille ou une entreprise n'est pas un fil
RE_FIL_VAGUE = re.compile(r"\b(gamme|famille|écosystème|ecosysteme|même (outil|entreprise|société|secteur)|nouveaux modèles|même génération)\b", re.I)

CONSIGNE = """Tu es le rédacteur en chef d'une veille IA. Tu suis des HISTOIRES : une affaire PRÉCISE qui connaît plusieurs
épisodes, où chaque épisode est la SUITE DIRECTE du précédent (le même produit précis, le même conflit, le même texte de loi,
la même opération financière, le même procès).

BONNES histoires : « Anthropic contre le Pentagone », « Le projet de loi d'Anthropic sur la sécurité de l'IA »,
« Gemini 4 Argon : de l'annonce à la disponibilité », « La Chine prépare des contrôles à l'export de l'IA »,
« L'introduction en Bourse d'Anthropic », « MiniMax M3.1 : annonce puis publication des poids ».
MAUVAISES histoires (INTERDIT) : une entreprise ou sa gamme (« NVIDIA et son écosystème », « Les activités d'Anthropic »),
un thème (« les agents IA », « la concurrence chinoise »), une catégorie (« partenariats cloud »).
Deux actus sur la même entreprise ne sont PAS la même histoire si elles portent sur des sujets différents
(un nouveau modèle, une levée de fonds et une expérience scientifique d'Anthropic = trois sujets différents).

On te donne des histoires existantes et de nouvelles actus, dans l'ordre chronologique. Pour CHAQUE actu, décide :
- "h_..." : nouvel épisode d'une histoire existante, UNIQUEMENT si c'est la suite directe du même objet précis ;
- "N1", "N2"... : début d'une nouvelle histoire, si l'affaire aura probablement des suites (plusieurs actus de la liste peuvent
  partager la même clé si elles portent sur le même objet précis) ;
- "aucune" : dans le doute, et pour toute actu isolée. C'est le choix par défaut.
L'objet de l'histoire doit être le SUJET PRINCIPAL de l'actu ; une simple mention (« avant son introduction en Bourse »,
« après le départ de X ») ne suffit pas.
Deux modèles ou deux versions (Haiku 5.5, Fable 5.5, Fable 5.2 ; v2.1.328, v2.1.329) = histoires différentes ;
« même gamme / famille / écosystème / outil » n'est jamais un fil.
Si l'actu répète un fait déjà raconté par le dernier épisode sans rien de neuf, réponds {"actu": "id", "histoire": "h_...", "redite": true}
(pas de "fil" ni de "neuf" : elle sera comptée comme une source de plus).
Pour chaque rattachement, "fil" = le lien concret avec l'histoire (« même projet de loi », « même modèle Gemini 4 Argon »…).
Si tu ne peux pas écrire un fil précis, choisis "aucune".
"neuf" = UNE phrase : ce que cet épisode change par rapport à l'épisode précédent.
Pour chaque histoire touchée, un résumé « où en est-on » de 2-3 phrases, à jour, qui ne parle QUE de l'objet de l'histoire.
Réponds UNIQUEMENT en JSON :
{"affectations": [{"actu": "id", "histoire": "h_... | N1 | aucune", "fil": "...", "neuf": "..."}],
 "nouvelles": [{"cle": "N1", "titre": "l'objet précis de l'histoire, 8 mots max"}],
 "resumes": [{"histoire": "h_... ou N1", "resume": "..."}]}
N'invente aucun fait : appuie-toi seulement sur ce qui est fourni."""


def _charger(chemin, defaut):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return defaut


def _norm(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / n, 5) for x in v]


def _cos(a, b):
    return sum(x * y for x, y in zip(a, b))


def _titre(it):
    return (it.get("analyse") or {}).get("titre_fr") or it["titre"]


def _resume(it):
    a = it.get("analyse") or {}
    return (a.get("a_retenir") or a.get("resume") or it.get("extrait") or "")[:260]


def _eligible(it):
    return it.get("rubrique") in ("veille", "controle") and (it.get("flair", 0) >= FLAIR_MIN or it.get("echos"))


def suivre(items, vecteurs, demander):
    """demander(consigne, message) -> dict JSON ou None. Met à jour items[*]['histoire'] et histoires.json."""
    donnees = _charger(FICHIER, {"histoires": []})
    hist = {h["id"]: h for h in donnees["histoires"]}
    hvec = _charger(FICHIER_VEC, {})
    par_id = {it["id"]: it for it in items}

    # les sujets fusionnés gardent l'histoire de l'article qu'ils ont absorbé
    rattache = {ep["id"]: h["id"] for h in hist.values() for ep in h["episodes"]}
    for it in items:
        if not it.get("histoire"):
            for ancien in it.get("anciens_ids", []):
                if ancien in rattache:
                    it["histoire"], it["histoire_vu"] = rattache[ancien], True
                    break

    reparer(hist, hvec, items, vecteurs, demander)

    # sans empreinte (quota) une actu attend le prochain passage : le garde-fou de sens ne peut pas la juger
    en_attente = [it for it in items if not it.get("histoire_vu") and _eligible(it)]
    if vecteurs and demander:
        sans = sum(1 for it in en_attente if it["id"] not in vecteurs)
        if sans:
            print(f"🧵 {sans} actu(s) en attente d'empreinte (rattachées au prochain passage)")
    # les plus récentes d'abord : les actus fraîches ne sont pas retardées par le rattrapage
    a_traiter = sorted([it for it in en_attente if not vecteurs or it["id"] in vecteurs], key=lambda i: i["date"], reverse=True)
    traites = 0
    if demander and a_traiter:
        print(f"🧵 Fils d'histoire : {len(a_traiter)} actu(s) à rattacher, {len(hist)} histoire(s) suivie(s)")
    for n_lot in range(LOTS_MAX):
        lot = sorted(a_traiter[n_lot * TAILLE_LOT:(n_lot + 1) * TAILLE_LOT], key=lambda i: i["date"])
        if not lot or not demander:
            break
        candidates = _histoires_candidates(lot, hist, hvec, vecteurs)
        message = "HISTOIRES EXISTANTES :\n" + ("\n".join(
            f"- {h['id']} | {h['titre']} | dernier épisode {h['maj'][:10]} : {h['episodes'][-1]['titre']} | où en est-on : {h['resume']}"
            for h in candidates) or "(aucune pour l'instant)")
        message += "\n\nNOUVELLES ACTUS (ordre chronologique) :\n" + "\n".join(
            f"- {it['id']} | {it['date'][:10]} | {it['source']} | {_titre(it)} | {_resume(it)}" for it in lot)
        rep = demander(CONSIGNE, message)
        if rep is None:      # quota ou réseau : on s'arrête
            break
        if not rep:          # réponse illisible : ce lot est retenté plus tard, on passe au suivant
            continue
        try:
            _appliquer(rep, lot, hist, hvec, vecteurs, par_id, {h["id"] for h in candidates})
        except (AttributeError, TypeError, KeyError) as e:  # réponse mal formée : lot retenté plus tard
            print(f"  (fils d'histoire : réponse mal formée, {e})", file=sys.stderr)
            continue
        for it in lot:
            it["histoire_vu"] = True
        traites += len(lot)

    # statut, oubli, liens items -> histoires
    limite_oubli = (MAINTENANT - timedelta(days=JOURS_OUBLI)).isoformat()
    for hid in [k for k, h in hist.items() if h["maj"] < limite_oubli]:
        hist.pop(hid); hvec.pop(hid, None)
    for h in hist.values():
        h["statut"] = "active" if h["maj"] >= (MAINTENANT - timedelta(days=JOURS_ACTIVE)).isoformat() else "en sommeil"
        h["episodes"].sort(key=lambda e: e["date"])
        for ep in h["episodes"]:
            if ep["id"] in par_id:
                par_id[ep["id"]]["histoire"] = h["id"]
    # intégrité : un article ne pointe que vers un fil qui le contient (sinon le site afficherait « Épisode 0 »)
    contenu = {h["id"]: {ep["id"] for ep in h["episodes"]} for h in hist.values()}
    for it in items:
        if it.get("histoire") and it["id"] not in contenu.get(it["histoire"], ()):
            it.pop("histoire")

    liste = sorted(hist.values(), key=lambda h: h["maj"], reverse=True)
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    FICHIER.write_text(json.dumps({"maj": MAINTENANT.isoformat(), "regles": REGLES, "histoires": liste}, ensure_ascii=False, indent=1), encoding="utf-8")
    FICHIER_VEC.parent.mkdir(parents=True, exist_ok=True)
    FICHIER_VEC.write_text(json.dumps(hvec, separators=(",", ":")), encoding="utf-8")
    if traites:
        suivies = sum(1 for h in liste if len(h["episodes"]) >= 2)
        print(f"   → {traites} actu(s) traitée(s) ; {suivies} histoire(s) à plusieurs épisodes ; {len(REFUS)} rattachement(s) refusé(s) par le garde-fou")


def _histoires_candidates(lot, hist, hvec, vecteurs, maxi=18):
    """Les histoires les plus proches (par le sens) des actus du lot, plus les plus récentes."""
    scores = {}
    for it in lot:
        v = vecteurs.get(it["id"]) if vecteurs else None
        if not v:
            continue
        for hid, hv in hvec.items():
            if hid in hist and hid not in it.get("histoire_refus", ()):
                c = _cos(v, hv)
                if c >= SEUIL_CANDIDAT:
                    scores[hid] = max(scores.get(hid, 0), c)
    choix = [hist[h] for h, _ in sorted(scores.items(), key=lambda x: -x[1])[:maxi]]
    refuses = {r for it in lot for r in it.get("histoire_refus", ())}
    recentes = sorted((h for h in hist.values() if h not in choix and h["statut"] == "active" and h["id"] not in refuses), key=lambda h: h["maj"], reverse=True)
    return choix + recentes[:max(0, min(8, maxi - len(choix)))]


REFUS = []
SEUIL_PROCHE = float(os.getenv("HISTOIRES_SEUIL", "0.72"))
SEUIL_ANCRE = float(os.getenv("HISTOIRES_SEUIL_ANCRE", "0.75"))  # proximité au centre du fil (contre la dérive)


def _assez_proche(it, h, vecteurs, hvec=None):
    """Garde-fou : l'actu doit ressembler (par le sens) à un épisode récent ET au centre de l'histoire (ancrage :
    sans lui, chaque épisode un peu proche du précédent fait dériver le fil)."""
    if not vecteurs:
        return True
    if it["id"] not in vecteurs:
        return False
    if not h["episodes"]:
        return True
    v = vecteurs[it["id"]]
    centre = (hvec or {}).get(h["id"])
    proches = [_cos(v, vecteurs[e["id"]]) for e in h["episodes"][-4:] if e["id"] in vecteurs]
    if proches and max(proches) < SEUIL_PROCHE:
        return False
    if centre:
        return _cos(v, centre) >= SEUIL_ANCRE
    return True


def _ajouter_vec(hvec, hid, v, n):
    if not v:
        return
    ancien = hvec.get(hid)
    hvec[hid] = _norm([a * n + b for a, b in zip(ancien, v)]) if ancien else _norm(v)


def _appliquer(rep, lot, hist, hvec, vecteurs, par_id, autorisees):
    ids_lot = {it["id"] for it in lot}
    nouvelles = {}
    for n in rep.get("nouvelles", []):
        cle, titre = str(n.get("cle", "")), (n.get("titre") or "").strip()
        if cle and titre:
            hid = "h_" + hashlib.sha1(f"{titre}{MAINTENANT.isoformat()}".encode()).hexdigest()[:10]
            nouvelles[cle] = hid
            hist[hid] = {"id": hid, "titre": titre[:90], "resume": "", "creee": MAINTENANT.isoformat(),
                         "maj": "", "episodes": [], "statut": "active", "societes": []}
    for a in rep.get("affectations", []):
        iid, cible = a.get("actu"), str(a.get("histoire", "aucune"))
        if iid not in ids_lot:
            continue
        hid = nouvelles.get(cible) or (cible if cible in autorisees and cible in hist else None)
        if not hid:
            continue
        it, h = par_id[iid], hist[hid]
        if hid in it.get("histoire_refus", ()):
            continue
        veto = bool(modeles(h["titre"])) and modeles_differents(h["titre"], _titre(it))
        if a.get("redite"):
            # fait déjà raconté, rien de neuf : une source de plus pour le dernier épisode, pas d'épisode
            fil_vague = RE_FIL_VAGUE.search(a.get("fil") or "") and not cite_modele(h["titre"], _titre(it))
            if h["episodes"] and cible in autorisees and not veto and not fil_vague and _assez_proche(it, h, vecteurs, hvec):
                dernier = h["episodes"][-1]
                dernier["nb_sources"] = dernier.get("nb_sources", 1) + 1
            continue
        fil = (a.get("fil") or "").strip()
        if len(fil) < 6:
            continue
        if veto or (RE_FIL_VAGUE.search(fil) and not cite_modele(h["titre"], _titre(it))):
            REFUS.append((it["titre"][:80], h["titre"]))
            continue
        if not _assez_proche(it, h, vecteurs, hvec):
            REFUS.append((it["titre"][:80], h["titre"]))
            continue
        if any(ep["id"] == iid for ep in h["episodes"]):
            continue
        h["episodes"].append({
            "id": iid, "date": it["date"], "titre": _titre(it), "neuf": (a.get("neuf") or "").strip()[:300],
            "fil": (a.get("fil") or "").strip()[:140],
            "source": it["source"], "lien": it["lien"], "nb_sources": 1 + len({e["source"] for e in it.get("echos", [])}),
            "primaire": bool(it.get("primaire")),
        })
        h["maj"] = max(h["maj"] or it["date"], it["date"])
        if it.get("societe") and it["societe"] not in h["societes"]:
            h["societes"].append(it["societe"])
        it["histoire"] = hid
        _ajouter_vec(hvec, hid, vecteurs.get(iid) if vecteurs else None, len(h["episodes"]) - 1)
    for r in rep.get("resumes", []):
        hid = nouvelles.get(str(r.get("histoire"))) or r.get("histoire")
        if hid in hist and r.get("resume"):
            hist[hid]["resume"] = r["resume"].strip()[:600]
    for hid in list(nouvelles.values()):  # histoire annoncée mais sans épisode valide : on l'abandonne
        if not hist[hid]["episodes"]:
            hist.pop(hid)


def _retirer(par_id, ids, revoir=True, refus=None):
    """Détache des articles d'un fil. `revoir` : ils repassent par l'IA ; `refus` : ce fil ne leur sera plus proposé."""
    for iid in ids:
        it = par_id.get(iid)
        if it:
            it.pop("histoire", None)
            if revoir:
                it["histoire_vu"] = False
            if refus:
                it["histoire_refus"] = sorted(set(it.get("histoire_refus", [])) | {refus})


def _recalculer_vec(hvec, hid, h, vecteurs):
    """Empreinte du fil = moyenne des épisodes restants ayant une empreinte (si au moins 2), sinon on garde l'ancienne."""
    vs = [vecteurs[e["id"]] for e in h["episodes"] if vecteurs and e["id"] in vecteurs]
    if len(vs) >= 2:
        hvec[hid] = _norm([sum(c) for c in zip(*vs)])


def _blocs(episodes):
    """Blocs d'audit ; un dernier bloc de moins de BLOC_MIN épisodes est rattaché au précédent."""
    blocs = [episodes[i:i + BLOC_AUDIT] for i in range(0, len(episodes), BLOC_AUDIT)]
    if len(blocs) > 1 and len(blocs[-1]) < BLOC_MIN:
        dernier = blocs.pop()
        blocs[-1] = blocs[-1] + dernier
    return blocs


def _auditer(h, demander, restant, par_id, bilan):
    """Audit IA d'un fil, éventuellement sur plusieurs passages (progression dans h["audit_en_cours"]).
    Renvoie (requêtes restantes, retirés, arrêt) ; arrêt = True si l'IA est indisponible."""
    h["episodes"].sort(key=lambda e: e["date"])
    suivi = h.setdefault("audit_en_cours", {"controles": [], "hors": [], "redites": []})
    depart = h["episodes"][:3]
    a_voir = [e for e in h["episodes"][3:] if e["id"] not in set(suivi["controles"])]
    texte_depart = "\n".join(f"- {e['date'][:10]} | {e['titre']}" for e in depart)
    echec = False
    for bloc in _blocs(a_voir):
        if restant <= 0:
            return restant, [], False                         # on reprendra au prochain passage
        restant -= 1
        bilan["audits"] += 1
        message = (f"FIL : {h['titre']}\n\nPOINT DE DÉPART (les 3 premiers épisodes) :\n{texte_depart}\n\nÉPISODES À CONTRÔLER :\n" +
                   "\n".join(f"{n} | {e['date'][:10]} | {e['titre']} | {e.get('fil', '')}" for n, e in enumerate(bloc, 1)))
        rep = demander(CONSIGNE_AUDIT, message)
        if rep is None:                                       # quota ou API indisponible : rien n'est écrit...
            suivi["essais"] = suivi.get("essais", 0) + 1
            if suivi["essais"] < 2:
                return restant, [], True
            echec = True                                      # ...sauf au 2e échec sur ce fil : on ne boucle pas
            break
        if not isinstance(rep, dict) or not ("hors_sujet" in rep or "redites" in rep):
            echec = True                                      # JSON illisible ou vide
            break
        try:
            hs = {bloc[int(x) - 1]["id"] for x in rep.get("hors_sujet", []) if 1 <= int(x) <= len(bloc)}
            rd = {bloc[int(x) - 1]["id"] for x in rep.get("redites", []) if 1 <= int(x) <= len(bloc)}
        except (AttributeError, TypeError, ValueError):
            echec = True                                      # réponse illisible : on ne retente pas à chaque passage
            break
        suivi["controles"] += [e["id"] for e in bloc]
        suivi["hors"] += sorted(hs)
        suivi["redites"] += sorted(rd - hs)
    controles = len(suivi["controles"])
    hors, redites = set(suivi["hors"]), set(suivi["redites"])
    if not echec and controles and len(hors | redites) > AUDIT_REFUS * controles:
        echec = True                                          # garde-fou : l'audit ne vide pas un fil
    retires = []
    if echec:
        bilan["audits en échec"] += 1
        h["audit"] = {"le": MAINTENANT.date().isoformat(), "n": len(h["episodes"]), "echec": True}
    else:
        garde = []
        for ep in h["episodes"]:
            if ep["id"] in hors:
                retires.append(ep["id"])
            elif ep["id"] in redites:
                if garde:
                    garde[-1]["nb_sources"] = garde[-1].get("nb_sources", 1) + 1
                retires.append(ep["id"])
            else:
                garde.append(ep)
        bilan["hors sujet (audit)"] += len(hors); bilan["redites (audit)"] += len(redites)
        h["episodes"] = garde
        h["audit"] = {"le": MAINTENANT.date().isoformat(), "n": len(garde)}
        _retirer(par_id, [i for i in retires if i in hors], refus=h["id"])
        _retirer(par_id, [i for i in retires if i in redites], revoir=False)
        for i in redites:
            if i in par_id:
                par_id[i]["histoire_vu"] = True
    h.pop("audit_en_cours", None)
    return restant, retires, False


def reparer(hist, hvec, items, vecteurs, demander):
    """Répare les fils existants : fantômes de regroupement, fils vagues, modèles différents (sans requête),
    puis audit IA plafonné des longs fils (repris sur plusieurs passages). Idempotent."""
    par_id = {it["id"]: it for it in items}
    chef_de = {a: it for it in items for a in it.get("anciens_ids", [])}
    fil_de = {ep["id"]: hid for hid, h in hist.items() for ep in h["episodes"]}
    bilan = {"fantômes": 0, "fils vagues": 0, "vetos modèle": 0, "hors sujet (audit)": 0, "redites (audit)": 0,
             "audits": 0, "audits en échec": 0}
    touches = set()
    for hid, h in hist.items():
        garde, retires = [], []
        for ep in h["episodes"]:
            chef = chef_de.get(ep["id"]) if ep["id"] not in par_id else None
            if chef:                                           # fantôme : article absorbé par un chef de groupe
                bilan["fantômes"] += 1
                touches.add(hid)
                existant = next((e for e in garde + h["episodes"] if e["id"] == chef["id"]), None)
                if existant:
                    existant["nb_sources"] = existant.get("nb_sources", 1) + 1
                    continue
                if fil_de.get(chef["id"], hid) != hid:         # le chef est déjà dans un autre fil : un article = un fil
                    continue
                ep.update({"id": chef["id"], "titre": _titre(chef), "lien": chef.get("lien", ep.get("lien")),
                           "source": chef.get("source", ep.get("source")), "date": chef.get("date", ep["date"])})
                fil_de[chef["id"]] = hid
                chef["histoire"] = hid
            if RE_FIL_VAGUE.search(ep.get("fil") or "") and not cite_modele(h["titre"], ep.get("titre", "")):
                bilan["fils vagues"] += 1
                retires.append(ep["id"]); touches.add(hid)
                continue
            if modeles(h["titre"]) and modeles_differents(h["titre"], ep.get("titre", "")):
                bilan["vetos modèle"] += 1
                retires.append(ep["id"]); touches.add(hid)
                continue
            garde.append(ep)
        h["episodes"] = garde
        _retirer(par_id, retires)

    if demander:
        restant = AUDITS_MAX
        # d'abord les audits commencés, puis les plus longs fils
        for hid, h in sorted(hist.items(), key=lambda kv: (not kv[1].get("audit_en_cours"), -len(kv[1]["episodes"]))):
            if restant <= 0:
                break
            n, audit = len(h["episodes"]), h.get("audit") or {}
            if not h.get("audit_en_cours") and (n < 8 or (audit and n - audit.get("n", 0) < 15)):
                continue
            restant, retires, arret = _auditer(h, demander, restant, par_id, bilan)
            if arret:
                break
            if retires:
                touches.add(hid)

    supprimes = 0
    for hid in list(hist):
        h = hist[hid]
        if not h["episodes"]:
            hist.pop(hid); hvec.pop(hid, None); supprimes += 1
        elif hid in touches:
            _recalculer_vec(hvec, hid, h, vecteurs)
            h["maj"] = max(e["date"] for e in h["episodes"])
    if any(bilan.values()) or supprimes:
        print("🧹 Réparation des fils : " + ", ".join(f"{k} {v}" for k, v in bilan.items() if v) + f", fils supprimés {supprimes}")
    return bilan


CONSIGNE_AUDIT = """Tu contrôles un fil d'histoire d'une veille IA : une affaire PRÉCISE dont chaque épisode est la suite directe du précédent.
On te donne le titre du fil, ses 3 premiers épisodes (le point de départ), puis des épisodes numérotés à contrôler.
- "hors_sujet" : épisodes dont le SUJET PRINCIPAL n'est pas l'objet du fil (simple mention, même entreprise ou même gamme
  mais autre sujet, autre modèle ou autre version).
- "redites" : épisodes sur le bon sujet qui répètent un fait déjà raconté plus haut sans rien de neuf.
Dans le doute, ne signale rien. Réponds UNIQUEMENT en JSON : {"hors_sujet": [numéros], "redites": [numéros]}"""
