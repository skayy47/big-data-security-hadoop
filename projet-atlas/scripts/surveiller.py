#!/usr/bin/env python3
"""E06 : deux contrôles de surveillance.
  surveiller.py services                    état des conteneurs et DataNodes actifs (seuil : moins d'un actif)
  surveiller.py refus <audit.json> [sortie] 3 lectures refusées, même identité et même chemin, en 5 minutes glissantes
  surveiller.py exporter <audit.json>       exporte les décisions Ranger du projet
Fréquence prévue : chaque minute. Intervenant : administrateur de la plateforme (services), responsable sécurité (refus)."""
import json, re, subprocess, sys
from datetime import datetime, timedelta
from atlas_commun import COMPOSE, admin, audit_ranger, maintenant

SEUIL, FENETRE = 3, timedelta(minutes=5)


def instant(t):
    return datetime.fromisoformat(t.replace("Z", "+00:00"))


def detecter(evenements, seuil=SEUIL, fenetre=FENETRE):
    """Une tentative est comptée une seule fois (identifiant d'audit) ; une alerte par rafale."""
    vus, refus = set(), []
    for e in evenements:
        cle = e.get("id") or (e["evtTime"], e["reqUser"], e["resource"], e.get("access"))
        if cle in vus or int(e["result"]) != 0 or e.get("access", "").lower() not in ("read", "open"):
            continue
        vus.add(cle); refus.append(e)
    refus.sort(key=lambda e: instant(e["evtTime"]))
    files, en_alerte, alertes = {}, set(), []
    for e in refus:
        k = (e["reqUser"], e["resource"])
        f = [x for x in files.get(k, []) if instant(e["evtTime"]) - instant(x["evtTime"]) <= fenetre] + [e]
        files[k] = f
        if len(f) >= seuil and k not in en_alerte:
            en_alerte.add(k)
            alertes.append({"identite": k[0], "chemin": k[1], "refus": len(f), "debut": f[0]["evtTime"], "fin": f[-1]["evtTime"]})
        elif len(f) < seuil:
            en_alerte.discard(k)
    return alertes


def services():
    ps = subprocess.run(COMPOSE + ["ps", "-a", "--format", "{{.Service}}|{{.State}}|{{.Health}}"], capture_output=True, text=True).stdout
    alerte = []
    for ligne in sorted(ps.split()):
        nom, etat, sante = ligne.split("|")
        print(f"{maintenant()}  {nom:<12} {etat:<8} {sante}")
        if etat != "running" or sante == "unhealthy":
            alerte.append(nom)
    try:
        rapport = admin("hdfs dfsadmin -report").decode()
        actifs = int(re.search(r"Live datanodes \((\d+)\)", rapport).group(1))
    except (RuntimeError, AttributeError):
        actifs = 0
    print(f"{maintenant()}  DataNodes actifs : {actifs}")
    if actifs < 1:
        alerte.append("DataNode")
    print("ALERTE : " + ", ".join(alerte) if alerte else "Services disponibles, aucune alerte.")
    return 1 if alerte else 0


def main(mode, *args):
    if mode == "services":
        sys.exit(services())
    if mode == "exporter":
        open(args[0], "w", encoding="utf-8").write(json.dumps(audit_ranger(), ensure_ascii=False, indent=1))
    elif mode == "refus":
        alertes = detecter(json.load(open(args[0], encoding="utf-8")))
        for a in alertes:
            print(f"ALERTE  {a['identite']}  {a['refus']} refus sur {a['chemin']}  entre {a['debut']} et {a['fin']}")
        if not alertes:
            print("Aucune alerte.")
        if len(args) > 1:
            open(args[1], "w", encoding="utf-8").write(json.dumps(alertes, ensure_ascii=False, indent=1))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(*sys.argv[1:])
