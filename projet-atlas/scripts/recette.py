#!/usr/bin/env python3
"""Recette T01 à T13. Chaque essai rejoue réellement ses commandes, compare à l'attendu et écrit preuves/Txx.txt.
Usage : recette.py [T01 ...]   (sans argument : tous, dans l'ordre)"""
import csv, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
from atlas_commun import (CC, DONNEES, LIVRABLE, RACINE, REALM, SECRETS, TRAVAIL, admin, client, dans_hdfs, maintenant, secret, tickets)
import configurer_ranger as ranger
import pipeline, surveiller, traitement

PREUVES, RES = LIVRABLE / "preuves", LIVRABLE / "resultats"
SAUVEGARDE = TRAVAIL.parent / "atlas-sauvegarde"
F_INTERNE = f"{RACINE}/interne/evaluations_pseudo.csv"
F_IDENT = f"{RACINE}/confidentiel/identites.csv.gpg"
F_PUB = f"{RACINE}/diffusion/indicateurs_modules.csv"
F_REJ = f"{RACINE}/rejets/rapport_rejets.csv"
F_EXT = f"{RACINE}/audit/extrait_incident.csv"
TEMOIN = f"{RACINE}/atelier_acl/temoin.txt"
journal = []
DEBUT = maintenant()   # seuls les événements d'audit de ce passage sont analysés


def audit_passage():
    return [e for e in surveiller.audit_ranger() if e["evtTime"] >= DEBUT[:19]]


def note(texte):
    journal.append(texte.rstrip("\n")); print(texte.rstrip("\n"))


def filtrer(sortie):
    """Retire les avertissements sans effet et les piles Java ; le reste est la sortie réelle."""
    return "\n".join(l for l in sortie.splitlines() if l.strip() and not l.startswith(("\tat ", "\t... ")) and "WARN security." not in l
                     and "PartialGroupNameException" not in l)


def cmd(identite, commande, attendu_ok=None):
    code, out = client(identite, commande)
    note(f"$ [{identite or 'sans ticket'}] {commande}\n{filtrer(out)[:900]}\n  -> code retour {code}   ({maintenant()})")
    if attendu_ok is not None and (code == 0) != attendu_ok:
        raise AssertionError(f"{identite} : {commande} -> code {code}, attendu {'succès' if attendu_ok else 'refus'}")
    if attendu_ok is False and identite and "Permission denied" not in out:
        raise AssertionError(f"{identite} : échec qui n'est pas un refus de droits (ticket ou service ?) : {out[-200:]}")
    return code, out


def lire(identite, chemin, ok):
    return cmd(identite, f"hdfs dfs -cat {chemin} > /tmp/atlas_lu_$$ ; r=$?; [ $r = 0 ] && echo \"lu : $(wc -c < /tmp/atlas_lu_$$) octets\"; rm -f /tmp/atlas_lu_$$; exit $r", ok)


def adm(commandes):
    out = admin(commandes).decode("utf-8", "replace")
    note(f"$ [administration hdfs] {commandes}\n{filtrer(out)}")
    return out


def attendre(identite, chemin, ok, maxi=60):
    """Attend la prise en compte d'un changement de rôle par le plugin du NameNode (interrogation toutes les 10 s)."""
    debut = time.time()
    while time.time() - debut < maxi:
        code, _ = client(identite, f"hdfs dfs -cat {chemin} >/dev/null 2>&1")
        if (code == 0) == ok:
            d = round(time.time() - debut, 1)
            note(f"# décision {'autorisée' if ok else 'refusée'} effective après {d} s")
            return d
        time.sleep(3)
    raise AssertionError("changement de rôle non pris en compte")


def octets_hdfs(chemin):
    admin("install -d -m 0700 /tmp/atlas-bin")
    admin(f"hdfs dfs -get -f {chemin} /tmp/atlas-bin/o")
    code, data = dans_hdfs("cat /tmp/atlas-bin/o")
    admin("rm -rf /tmp/atlas-bin")
    assert code == 0
    return data


def attendre_audit(condition, maxi=90):
    debut = time.time()
    while True:
        ev = audit_passage()
        if condition(ev) or time.time() - debut > maxi:
            return ev
        time.sleep(5)


