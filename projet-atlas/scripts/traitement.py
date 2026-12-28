#!/usr/bin/env python3
"""E02 + E05 : validation des lots, pseudonymisation, indicateurs, rejets, rejeu.
Usage : traitement.py <dossier_entree> <dossier_sortie>
<dossier_entree> contient L01, L02, manifest_lots.json, catalogue_modules.csv et identites.csv."""
import csv, hashlib, hmac, json, sys
from datetime import date
from pathlib import Path
from atlas_commun import secret

SEUIL = 10   # étudiants distincts minimum pour diffuser un groupe
COLS = ["id_evaluation", "matricule", "code_module", "controle", "date_evaluation", "note_sur_20", "presence_pct"]
COLS_PSEUDO = ["id_evaluation", "id_pseudo", "code_module", "controle", "date_evaluation", "note_sur_20", "presence_pct"]


def lire(f):
    with open(f, encoding="utf-8", newline="") as s:
        return list(csv.DictReader(s, strict=True))


def ecrire(f, colonnes, lignes):
    with open(f, "w", encoding="utf-8", newline="") as s:
        w = csv.DictWriter(s, colonnes, lineterminator="\n")
        w.writeheader(); w.writerows(lignes)


def pseudonyme(matricule, cle):
    return "E-" + hmac.new(cle, matricule.encode(), hashlib.sha256).hexdigest()[:16]


def motif(l, deja_vus, etudiants, modules):
    """Premier motif de rejet, ou None si la ligne est valide."""
    if l["id_evaluation"] in deja_vus:
        return "doublon : " + deja_vus[l["id_evaluation"]]
    if l["matricule"] not in etudiants:
        return "matricule inconnu"
    if l["code_module"] not in modules:
        return "module inconnu"
    if etudiants[l["matricule"]]["filiere"] != modules[l["code_module"]]["filiere"]:
        return "filière incohérente"
    try:
        date.fromisoformat(l["date_evaluation"])
    except ValueError:
        return "date non ISO"
    for champ, maxi, nom in (("note_sur_20", 20, "note"), ("presence_pct", 100, "présence")):
        try:
            v = int(l[champ])
        except ValueError:
            return f"{nom} non entière"
        if not 0 <= v <= maxi:
            return f"{nom} hors de l'intervalle [0, {maxi}]"
    return None


def traiter(lot, lignes, acceptees, deja_vus, etudiants, modules):
    """Ajoute les lignes valides à `acceptees` et renvoie la liste des rejets (l'en-tête est la ligne 1)."""
    rejets = []
    for numero, l in enumerate(lignes, start=2):
        m = motif(l, deja_vus, etudiants, modules)
        if m:
            rejets.append({"lot": lot, "ligne": numero, "id_evaluation": l["id_evaluation"], "motif": m})
        else:
            deja_vus[l["id_evaluation"]] = f"déjà accepté dans {lot}"
            acceptees.append(l)
    return rejets


def indicateurs(evaluations, seuil=SEUIL):
    groupes = {}
    for e in evaluations:
        groupes.setdefault(e["code_module"], []).append(e)
    sortie = []
    for code in sorted(groupes):
        g = groupes[code]
        if len({e.get("matricule") or e.get("id_pseudo") for e in g}) < seuil:
            continue
        sortie.append({"code_module": code, "nb_evaluations": len(g),
                       "moyenne_note_sur_20": f"{sum(int(e['note_sur_20']) for e in g) / len(g):.2f}"})
    return sortie


def masquer(courriel):
    local, _, domaine = courriel.partition("@")
    return local[:1] + "***@" + domaine


def main(entree, sortie):
    entree, sortie = Path(entree), Path(sortie)
    sortie.mkdir(mode=0o700, parents=True, exist_ok=True)
    manifeste = json.loads((entree / "manifest_lots.json").read_text(encoding="utf-8"))
    etudiants = {e["matricule"]: e for e in lire(entree / "identites.csv")}
    modules = {m["code_module"]: m for m in lire(entree / "catalogue_modules.csv")}
    acceptees, deja_vus, rejets, bilan = [], {}, [], []
    for lot in manifeste["lots"]:
        lignes = lire(entree / lot["fichier"])
        assert list(lignes[0]) == COLS, "en-tête inattendu"
        assert len(lignes) == lot["lignes_declarees"], f"{lot['id_lot']} : volume différent du manifeste"
        avant = len(acceptees)
        r = traiter(lot["id_lot"], lignes, acceptees, deja_vus, etudiants, modules)
        rejets += r
        bilan.append({"lot": lot["id_lot"], "lues": len(lignes), "acceptees": len(acceptees) - avant, "rejetees": len(r)})

    # rejeu de L02 sur l'état obtenu : rien ne doit être ajouté ; les rejets du rejeu sont comptés à part
    avant = len(acceptees)
    rejeu = traiter("L02-rejeu", lire(entree / manifeste["lots"][1]["fichier"]), acceptees, deja_vus, etudiants, modules)
    bilan_rejeu = {"avant": avant, "apres": len(acceptees), "ajoutees": len(acceptees) - avant, "rejetees_au_rejeu": len(rejeu)}

    cle = secret("hmac.key").read_bytes()
    table = {m: pseudonyme(m, cle) for m in etudiants}
    assert len(set(table.values())) == len(table) == 2400, "collision de pseudonymes"
    ecrire(sortie / "evaluations_pseudo.csv", COLS_PSEUDO,
           [{**{k: e[k] for k in COLS_PSEUDO if k != "id_pseudo"}, "id_pseudo": table[e["matricule"]]} for e in acceptees])
    ecrire(sortie / "correspondance.csv", ["matricule", "id_pseudo"], [{"matricule": m, "id_pseudo": p} for m, p in table.items()])
    ecrire(sortie / "indicateurs_modules.csv", ["code_module", "nb_evaluations", "moyenne_note_sur_20"], indicateurs(acceptees))
    ecrire(sortie / "rapport_rejets.csv", ["lot", "ligne", "id_evaluation", "motif"], rejets)
    (sortie / "codes_modules.txt").write_text("".join(e["code_module"] + "\n" for e in acceptees), encoding="ascii")
    ecrire(sortie / "apercu_masque.csv", ["id_pseudo", "courriel_masque"],
           [{"id_pseudo": table[m], "courriel_masque": masquer(etudiants[m]["courriel_fictif"])} for m in list(etudiants)[:5]])

    # contrôle du seuil : mini-échantillon de neuf étudiants distincts (et de dix, pour le témoin)
    mini = lambda n: [{"code_module": "ZZ9", "matricule": f"X{i}", "note_sur_20": "10"} for i in range(n)]
    resume = {"lots": bilan, "rejeu_L02": bilan_rejeu, "total_unique": len(deja_vus), "pseudonymes_distincts": len(set(table.values())),
              "seuil": {"etudiants_9_diffuses": len(indicateurs(mini(9))), "etudiants_10_diffuses": len(indicateurs(mini(10)))}}
    (sortie / "bilan.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(resume, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:3])
