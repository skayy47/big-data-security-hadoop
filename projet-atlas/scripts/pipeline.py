#!/usr/bin/env python3
"""Chaîne complète : zones HDFS, dépôt des lots (prj_sco), traitement protégé, chiffrement, chargement.
Usage : pipeline.py"""
import hashlib, shutil, subprocess, sys
from atlas_commun import (COMPOSE, DONNEES, LIVRABLE, RACINE, SECRETS, TRAVAIL, admin, client, secret, tickets)

PUT = "hdfs dfs -D fs.permissions.umask-mode=077 -put -f"
ZONES = {"depot": "700", "interne": "711", "confidentiel": "711", "diffusion": "711", "rejets": "711",
         "audit": "711", "atelier_acl": "711", "restauration": "711"}
LOTS = ["manifest_lots.json", "evaluations_initiales.csv", "evaluations_lot_02.csv"]


def copier_conteneur(source, destination):
    subprocess.run(COMPOSE + ["cp", str(source), "hdfs:" + destination], check=True, capture_output=True)


def zones():
    cmd = [f"hdfs dfs -mkdir -p {RACINE}", f"hdfs dfs -chmod 711 /formation/tp4/projet {RACINE}"]
    for z, m in ZONES.items():
        cmd += [f"hdfs dfs -mkdir -p {RACINE}/{z}", f"hdfs dfs -chmod {m} {RACINE}/{z}"]
    admin("; ".join(cmd))


def deposer():
    """La scolarité dépose les lots dans depot/ avec son propre ticket."""
    admin("install -d -m 0700 -o tp4client -g tp4clients /tmp/projet-entree")
    for n in LOTS:
        copier_conteneur(DONNEES / n, "/tmp/projet-entree/" + n)
    subprocess.run(COMPOSE + ["exec", "-T", "hdfs", "bash", "-c", "chown -R tp4client:tp4clients /tmp/projet-entree"], check=True)
    for n in LOTS:
        code, out = client("prj_sco", f"{PUT} /tmp/projet-entree/{n} {RACINE}/depot/{n}")
        if code:
            raise RuntimeError(out)
    admin("rm -rf /tmp/projet-entree")


def recuperer(dossier):
    """Lecture de depot/ par prj_sco vers l'espace local protégé ; les référentiels viennent des ressources."""
    dossier.mkdir(mode=0o700, parents=True, exist_ok=True)
    for n in LOTS:
        code, out = client("prj_sco", f"hdfs dfs -cat {RACINE}/depot/{n} 2>/dev/null")
        if code:
            raise RuntimeError(out)
        (dossier / n).write_bytes(out.encode("utf-8"))
        assert hashlib.sha256((dossier / n).read_bytes()).digest() == hashlib.sha256((DONNEES / n).read_bytes()).digest(), n
    for n in ("catalogue_modules.csv", "identites.csv"):
        shutil.copy(DONNEES / n, dossier / n)


def chiffrer(source, cible):
    subprocess.run(["gpg", "--batch", "--yes", "--pinentry-mode", "loopback", "--no-symkey-cache", "--symmetric",
                    "--cipher-algo", "AES256", "--passphrase-file", str(secret("gpg.pass")), "-o", str(cible), str(source)], check=True)


def charger(sortie, identites):
    for src in ("identites.csv", "correspondance.csv"):
        chiffrer(identites if src == "identites.csv" else sortie / src, sortie / (src + ".gpg"))
    plan = {"evaluations_pseudo.csv": "interne", "identites.csv.gpg": "confidentiel", "correspondance.csv.gpg": "confidentiel",
            "indicateurs_modules.csv": "diffusion", "rapport_rejets.csv": "rejets"}
    admin("install -d -m 0700 /tmp/projet-sortie")
    for n, z in plan.items():
        copier_conteneur(sortie / n, f"/tmp/projet-sortie/{n}")
    copier_conteneur(DONNEES / "catalogue_modules.csv", "/tmp/projet-sortie/catalogue_modules.csv")
    plan["catalogue_modules.csv"] = "diffusion"
    admin("; ".join(f"{PUT} /tmp/projet-sortie/{n} {RACINE}/{z}/{n}; hdfs dfs -chmod 600 {RACINE}/{z}/{n}" for n, z in plan.items())
          + "; rm -rf /tmp/projet-sortie")


def main():
    entree, sortie = TRAVAIL / "entree", TRAVAIL / "sortie"
    zones(); tickets(); deposer(); recuperer(entree)
    subprocess.run([sys.executable, str(LIVRABLE / "scripts" / "traitement.py"), str(entree), str(sortie)], check=True)
    charger(sortie, entree / "identites.csv")
    for n in ("indicateurs_modules.csv", "rapport_rejets.csv", "apercu_masque.csv", "bilan.json"):
        shutil.copy(sortie / n, LIVRABLE / "resultats" / n)
    shutil.rmtree(entree)                        # pas de copie claire des identités après chargement
    (sortie / "correspondance.csv").unlink()
    print(admin(f"hdfs dfs -ls -R {RACINE}").decode())


if __name__ == "__main__":
    main()
