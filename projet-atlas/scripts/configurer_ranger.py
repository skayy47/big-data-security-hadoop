#!/usr/bin/env python3
"""E04 : comptes, rôles et politiques Ranger du projet. Idempotent.
Usage : configurer_ranger.py appliquer | attribuer | retirer | exporter"""
import base64, json, os, sys
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from atlas_commun import LIVRABLE, RACINE, ROLES

BASE = os.environ.get("RANGER_URL", "http://127.0.0.1:6080")
# mot de passe du compte d'administration du kit de laboratoire : lu dans l'environnement, jamais dans ce dossier
AUTH = base64.b64encode(f"admin:{os.environ['RANGER_PWD']}".encode()).decode()
SERVICE = "tp4_hdfs"
L, E = ["read", "execute"], ["read", "write", "execute"]

# nom, chemin, récursif, [(utilisateurs, rôles, accès)]
POLITIQUES = [
    ("ATLAS_DEPOT", f"{RACINE}/depot", True, [(["prj_sco"], [], E)]),
    ("ATLAS_INTERNE", f"{RACINE}/interne/evaluations_pseudo.csv", False, [([], ["Enseignant", "Analyste"], ["read"])]),
    ("ATLAS_CONFIDENTIEL", f"{RACINE}/confidentiel", True, [(["prj_sco"], [], L)]),
    ("ATLAS_DIFFUSION", f"{RACINE}/diffusion", True, [(list(ROLES), [], L)]),
    ("ATLAS_REJETS", f"{RACINE}/rejets/rapport_rejets.csv", False, [(["prj_sco"], [], ["read"])]),
    ("ATLAS_AUDIT", f"{RACINE}/audit/extrait_incident.csv", False, [(["prj_aud"], [], ["read"])]),
]


def appel(chemin, methode="GET", corps=None, absent_ok=False):
    req = Request(BASE + chemin, data=json.dumps(corps).encode() if corps is not None else None, method=methode,
                  headers={"Authorization": "Basic " + AUTH, "Accept": "application/json", "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=20) as r:
            d = r.read()
            return json.loads(d) if d else None
    except HTTPError as e:
        if absent_ok and e.code in (400, 404):
            return None
        raise RuntimeError(f"{methode} {chemin} : HTTP {e.code} {e.read()[:300]!r}")


def comptes():
    for nom in ROLES:
        if not any(u.get("name") == nom for u in appel("/service/xusers/users?name=" + quote(nom))["vXUsers"]):
            appel("/service/xusers/users/external", "POST", {"name": nom})


def role(nom, membres):
    existant = appel(f"/service/public/v2/api/roles/name/{nom}", absent_ok=True)
    corps = {"name": nom, "description": "Projet Atlas skia01",
             "users": [{"name": m, "isAdmin": False} for m in membres], "groups": [], "roles": []}
    if existant:
        existant.update(corps)
        return appel(f"/service/public/v2/api/roles/{existant['id']}", "PUT", existant)
    return appel("/service/public/v2/api/roles", "POST", corps)


def politique(nom, chemin, recursif, regles):
    corps = {"service": SERVICE, "name": nom, "policyType": 0, "isEnabled": True, "isAuditEnabled": True,
             "resources": {"path": {"values": [chemin], "isExcludes": False, "isRecursive": recursif}},
             "policyItems": [{"users": u, "roles": r, "accesses": [{"type": a, "isAllowed": True} for a in acc], "delegateAdmin": False}
                             for u, r, acc in regles]}
    existant = appel(f"/service/public/v2/api/service/{SERVICE}/policy/{nom}", absent_ok=True)
    if existant:
        existant.update(corps)
        return appel(f"/service/public/v2/api/policy/{existant['id']}", "PUT", existant)
    return appel("/service/public/v2/api/policy", "POST", corps)


def main(action):
    if action == "appliquer":
        comptes()
        role("Enseignant", ["prj_ens"])
        role("Analyste", [])                      # vide : la lecture de l'analyste est temporaire
        for p in POLITIQUES:
            r = politique(*p)
            print(f"{r['name']:<20} ID {r['id']:<4} {p[1]}")
    elif action == "attribuer":
        role("Analyste", ["prj_ana"]); print("Rôle Analyste attribué à prj_ana")
    elif action == "retirer":
        role("Analyste", []); print("Rôle Analyste retiré à prj_ana")
    elif action == "exporter":
        exp = {"service": SERVICE,
               "roles": [{"name": n, "users": [u["name"] for u in appel(f"/service/public/v2/api/roles/name/{n}").get("users", [])]} for n in ("Enseignant", "Analyste")],
               "politiques": []}
        for nom, *_ in POLITIQUES:
            p = appel(f"/service/public/v2/api/service/{SERVICE}/policy/{nom}")
            exp["politiques"].append({k: p[k] for k in ("id", "name", "version", "isEnabled", "isAuditEnabled", "resources", "policyItems")})
        (LIVRABLE / "config" / "ranger_politiques_roles.json").write_text(json.dumps(exp, ensure_ascii=False, indent=2), encoding="utf-8")
        print("exporté vers config/ranger_politiques_roles.json")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1])
