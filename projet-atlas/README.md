# Projet individuel Observatoire Atlas

> README de la remise, complété pour la publication (tests hors ligne, rejeu du 27 décembre). Vue d'ensemble : [README du dépôt](../README.md). Rapport complet : [rapport.pdf](rapport.pdf).

**Nom et prénom :** Oussama Skia
**Identifiant du projet :** `skia01`
**Chemin HDFS du projet :** `/formation/tp4/projet/skia01`

## Environnements

| Environnement | Versions | HDFS | Chemin de travail |
|---|---|---|---|
| Laboratoire sécurisé (kit TP4, WSL2 `TP4-KDC`) | Docker 29.1.3, Hadoop 3.4.2, Java 8, Ranger 2.9.0, MIT Kerberos, Python 3.12.3, GnuPG 2.4.4 | `hdfs://hdfs.tp4.example:9000` | `/formation/tp4/projet/skia01` |
| YARN (installation du TP1, WSL2 `Ubuntu`, non sécurisée) | Hadoop 3.5.0, Java 17 | `hdfs://localhost:9000` | `/atlas/skia01` |

Services du laboratoire : PostgreSQL, Solr (audit), Ranger Admin (`http://127.0.0.1:6080`, service `tp4_hdfs`), conteneur HDFS (KDC, NameNode, DataNode, plugin Ranger).

## Préparation

1. Kit TP4 dans `~/TP4/TP4_Laboratoire` (autre emplacement : variable `TP4_DIR`).
2. Ressources Atlas : copier le contenu de `donnees/` dans `~/atlas-travail/donnees` (dossier 0700 ; variables `ATLAS_TRAVAIL`, `ATLAS_DONNEES`).
3. Contrôle des données : `python3 outils/atlas.py verifier-entrees` (dans le dossier des ressources).
4. Mot de passe d'administration Ranger du kit, saisi sans l'écrire dans un fichier :

```bash
read -rsp "Mot de passe Ranger : " RANGER_PWD; export RANGER_PWD
```

## Démarrage

```bash
cd ~/TP4/TP4_Laboratoire && bash tp4.sh up
bash tp4.sh status
```

Le laboratoire est prêt quand les conteneurs sont actifs et que `tp4securite-hdfs-1` est `healthy`.

## Import et traitement

Depuis le dossier `scripts/` du livrable :

```bash
python3 configurer_ranger.py appliquer   # comptes prj_*, rôles, six politiques
python3 pipeline.py                      # zones, dépôt par prj_sco, traitement, chiffrement, chargement
python3 configurer_ranger.py exporter    # config/ranger_politiques_roles.json
```

`pipeline.py` appelle `traitement.py <entrée> <sortie>`, qui valide L01 puis L02, rejoue L02 (0 ligne ajoutée) et écrit les résultats. Entrées : `~/atlas-travail/entree` (supprimée après chargement). Sorties : `~/atlas-travail/sortie`, puis `resultats/`.

Comptage YARN (distribution `Ubuntu`, utilisateur `hadoop`), avec un fichier d'un code de module par évaluation acceptée :

```bash
# côté TP4-KDC
tail -n +2 ~/atlas-travail/sortie/evaluations_pseudo.csv | cut -d, -f3 > codes_modules.txt
# côté Ubuntu, utilisateur hadoop
bash yarn_comptage.sh codes_modules.txt effectifs_yarn.tsv
```

Copier `effectifs_yarn.tsv` dans `resultats/` avant l'essai T02.

## Authentification et droits

Principaux de test : `prj_sco`, `prj_ens`, `prj_ana`, `prj_aud` (`@TP4.EXAMPLE`). Les keytabs de test et les caches de tickets restent dans le conteneur. Rôles Ranger : `Enseignant` (`prj_ens`), `Analyste` (vide, attribution temporaire). Politiques `ATLAS_DEPOT`, `ATLAS_INTERNE`, `ATLAS_CONFIDENTIEL`, `ATLAS_DIFFUSION`, `ATLAS_REJETS`, `ATLAS_AUDIT` (export dans `config/`).

```bash
python3 configurer_ranger.py attribuer   # lecture temporaire pour l'analyste
python3 configurer_ranger.py retirer
```

## Essais, incident et restauration

```bash
python3 recette.py               # T01 à T13, dans l'ordre
python3 recette.py T09           # un seul essai (T09 suppose le rôle attribué par T07)
python3 surveiller.py services
python3 surveiller.py exporter audit.json
python3 surveiller.py refus audit.json alertes.json
python3 conformite.py            # repli natif, version des politiques, contrôles C1 à C4
```

Chaque essai écrit `preuves/Txx.txt` et sa ligne dans `preuves/recette.csv`. T13 sauvegarde le référentiel chiffré hors HDFS (`~/atlas-sauvegarde`), le restaure dans `restauration/` et compare les empreintes SHA-256. Les secrets (`~/atlas-travail/secrets`) ne font pas partie de la remise.

## Tests hors ligne

Les règles de validation, le seuil de diffusion et la détection des refus se testent sans cluster (ajoutés après la remise) :

```bash
pip install pytest
python -m pytest tests -v
```

## Sources et état du projet

Ressources réutilisées : kit et guide du TP4 (laboratoire sécurisé), installation Hadoop du TP1, cahier des charges et ressources Atlas (données, gabarits, `atlas.py`). Les scripts et le rapport ont été préparés avec l'assistance d'un outil d'intelligence artificielle ; les sorties proviennent d'exécutions réelles.

Écarts constatés :

- transport HDFS non chiffré (`hadoop.rpc.protection=authentication`, consoles HTTP) ;
- purge de conservation de `depot/` non automatisée (contrôle C4) ;
- surveillance rejouable mais non planifiée ;
- un seul DataNode, sauvegarde sur le même poste, secrets sans coffre ;
- repli natif actif : un mode HDFS trop large ouvre un fichier sans politique Ranger.
- essai T07 non stable au rejeu : réussi le 22 décembre (13,5 s) et au premier rejeu du 27 décembre (4,4 s), puis échoué environ 3 h 30 plus tard (rôle non pris en compte en 60 s). Cause non établie. Les deux sorties sont dans [`preuves/rejeu_2026-12-27/`](preuves/rejeu_2026-12-27/) ; leurs heures ne sont pas fiables, l'horloge de la machine virtuelle avançait d'environ 5 h 40 ce jour-là.

Le kit de laboratoire, les données d'entrée et le cahier des charges appartiennent à l'enseignant : ils ne sont pas publiés, donc la chaîne complète ne se relance pas depuis ce seul dépôt.
