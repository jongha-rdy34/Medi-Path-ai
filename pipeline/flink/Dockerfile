# Flink 2.2 + Kafka and JDBC(PostgreSQL) SQL connectors for the ER beds job (T60, @ley-21).
# Build context: pipeline/. Image tags: https://hub.docker.com/_/flink , https://hub.docker.com/_/maven
# Connector versions for Flink 2.2 (Maven Central, org.apache.flink):
#   flink-sql-connector-kafka 5.0.0-2.2, flink-connector-jdbc-core / -postgres 4.1.0-2.2
# The JDBC connector is not shaded and needs OpenLineage at runtime, so Maven resolves the
# dependencies (flink/connectors/pom.xml) instead of a hand-written list of URLs.

FROM maven:3.9.11-eclipse-temurin-17 AS connectors
COPY flink/connectors/pom.xml /deps/pom.xml
# Logging jars are left out: Flink ships its own (log4j2 + slf4j bridge) in /opt/flink/lib.
RUN mvn -q -B -f /deps/pom.xml dependency:copy-dependencies \
      -DoutputDirectory=/deps/lib -DincludeScope=runtime \
      -DexcludeGroupIds=org.slf4j,org.apache.logging.log4j \
    && ls /deps/lib

FROM flink:2.2.1-java17
COPY --from=connectors --chown=flink:flink /deps/lib/ /opt/flink/lib/
COPY --chown=flink:flink flink/er_beds.sql flink/run-job.sh /opt/flink/usrlib/
# A Windows checkout can turn run-job.sh into CRLF, and bash then stops at `set -o pipefail`
# (local run 2026-12-20). Strip CR here too, in case .gitattributes was not applied.
RUN sed -i 's/\r$//' /opt/flink/usrlib/run-job.sh