def T01():
    r = subprocess.run([sys.executable, str(LIVRABLE.parent / "travail" / "res" / "outils" / "atlas.py"), "verifier-entrees", "--donnees", str(DONNEES)],
                       capture_output=True, text=True) if (LIVRABLE.parent / "travail").exists() else None
    if r:
        note("$ atlas.py verifier-entrees\n" + r.stdout + r.stderr); assert r.returncode == 0
    entree, sortie = TRAVAIL / "recette_entree", TRAVAIL / "recette_sortie"
    pipeline.recuperer(entree)
    note("# L01, L02 et les lots relus depuis depot/ avec le ticket prj_sco")
    p = subprocess.run([sys.executable, str(LIVRABLE / "scripts" / "traitement.py"), str(entree), str(sortie)], capture_output=True, text=True)
    note("$ traitement.py depot sortie\n" + p.stdout + p.stderr)
    b = json.loads((sortie / "bilan.json").read_text(encoding="utf-8"))
    shutil.rmtree(entree); shutil.rmtree(sortie)
    assert b["total_unique"] == 15000 and b["lots"][1]["rejetees"] == 6 and b["rejeu_L02"]["ajoutees"] == 0
    return "prj_sco", f"{b['total_unique']} évaluations uniques ; {b['lots'][1]['rejetees']} rejets au premier traitement de L02 ; rejeu : {b['rejeu_L02']['ajoutees']} ligne ajoutée."


def T02():
    _, out = cmd("prj_ana", f"hdfs dfs -cat {F_PUB} 2>/dev/null", True)
    diffuses = {l.split(",")[0]: int(l.split(",")[1]) for l in out.strip().splitlines()[1:]}
    yarn = dict((c, int(n)) for c, n in (l.split() for l in (RES / "effectifs_yarn.tsv").read_text().split("\n") if l))
    note(f"# effectifs YARN (preuves/T02_yarn.txt) : {yarn}")
    assert yarn == diffuses and len(yarn) == 12
    b = json.loads((RES / "bilan.json").read_text(encoding="utf-8"))["seuil"]
    note(f"# mini-échantillon : 9 étudiants -> {b['etudiants_9_diffuses']} groupe diffusé ; 10 étudiants -> {b['etudiants_10_diffuses']}")
    assert b["etudiants_9_diffuses"] == 0
    return "prj_ana", "12 effectifs concordants entre YARN et la diffusion ; le mini-groupe de 9 étudiants est exclu."


def T03():
    adm(f"echo 'temoin ACL sans contenu sensible' | hdfs dfs -put -f - {TEMOIN}; hdfs dfs -chmod 600 {TEMOIN}; hdfs dfs -setfacl -b {TEMOIN}")
    adm(f"hdfs dfs -stat '%A %u:%g %n' {TEMOIN}; hdfs dfs -getfacl {TEMOIN}")
    cmd("prj_ana", f"hdfs dfs -cat {TEMOIN}", False)
    adm(f"hdfs dfs -setfacl -m user:prj_ana:r--,mask::--- {TEMOIN}; hdfs dfs -getfacl {TEMOIN}")
    cmd("prj_ana", f"hdfs dfs -cat {TEMOIN}", False)
    adm(f"hdfs dfs -setfacl -m mask::r-- {TEMOIN}; hdfs dfs -getfacl {TEMOIN}")
    cmd("prj_ana", f"hdfs dfs -cat {TEMOIN}", True)
    adm(f"hdfs dfs -setfacl -b {TEMOIN}; hdfs dfs -getfacl {TEMOIN}")
    cmd("prj_ana", f"hdfs dfs -cat {TEMOIN}", False)
    return "prj_ana", "Mode 600 : refus. ACL avec masque --- : refus. Masque r-- : lecture. ACL retirée : refus."


def T04():
    cmd(None, "klist", False)
    cmd(None, f"hdfs getconf -confKey hadoop.security.authentication", True)
    _, out = cmd(None, f"hdfs dfs -cat {F_PUB}", False)
    assert "GSS" in out or "Kerberos" in out or "AccessControlException" in out
    cmd("prj_ana", "klist", True)
    lire("prj_ana", F_PUB, True)
    _, out = cmd("prj_ana", f"hdfs dfs -cat {F_REJ}", False)
    assert "Permission denied" in out
    return "sans ticket puis prj_ana", "Sans ticket : échec d'authentification. Avec ticket : lecture autorisée ; refus d'autorisation sur rejets/ avec le même ticket."


def T05():
    cmd("prj_sco", f"echo temoin | hdfs dfs -put - {RACINE}/depot/temoin_sco.txt", True)
    _, out = cmd("prj_ana", f"echo temoin | hdfs dfs -put - {RACINE}/depot/temoin_ana.txt", False)
    assert "Permission denied" in out
    adm(f"hdfs dfs -rm -skipTrash {RACINE}/depot/temoin_sco.txt")
    return "prj_sco, prj_ana", "Écriture autorisée pour la scolarité, refusée pour l'analyste."


