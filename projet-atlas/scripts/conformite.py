#!/usr/bin/env python3
"""E04 + E08 : repli des permissions natives, version du cache Ranger et vérifications de conformité datées.
Usage : conformite.py"""
import json
from atlas_commun import LIVRABLE, RACINE, admin, client, dans_hdfs, maintenant, tickets

F = f"{RACINE}/interne/evaluations_pseudo.csv"
lignes = []


def note(t):
    print(t); lignes.append(t)


def repli():
    note(f"# {maintenant()}  repli natif : que se passe-t-il si le mode HDFS est trop large ?")
    for mode, attendu in (("600", False), ("644", True), ("600", False)):
        admin(f"hdfs dfs -chmod {mode} {F}")
        code, out = client("prj_aud", f"hdfs dfs -cat {F} 2>&1 >/dev/null")
        note(f"mode {mode} : lecture par prj_aud (aucune politique Ranger pour ce compte) -> {'AUTORISÉE' if code == 0 else 'refusée'}")
        assert (code == 0) == attendu and (code == 0 or "Permission denied" in out), out[-300:]


def cache():
    _, out = dans_hdfs("cat /var/lib/tp4/hdfs/policycache/hdfs_tp4_hdfs.json")
    d = json.loads(out)
    noms = ", ".join(f"{p['name']}#{p['id']}" for p in d["policies"] if p["name"].startswith("ATLAS"))
    note(f"\n# {maintenant()}  cache du plugin : service {d['serviceName']}, version {d['policyVersion']}\n{noms}")


def verifications():
    liste = admin(f"hdfs dfs -ls -R {RACINE}").decode().splitlines()
    fichiers = [l.split() for l in liste if l.startswith("-")]
    clairs = []
    admin("install -d -m 0700 /tmp/atlas-ctl")
    for f in fichiers:
        chemin = f[-1]
        out = admin(f"hdfs dfs -cat {chemin} | grep -a -c '@campus.invalid' || true").decode().strip().splitlines()[-1]
        if out != "0":
            clairs.append(chemin)
    admin("rm -rf /tmp/atlas-ctl")
    larges = [f[-1] for f in fichiers if f[0].rstrip("+") != "-rw-------"]
    analyste = [u for u in json.loads((LIVRABLE / "config" / "ranger_politiques_roles.json").read_text(encoding="utf-8"))["roles"] if u["name"] == "Analyste"][0]["users"]
    code, out = client("prj_ana", f"hdfs dfs -cat {F} 2>&1 >/dev/null")
    note(f"\n# {maintenant()}  vérifications de conformité")
    note(f"C1 aucun courriel d'identité en clair dans les {len(fichiers)} fichiers HDFS : {'CONFORME' if not clairs else 'ÉCART ' + str(clairs)}")
    note(f"C2 tous les fichiers du projet en mode 600 : {'CONFORME' if not larges else 'ÉCART ' + str(larges)}")
    note(f"C3 rôle Analyste vide et lecture interne refusée à prj_ana : {'CONFORME' if not analyste and code and 'Permission denied' in out else 'ÉCART'}")
    depot = [f"{f[5]} {f[-1].rsplit('/', 1)[-1]}" for f in fichiers if "/depot/" in f[-1]]
    note(f"C4 conservation des lots dans depot/ (30 jours proposés) : {depot} -> échéance non atteinte, purge non automatisée (ÉCART)")


tickets(); repli(); cache(); verifications()
(LIVRABLE / "preuves" / "E08_conformite_et_repli.txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")
