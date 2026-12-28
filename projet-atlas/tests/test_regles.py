"""Tests hors ligne : règles de traitement et de détection, sans cluster ni Docker."""
import json, sys
from pathlib import Path

import pytest

PROJET = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJET / "scripts"))
import surveiller, traitement  # noqa: E402

ETUDIANTS = {"E0001": {"filiere": "DATA"}}
MODULES = {"M01": {"filiere": "DATA"}, "M02": {"filiere": "CYBER"}}
VALIDE = {"id_evaluation": "EV1", "matricule": "E0001", "code_module": "M01", "controle": "CC",
          "date_evaluation": "2026-10-01", "note_sur_20": "12", "presence_pct": "90"}


@pytest.mark.parametrize("champs, attendu", [
    ({}, None),
    ({"note_sur_20": "0"}, None),
    ({"note_sur_20": "20", "presence_pct": "100"}, None),
    ({"note_sur_20": "21"}, "note hors de l'intervalle [0, 20]"),
    ({"note_sur_20": "-1"}, "note hors de l'intervalle [0, 20]"),
    ({"note_sur_20": "12.5"}, "note non entière"),
    ({"presence_pct": "101"}, "présence hors de l'intervalle [0, 100]"),
    ({"matricule": "E9999"}, "matricule inconnu"),
    ({"code_module": "M99"}, "module inconnu"),
    ({"code_module": "M02"}, "filière incohérente"),
    ({"date_evaluation": "01/10/2026"}, "date non ISO"),
])
def test_motif_de_rejet(champs, attendu):
    assert traitement.motif({**VALIDE, **champs}, {}, ETUDIANTS, MODULES) == attendu


def test_rejeu_n_ajoute_rien():
    acceptees, vus = [], {}
    assert traitement.traiter("L01", [VALIDE], acceptees, vus, ETUDIANTS, MODULES) == []
    rejets = traitement.traiter("L01-rejeu", [VALIDE], acceptees, vus, ETUDIANTS, MODULES)
    assert len(acceptees) == 1 and rejets[0]["motif"] == "doublon : déjà accepté dans L01"


@pytest.mark.parametrize("etudiants, groupes", [(9, 0), (10, 1)])
def test_seuil_de_diffusion(etudiants, groupes):
    lignes = [{"code_module": "M01", "matricule": f"X{i}", "note_sur_20": "10"} for i in range(etudiants)]
    assert len(traitement.indicateurs(lignes)) == groupes


def test_seuil_compte_les_etudiants_pas_les_lignes():
    lignes = [{"code_module": "M01", "matricule": "X1", "note_sur_20": "10"}] * 50
    assert traitement.indicateurs(lignes) == []


def test_pseudonyme_stable_et_dependant_de_la_cle():
    a = traitement.pseudonyme("E0001", b"cle-a")
    assert a == traitement.pseudonyme("E0001", b"cle-a") != traitement.pseudonyme("E0001", b"cle-b")
    assert "E0001" not in a and len(a) == 18


def test_masquage():
    assert traitement.masquer("e0001@campus.invalid") == "e***@campus.invalid"


def refus(i, minute, seconde=0, **extra):
    return {"id": str(i), "evtTime": f"2026-12-22T20:{minute:02d}:{seconde:02d}Z", "reqUser": "prj_ana",
            "resource": "/f", "access": "open", "result": 0, **extra}


@pytest.mark.parametrize("evenements, alertes", [
    ([refus(1, 0), refus(2, 1)], 0),                                      # sous le seuil
    ([refus(1, 0), refus(2, 1), refus(3, 5)], 1),                         # borne des 5 minutes incluse
    ([refus(1, 0), refus(2, 1), refus(3, 5, 1)], 0),                      # une seconde de trop
    ([refus(1, 0), refus(1, 0), refus(1, 0)], 0),                         # même événement reçu trois fois
    ([refus(3, 2), refus(1, 0), refus(2, 1)], 1),                         # ordre d'arrivée mélangé
    ([refus(1, 0), refus(2, 1), refus(3, 2, result=1)], 0),               # une lecture autorisée ne compte pas
    ([refus(1, 0), refus(2, 1), refus(3, 2), refus(4, 3)], 1),            # une seule alerte par rafale
])
def test_detection_des_refus(evenements, alertes):
    assert len(surveiller.detecter(evenements)) == alertes


def test_detection_sur_le_vrai_audit_ranger():
    """L'export Ranger de l'essai T08 redonne l'alerte consignée dans les preuves."""
    audit = json.loads((PROJET / "preuves" / "T08_audit_ranger.json").read_text(encoding="utf-8"))
    consignees = json.loads((PROJET / "preuves" / "T08_alertes.json").read_text(encoding="utf-8"))
    obtenues = surveiller.detecter(audit)
    assert len(obtenues) == 1 and obtenues[0]["identite"] == "prj_ana"
    assert obtenues[0] in consignees