def T06():
    lire("prj_ens", F_INTERNE, True); lire("prj_aud", F_INTERNE, False); lire("prj_ana", F_INTERNE, False)
    return "prj_ens, prj_aud, prj_ana", "Enseignant autorisé ; auditeur et analyste refusés."


def T07():
    ranger.main("attribuer"); note("# rôle Analyste attribué à prj_ana (Ranger)")
    d = attendre("prj_ana", F_INTERNE, True)
    cmd("prj_ana", "klist", True); lire("prj_ana", F_INTERNE, True)
    return "prj_ana", f"Lecture du fichier interne autorisée {d} s après l'attribution du rôle."


def T08():
    lire("prj_sco", F_IDENT, True)
    avant = len([e for e in audit_passage() if e["reqUser"] == "prj_ana" and e["resource"] == F_IDENT])
    for _ in range(3):
        lire("prj_ana", F_IDENT, False); time.sleep(2)
    for _ in range(2):                                          # témoin sous le seuil
        lire("prj_ens", F_REJ, False); time.sleep(2)
    ev = attendre_audit(lambda ev: len([e for e in ev if e["reqUser"] == "prj_ana" and e["resource"] == F_IDENT]) >= avant + 3
                        and len([e for e in ev if e["reqUser"] == "prj_ens" and e["resource"] == F_REJ]) >= 2)
    brut = TRAVAIL / "audit_export.json"; brut.write_text(json.dumps(ev), encoding="utf-8")
    (PREUVES / "T08_audit_ranger.json").write_text(json.dumps([e for e in ev if e["resource"] in (F_IDENT, F_REJ)], ensure_ascii=False, indent=1), encoding="utf-8")
    alertes = surveiller.detecter(ev)
    for a in alertes:
        note(f"ALERTE  {a['identite']}  {a['refus']} refus sur {a['chemin']}  entre {a['debut']} et {a['fin']}")
    cible = [a for a in alertes if a["identite"] == "prj_ana" and a["chemin"] == F_IDENT]
    assert len(cible) == 1 and not [a for a in alertes if a["identite"] == "prj_ens"]
    note("# cas sous le seuil : 2 refus de prj_ens sur rejets/ -> aucune alerte")
    (PREUVES / "T08_alertes.json").write_text(json.dumps(alertes, ensure_ascii=False, indent=1), encoding="utf-8")
    return "prj_sco, prj_ana", f"Scolarité autorisée ; 3 refus et 1 alerte pour l'analyste ({cible[0]['refus']} refus). 2 refus de l'enseignant : aucune alerte."


def T09():
    cmd("prj_ana", "klist", True)
    ranger.main("retirer"); note("# rôle Analyste retiré à prj_ana")
    d = attendre("prj_ana", F_INTERNE, False)
    cmd("prj_ana", "klist", True)
    _, out = lire("prj_ana", F_INTERNE, False); lire("prj_ens", F_INTERNE, True); lire("prj_ana", F_PUB, True)
    time.sleep(8)
    code, nat = dans_hdfs(f"grep -hF 'src={F_INTERNE}' $HADOOP_LOG_DIR/hdfs-audit.log* | grep -F 'cmd=open' | grep -F prj_ana | tail -n 4")
    note("# journal natif du NameNode (hdfs-audit.log)\n" + nat.decode())
    return "prj_ana, prj_ens", f"Refus effectif {d} s après le retrait, ticket toujours valide ; enseignant autorisé sur l'interne, analyste sur la diffusion."


