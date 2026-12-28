#!/bin/bash
# E02 : comptage MapReduce sous YARN (environnement Hadoop du TP1). L'entrée ne contient que des codes de modules.
# Usage : yarn_comptage.sh <codes_modules.txt> <effectifs_yarn.tsv>
set -e
[ -n "$HADOOP_HOME" ] || { export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 HADOOP_HOME=$HOME/hadoop; export HADOOP_CONF_DIR=$HADOOP_HOME/etc/hadoop HADOOP_MAPRED_HOME=$HADOOP_HOME; export PATH=$PATH:$HADOOP_HOME/bin; }
hdfs --daemon start namenode; hdfs --daemon start datanode
yarn --daemon start resourcemanager; yarn --daemon start nodemanager
hdfs dfsadmin -safemode wait; sleep 8
yarn node -list
entree=/atlas/skia01/codes; sortie=/atlas/skia01/yarn_$(date -u +%Y%m%dT%H%M%S)
hdfs dfs -mkdir -p $entree
hdfs dfs -put -f "$1" $entree/codes_modules.txt
hadoop jar $HADOOP_HOME/share/hadoop/mapreduce/hadoop-mapreduce-examples-*.jar wordcount $entree $sortie 2>&1 | grep -E 'Submitted application|completed successfully|failed|Map input records|Reduce output records'
hdfs dfs -cat $sortie/part-r-00000 | tee "$2"
echo "Sortie HDFS : $sortie"
yarn application -list -appStates FINISHED 2>/dev/null | grep -E 'Application-Id|word count' | tail -3
