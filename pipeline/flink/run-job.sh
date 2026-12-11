#!/usr/bin/env bash
# Submit pipeline/flink/er_beds.sql to the Flink session cluster once (T60, @ley-21).
# Fills ${KAFKA_BOOTSTRAP} ${JDBC_URL} ${POSTGRES_USER} ${POSTGRES_PASSWORD} from the environment;
# the filled file stays inside the container and is never printed (it holds the DB password).
set -euo pipefail
JM="${FLINK_JOBMANAGER:-flink-jobmanager}:8081"
SQL=/tmp/er_beds.sql

for v in KAFKA_BOOTSTRAP JDBC_URL POSTGRES_USER POSTGRES_PASSWORD; do
  if [ -z "${!v:-}" ]; then echo "missing env $v" >&2; exit 2; fi
done

# sql-client reads the cluster address from the config file (Flink docker docs, "SQL Client").
printf '\nrest.address: %s\nrest.port: 8081\njobmanager.rpc.address: %s\n' \
  "${FLINK_JOBMANAGER:-flink-jobmanager}" "${FLINK_JOBMANAGER:-flink-jobmanager}" >> /opt/flink/conf/config.yaml

echo "waiting for the JobManager at $JM"
for _ in $(seq 1 60); do
  if /opt/flink/bin/flink list -m "$JM" -r >/tmp/jobs.txt 2>/dev/null; then break; fi
  sleep 2
done
if grep -q ": er-beds (RUNNING)" /tmp/jobs.txt 2>/dev/null; then
  echo "job er-beds is already running; nothing to submit"
  exit 0
fi

esc() { printf '%s' "$1" | sed -e 's/[\/&|]/\\&/g' -e "s/'/''/g"; }
sed -e "s|\${KAFKA_BOOTSTRAP}|$(esc "$KAFKA_BOOTSTRAP")|g" \
    -e "s|\${JDBC_URL}|$(esc "$JDBC_URL")|g" \
    -e "s|\${POSTGRES_USER}|$(esc "$POSTGRES_USER")|g" \
    -e "s|\${POSTGRES_PASSWORD}|$(esc "$POSTGRES_PASSWORD")|g" \
    /opt/flink/usrlib/er_beds.sql > "$SQL"
chmod 600 "$SQL"
echo "submitting er-beds"
exec /opt/flink/bin/sql-client.sh -f "$SQL"