def T10():
    ev = attendre_audit(lambda ev: [e for e in ev if e["reqUser"] == "prj_ens" and e["resource"] == F_INTERNE and int(e["result"]) == 1])
    lignes, dernier, vus_interne = [], {}, set()
    dernier_ens = max(e["evtTime"] for e in ev if e["reqUser"] == "prj_ens" and e["resource"] == F_INTERNE)
    for e in ev:
        u, f, r = e["reqUser"], e["resource"], int(e["result"])
        if e.get("action") != "read" or (f, u) not in ((F_IDENT, "prj_ana"), (F_IDENT, "prj_sco"), (F_INTERNE, "prj_ana"), (F_INTERNE, "prj_ens")):
            continue
        # une ligne à chaque changement de décision ; les trois refus qui déclenchent l'alerte sont tous gardés
        refus_identites = f == F_IDENT and u == "prj_ana"
        if not refus_identites and dernier.get((u, f)) == r and e["evtTime"] != dernier_ens:
            continue
        dernier[(u, f)] = r
        if refus_identites:
            action = "compte dans l'alerte (3 refus en 5 minutes), puis retrait du rôle temporaire"
        elif u == "prj_sco":
            action = "accès légitime de la scolarité"
        elif u == "prj_ens":
            action = "continuité de service de l'enseignant"
        elif r == 1:
            action = "lecture pendant la mission temporaire"
        else:
            action = "retour à l'état attendu après retrait" if u in vus_interne else "avant attribution du rôle"
        if (u, f, r) == ("prj_ana", F_INTERNE, 1):
            vus_interne.add(u)
        lignes.append({"heure_utc": e["evtTime"], "identite": u, "chemin": f, "operation": e["access"],
                       "decision": "autorisé" if r == 1 else "refusé", "source": "audit Ranger (Solr)",
                       "politique": e.get("policy") if str(e.get("policy")) != "-1" else f"aucune (moteur {e.get('enforcer')})",
                       "reference_trace": e["id"], "action_reponse": action})
    with open(RES / "extrait_incident.csv", "w", encoding="utf-8", newline="") as s:
        w = csv.DictWriter(s, list(lignes[0]), lineterminator="\n"); w.writeheader(); w.writerows(lignes)
    admin("install -d -m 0700 /tmp/atlas-ext")
    pipeline.copier_conteneur(RES / "extrait_incident.csv", "/tmp/atlas-ext/extrait_incident.csv")
    adm(f"hdfs dfs -put -f /tmp/atlas-ext/extrait_incident.csv {F_EXT}; hdfs dfs -chmod 600 {F_EXT}; rm -rf /tmp/atlas-ext")
    cmd("prj_aud", f"hdfs dfs -cat {F_EXT} 2>/dev/null", True); lire("prj_ens", F_EXT, False)
    return "prj_aud, prj_ens", f"Extrait de {len(lignes)} événements : auditeur autorisé, enseignant refusé."


def T11():
    src = (DONNEES / "evaluations_initiales.csv").read_text(encoding="utf-8").splitlines()[0]
    interne = octets_hdfs(F_INTERNE).decode(); pub = octets_hdfs(F_PUB).decode()
    note(f"source    : {src}\ninterne   : {interne.splitlines()[0]}\ndiffusion : {pub.splitlines()[0]}")
    with open(DONNEES / "identites.csv", encoding="utf-8", newline="") as s:
        ident = list(csv.DictReader(s))
    champs = set()
    for ligne in interne.splitlines()[1:]:
        champs.update(ligne.split(","))
    fuites = [v for e in ident for v in (e["matricule"], e["nom_fictif"], e["courriel_fictif"]) if v in champs]
    fuites += [e["matricule"] for e in ident if e["matricule"] in interne] + [e["courriel_fictif"] for e in ident if e["courriel_fictif"] in interne]
    note(f"# matricules, noms ou courriels retrouvés dans le fichier interne : {len(fuites)}")
    cle = secret("hmac.key").read_bytes()
    attendus = {traitement.pseudonyme(e["matricule"], cle) for e in ident}
    vus = {l.split(",")[1] for l in interne.splitlines()[1:]}
    lots = [traitement.lire(DONNEES / n) for n in ("evaluations_initiales.csv", "evaluations_lot_02.csv")]
    communs = {l["matricule"] for l in lots[0]} & {l["matricule"] for l in lots[1]}
    note(f"# pseudonymes distincts attendus : {len(attendus)} ; présents dans l'interne : {len(vus)} ; "
         f"étudiants communs à L01 et L02 : {len(communs)}, chacun gardant le même pseudonyme (HMAC avec la même clé)")
    note((RES / "apercu_masque.csv").read_text(encoding="utf-8"))
    assert not fuites and len(attendus) == 2400 and vus <= attendus
    return "administration", "Pseudonymes stables (2 400 distincts), aucun matricule, nom ou courriel dans l'interne, courriels masqués, diffusion agrégée."


def gpg(passfile, entree, sortie, home):
    env = dict(os.environ, GNUPGHOME=str(home))
    return subprocess.run(["gpg", "--batch", "--yes", "--pinentry-mode", "loopback", "--no-symkey-cache", "--passphrase-file", str(passfile),
                           "-o", str(sortie), "-d", str(entree)], env=env, capture_output=True, text=True)


