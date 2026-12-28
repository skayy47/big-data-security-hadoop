# Sécurité du Big Data : Hadoop, Kerberos, Ranger

[![tests](https://github.com/skayy47/big-data-security-hadoop/actions/workflows/tests.yml/badge.svg)](https://github.com/skayy47/big-data-security-hadoop/actions/workflows/tests.yml)

**In English:** a university data lake secured end to end on Hadoop. Kerberos proves who you are, Apache Ranger decides what you can read, student identities are pseudonymised and encrypted, and repeated denied reads raise an alert. Every claim links to the real command output. Built at ISGA Casablanca (Big Data & AI engineering, 2026). Reports and code comments are in French; all student data is fictional.

## Projet final : Observatoire Atlas

Une université fictive reçoit des lots de notes et publie des moyennes par module. Le problème : laisser chacun travailler sans qu'il puisse lire ce qui ne le regarde pas, et pouvoir le prouver.

```mermaid
flowchart LR
    L[Lots de notes] -->|ticket prj_sco| D[HDFS depot]
    D --> T[Traitement Python<br/>validation, HMAC, GnuPG]
    T --> I[interne<br/>pseudonymes]
    T --> C[confidentiel<br/>AES-256]
    T --> P[diffusion<br/>groupes de 10 et plus]
    T -->|codes de modules seuls| Y[YARN<br/>comptage de contrôle]
    K[KDC Kerberos] -->|tickets| U[4 comptes métier]
    U -->|lecture| N{NameNode<br/>plugin Ranger}
    N --> I & C & P
    R[Ranger Admin<br/>6 politiques, 2 rôles] --> N
    N -->|décisions| S[Audit Solr] --> A[Alerte : 3 refus en 5 min]
```

### Résultats mesurés

| Ce qui est vérifié | Résultat | Preuve |
|---|---|---|
| Recette complète du 22 décembre 2026 | 13 essais réussis sur 13 | [recette.csv](projet-atlas/preuves/recette.csv) |
| Intégrité des lots | 15 000 évaluations uniques, 6 anomalies rejetées avec motif, 0 ligne ajoutée au rejeu | [T01](projet-atlas/preuves/T01.txt) |
| Comptage indépendant sous YARN | 12 effectifs sur 12 concordants | [T02](projet-atlas/preuves/T02.txt) |
| Retrait d'un accès | lecture refusée 10,1 s après le retrait du rôle, ticket Kerberos encore valide | [T09](projet-atlas/preuves/T09.txt) |
| Détection | 3 refus déclenchent 1 alerte, 2 refus n'en déclenchent aucune | [T08](projet-atlas/preuves/T08.txt) |
| Chiffrement | déchiffrement identique (SHA-256) avec le secret, échec sans lui | [T12](projet-atlas/preuves/T12.txt) |
| Restauration d'un fichier chiffré | 12 s, empreintes identiques | [T13](projet-atlas/preuves/T13.txt) |
| Reprise après arrêt provoqué de HDFS | 45 s | [E07](projet-atlas/preuves/E07_panne_reprise.txt) |

![Politiques Ranger du projet](projet-atlas/preuves/captures/ui_politiques.png)

### Ce que le projet m'a appris

- **Un ticket valide n'est pas un droit.** Après le retrait du rôle, le ticket de l'analyste reste valide, mais la lecture est refusée : Ranger décide à chaque accès.
- **Ranger ne protège pas d'un `chmod` trop large.** Avec le repli natif actif, un fichier en mode 644 s'ouvre à un compte sans aucune politique ([essai](projet-atlas/preuves/E08_conformite_et_repli.txt)). Tous les fichiers restent donc en mode 600.
- **Hacher un matricule ne suffit pas.** Il suffirait d'essayer tous les matricules : le pseudonyme utilise un HMAC avec une clé gardée hors de HDFS.

### Limites

- Laboratoire sur un seul poste, un seul DataNode, transport HDFS non chiffré, secrets sans coffre.
- L'essai T07 (attribution du rôle) a échoué lors d'un second rejeu le 27 décembre, après un premier rejeu réussi le même jour. Cause non établie ; [les deux sorties sont publiées](projet-atlas/preuves/rejeu_2026-12-27/).
- Le kit de laboratoire et les données de l'enseignant ne sont pas publiés : la chaîne complète ne se relance pas depuis ce seul dépôt.

### Par où commencer

[Rapport PDF](projet-atlas/rapport.pdf) · [Scripts](projet-atlas/scripts/) · [Politiques Ranger exportées](projet-atlas/config/ranger_politiques_roles.json) · [Registre des risques](projet-atlas/registres/risques.csv) · [Mode d'emploi](projet-atlas/README.md)

Les règles de validation et de détection se testent sans cluster, y compris sur le vrai journal d'audit Ranger :

```bash
pip install pytest
python -m pytest projet-atlas/tests -v
```

## Les travaux pratiques qui y mènent

Un cluster Hadoop 3.5.0 monté de zéro, puis sécurisé couche par couche.

| TP | Sujet | Ce qui a été prouvé |
|---|---|---|
| [1](tp1/) | Installation Hadoop, HDFS et YARN (Ubuntu 24.04 sous WSL2, Java 17) | 5 démons actifs, `fsck` HEALTHY, SHA-256 identique local et HDFS, job MapReduce WordCount SUCCEEDED |
| [2](tp2/) | Permissions POSIX et ACL HDFS | Lecture refusée puis accordée par ACL ; effet du masque (`#effective:---`) ; faille `HADOOP_USER_NAME` démontrée |
| [3](tp3/) | Matrice d'accès et journal d'audit | Matrice avant/après ACL conforme (7/7) ; vrai `hdfs-audit.log` ; 5 accès autorisés, 8 refusés |
| [4](tp4/) | Kerberos (MIT 1.20.1) : KDC, principals, tickets | Sans `+requires_preauth`, le KDC émet un ticket même avec un mauvais mot de passe : corrigé (PREAUTH_FAILED) |

- Erreur du sujet relevée : `hdfs dfs -removeAcl` n'existe pas en Hadoop 3.5.0, la bonne commande est `hdfs dfs -setfacl -b`.
- Le rapport du TP4 publié ici s'arrête à Kerberos ; Ranger est mis en œuvre dans le projet final.

## Outils

Hadoop (3.5.0 pour les TP et YARN, 3.4.2 pour le laboratoire sécurisé), Apache Ranger 2.9.0, MIT Kerberos, Solr, Docker, Python 3.12, GnuPG, WSL2 Ubuntu.

## Auteur

Oussama Skia. Le laboratoire sécurisé et le cahier des charges du projet viennent du cours de Pr O. Zahour (ISGA). Les scripts et le rapport du projet ont été préparés avec l'assistance d'un outil d'intelligence artificielle ; les résultats viennent d'exécutions réelles.
