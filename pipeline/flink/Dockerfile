# Flink 2.2 + Kafka and JDBC(PostgreSQL) SQL connectors for the ER beds job (T60, @ley-21).
# Build context: pipeline/. Image tags: https://hub.docker.com/_/flink
# Connector versions for Flink 2.2 (Maven Central, org.apache.flink):
#   flink-sql-connector-kafka 5.0.0-2.2, flink-connector-jdbc-core / -postgres 4.1.0-2.2
# PostgreSQL driver 42.7.3 is the version flink-connector-jdbc-postgres 4.1.0-2.2 is built with.
FROM flink:2.2.1-java17
ARG MAVEN=https://repo1.maven.org/maven2
ADD --chown=flink:flink ${MAVEN}/org/apache/flink/flink-sql-connector-kafka/5.0.0-2.2/flink-sql-connector-kafka-5.0.0-2.2.jar /opt/flink/lib/
ADD --chown=flink:flink ${MAVEN}/org/apache/flink/flink-connector-jdbc-core/4.1.0-2.2/flink-connector-jdbc-core-4.1.0-2.2.jar /opt/flink/lib/
ADD --chown=flink:flink ${MAVEN}/org/apache/flink/flink-connector-jdbc-postgres/4.1.0-2.2/flink-connector-jdbc-postgres-4.1.0-2.2.jar /opt/flink/lib/
ADD --chown=flink:flink ${MAVEN}/org/postgresql/postgresql/42.7.3/postgresql-42.7.3.jar /opt/flink/lib/
COPY --chown=flink:flink flink/er_beds.sql flink/run-job.sh /opt/flink/usrlib/
# A Windows checkout can turn run-job.sh into CRLF, and bash then stops at `set -o pipefail`
# (local run 2026-12-20). Strip CR here too, in case .gitattributes was not applied.
RUN sed -i 's/\r$//' /opt/flink/usrlib/run-job.sh
