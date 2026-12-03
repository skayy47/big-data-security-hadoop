# Sécurité du Big Data — Hadoop, HDFS, ACL, audit et Kerberos

Quatre travaux pratiques exécutés réellement (ISGA Casablanca, cycle ingénieur Big Data & IA, 2026) :
un cluster Hadoop 3.5.0 monté de zéro, puis sécurisé couche par couche.
Chaque rapport montre les commandes et leurs sorties réelles, y compris les refus d'accès attendus.

| TP | Sujet | Ce qui a été prouvé |
|---|---|---|
| [1](tp1/) | Installation Hadoop + HDFS + YARN (Ubuntu 24.04 sous WSL2, Java 17) | 5 démons actifs, `fsck` HEALTHY, SHA-256 identique local ↔ HDFS, job MapReduce WordCount SUCCEEDED |
| [2](tp2/) | Permissions POSIX et **ACL HDFS** | Lecture refusée puis accordée par ACL ; effet du **masque** (`#effective:---`) ; faille `HADOOP_USER_NAME` démontrée |
| [3](tp3/) | Données sensibles d'une université : matrice d'accès + **journal d'audit** | Matrice avant/après ACL conforme (7/7) ; vrai `hdfs-audit.log` activé ; 5 accès autorisés / 8 refusés |
| [4](tp4/) | **Kerberos** (MIT 1.20.1) : KDC, principals, tickets | `kinit` / `klist` ; sans `+requires_preauth`, le KDC émet un ticket même avec un mauvais mot de passe : corrigé (PREAUTH_FAILED) |

## Points notables

- Bug du sujet relevé : `hdfs dfs -removeAcl` n'existe pas en Hadoop 3.5.0, la bonne commande est `hdfs dfs -setfacl -b`.
- Limite assumée : la partie Ranger du TP4 demandait un cluster de l'enseignant qui n'a pas été fourni ; elle est documentée, pas simulée.
- Aucun mot de passe n'apparaît dans les rapports : les secrets du KDC sont générés aléatoirement et référencés par variable.

## Contenu

Chaque dossier contient le rapport PDF et les captures des interfaces web (NameNode, YARN).

**Stack** : Hadoop 3.5.0 (HDFS, YARN, MapReduce), WSL2 Ubuntu 24.04, MIT Kerberos, Bash.

**Auteur** : Oussama Skia
