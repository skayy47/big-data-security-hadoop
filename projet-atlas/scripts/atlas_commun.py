"""Réglages et aides communs aux scripts Atlas. Aucun secret n'est écrit ici."""
import json, os, secrets, subprocess
from datetime import datetime, timezone
from pathlib import Path

ID_PROJET = "skia01"
RACINE = f"/formation/tp4/projet/{ID_PROJET}"
LIVRABLE = Path(__file__).resolve().parents[1]
TP4 = Path(os.environ.get("TP4_DIR", Path.home() / "TP4" / "TP4_Laboratoire"))
TRAVAIL = Path(os.environ.get("ATLAS_TRAVAIL", Path.home() / "atlas-travail"))   # espace local protégé (0700)
DONNEES = Path(os.environ.get("ATLAS_DONNEES", TRAVAIL / "donnees"))
SECRETS = TRAVAIL / "secrets"
REALM = "TP4.EXAMPLE"
ROLES = ("prj_sco", "prj_ens", "prj_ana", "prj_aud")
CC = "/home/tp4client/.tp4"                      # caches de tickets et keytabs de test, dans le conteneur
COMPOSE = ["docker", "compose", "-p", "tp4securite", "-f", str(TP4 / "compose.yaml")]


def maintenant():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def secret(nom):
    """Crée une fois un secret aléatoire (fichier 0600) et renvoie son chemin."""
    SECRETS.mkdir(mode=0o700, parents=True, exist_ok=True)
    f = SECRETS / nom
    if not f.exists():
        fd = os.open(f, os.O_CREAT | os.O_WRONLY, 0o600)
        os.write(fd, secrets.token_urlsafe(32).encode()); os.close(fd)
    return f


def dans_hdfs(script, user="root", entree=None):
    """Exécute un script bash dans le conteneur HDFS et renvoie (code, sortie)."""
    r = subprocess.run(COMPOSE + ["exec", "-T", "-u", user, "hdfs", "bash", "-c", script],
                       input=entree, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode, r.stdout


def admin(commandes):
    """Commandes d'administration avec le ticket du service NameNode, détruit à la fin."""
    script = ("export KRB5CCNAME=FILE:/root/projet-admin.ccache; "
              "kinit -kt /var/lib/tp4/hdfs/keytabs/nn.keytab nn/hdfs.tp4.example@TP4.EXAMPLE || exit 9; "
              f"set -e; trap 'kdestroy -q' EXIT; {commandes}")
    code, sortie = dans_hdfs(script)
    if code:
        raise RuntimeError(sortie.decode(errors="replace"))
    return sortie


def client(identite, commande):
    """Commande exécutée sous un compte métier. identite=None : aucun ticket. Renvoie (code, texte)."""
    cache = f"{CC}/{identite or 'vide'}.ccache"
    code, sortie = dans_hdfs(f"export KRB5CCNAME=FILE:{cache}; unset HADOOP_USER_NAME; umask 077; {commande}", user="tp4client")
    return code, sortie.decode("utf-8", "replace")


def tickets():
    """Principaux prj_*, keytabs de test (0600, dans le conteneur) et un ticket par compte."""
    for r in ROLES:
        code, out = dans_hdfs(
            f"set -e; install -d -m 0700 -o tp4client -g tp4clients {CC}; "
            f"kadmin.local -q 'getprinc {r}@{REALM}' 2>/dev/null | grep -q '^Principal:' || kadmin.local -q 'addprinc -randkey {r}@{REALM}' >/dev/null; "
            f"test -s {CC}/{r}.keytab || kadmin.local -q 'ktadd -k {CC}/{r}.keytab {r}@{REALM}' >/dev/null; "
            f"chown tp4client:tp4clients {CC}/{r}.keytab; chmod 600 {CC}/{r}.keytab")
        if code:
            raise RuntimeError(out.decode(errors="replace"))
        code, out = client(r, f"kinit -kt {CC}/{r}.keytab {r}@{REALM}")
        if code:
            raise RuntimeError(out)


def audit_ranger(prefixe=RACINE, lignes=2000):
    """Décisions Ranger enregistrées dans Solr pour les chemins du projet (ordre chronologique)."""
    code, out = dans_hdfs(
        "curl -fsSG --data-urlencode 'q=repo:tp4_hdfs' "
        "--data-urlencode 'fl=id,evtTime,reqUser,access,action,resource,result,policy,enforcer,repo' "
        f"--data-urlencode 'sort=evtTime asc' --data-urlencode 'rows={lignes}' "
        f"--data-urlencode 'fq=resource:\\/{prefixe.strip('/').replace('/', chr(92) + '/')}*' "
        "http://ranger-solr:8983/solr/ranger_audits/select")
    if code:
        raise RuntimeError(out.decode(errors="replace"))
    return [d for d in json.loads(out)["response"]["docs"] if d.get("resource", "").startswith(prefixe)]