def T12():
    d = TRAVAIL / "t12"; shutil.rmtree(d, ignore_errors=True); d.mkdir(mode=0o700); (d / "g1").mkdir(mode=0o700); (d / "g2").mkdir(mode=0o700)
    (d / "o.gpg").write_bytes(octets_hdfs(F_IDENT))
    r = gpg(secret("gpg.pass"), d / "o.gpg", d / "clair.csv", d / "g1")
    h1, h2 = (hashlib.sha256((x).read_bytes()).hexdigest() for x in (DONNEES / "identites.csv", d / "clair.csv"))
    note(f"$ gpg -d identites.csv.gpg   (secret autorisé)\n  code retour {r.returncode}\n  sha256 référence : {h1}\n  sha256 déchiffré : {h2}")
    (d / "faux.pass").write_text("ceci-n-est-pas-le-secret")
    r2 = gpg(d / "faux.pass", d / "o.gpg", d / "refus.csv", d / "g2")
    note(f"$ gpg -d identites.csv.gpg   (autre trousseau, mauvais secret, sans cache d'agent)\n{r2.stderr.strip()}\n  code retour {r2.returncode}")
    assert r.returncode == 0 and h1 == h2 and r2.returncode != 0 and not (d / "refus.csv").exists()
    shutil.rmtree(d)
    return "détenteur du secret / session sans secret", "Déchiffrement intègre (SHA-256 identique) avec le secret ; échec sans le bon secret."


def T13():
    SAUVEGARDE.mkdir(mode=0o700, exist_ok=True)
    copie = SAUVEGARDE / "identites.csv.gpg"
    copie.write_bytes(octets_hdfs(F_IDENT)); copie.chmod(0o600)
    h = hashlib.sha256(copie.read_bytes()).hexdigest()
    (SAUVEGARDE / "manifeste_sauvegarde.json").write_text(json.dumps({"objet": F_IDENT, "sha256": h, "date_utc": maintenant(), "octets": copie.stat().st_size}, indent=2))
    note((SAUVEGARDE / "manifeste_sauvegarde.json").read_text())
    cible = f"{RACINE}/restauration/identites.csv.gpg"
    debut = time.time()
    admin("install -d -m 0700 /tmp/atlas-rest")
    pipeline.copier_conteneur(copie, "/tmp/atlas-rest/identites.csv.gpg")
    adm(f"hdfs dfs -put -f /tmp/atlas-rest/identites.csv.gpg {cible}; hdfs dfs -chmod 600 {cible}; rm -rf /tmp/atlas-rest")
    h2 = hashlib.sha256(octets_hdfs(cible)).hexdigest()
    duree = round(time.time() - debut, 1)
    note(f"# restauration et contrôle : {duree} s\nsha256 sauvegarde : {h}\nsha256 restauré   : {h2}")
    adm(f"hdfs dfs -stat '%A %u:%g %n' {cible}; hdfs dfs -test -e {F_IDENT} && echo original conservé")
    lire("prj_ana", cible, False)
    assert h == h2 and copie.read_bytes()[:1] in (b"\x8c", b"\xc3")     # paquet OpenPGP chiffré par clé symétrique
    return "administration, prj_ana", f"Empreintes identiques ({duree} s), objet toujours chiffré, analyste refusé sur la copie."


ATTENDUS = {r["test_id"]: r for r in csv.DictReader(open(LIVRABLE / "config" / "recette_gabarit.csv", encoding="utf-8-sig"))}


def main(ids):
    tickets()                      # nécessaires après toute recréation du conteneur
    ranger.main("retirer")         # état initial : rôle Analyste vide
    time.sleep(15)
    fichier = PREUVES / "recette.csv"
    lignes = {r["test_id"]: r for r in csv.DictReader(open(fichier, encoding="utf-8"))} if fichier.exists() else {}
    echecs = 0
    for t in ids or sorted(ATTENDUS):
        journal.clear(); heure = maintenant(); print(f"\n===== {t} =====")
        try:
            identite, observe = globals()[t](); statut = "Réussi"
        except Exception as e:
            identite, observe, statut = "voir preuve", f"{type(e).__name__} : {e}"[:400], "Échoué"; echecs += 1
        (PREUVES / f"{t}.txt").write_text(f"{t} - {ATTENDUS[t]['action']}\nDébut : {heure}\n\n" + "\n\n".join(journal) + f"\n\nObservé : {observe}\nStatut : {statut}\n", encoding="utf-8")
        lignes[t] = {**ATTENDUS[t], "heure_utc": heure, "identite": identite, "observe": observe, "statut": statut, "preuve": f"preuves/{t}.txt"}
        print(f">> {t} {statut} : {observe}")
        with open(fichier, "w", encoding="utf-8", newline="") as s:
            w = csv.DictWriter(s, list(ATTENDUS[t]), lineterminator="\n"); w.writeheader(); w.writerows(lignes[k] for k in sorted(lignes))
        if statut == "Échoué":
            break
    sys.exit(echecs)


if __name__ == "__main__":
    main(sys.argv[1:])
