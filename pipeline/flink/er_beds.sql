-- T60 (@ley-21): emergency-room beds stream. Kafka (er-list, er-beds) -> Flink SQL -> PostgreSQL.
--
-- The producer (pipeline/kafka/er_producer.py) sends raw strings; all cleaning happens here:
--   * join the ER list (coordinates, once a day) with realtime beds (every 10/60 min) by hpid,
--     keeping ERs that have no bed row (their bed numbers stay NULL, never 0)
--   * numbers from strings, Y/N to booleans, negative available beds -> 'overcrowded'
--   * times: hvidate (KST, yyyyMMddHHmmss) and collected_at (ISO +09:00) -> UTC TIMESTAMP(3).
--     The JDBC driver sends them in the JVM time zone, which is UTC in the official image, into
--     the timestamptz columns Django created (backend/hospitals/models.py, table emergency_rooms).
--
-- Run by pipeline/flink/run-job.sh, which fills ${...} from the environment and calls sql-client.
-- Connectors (pipeline/flink/Dockerfile): flink-sql-connector-kafka 5.0.0-2.2, flink-connector-jdbc
-- 4.1.0-2.2 (core + postgres). Docs: upsert-kafka and JDBC SQL connectors,
-- https://nightlies.apache.org/flink/flink-docs-release-2.2/docs/connectors/table/upsert-kafka/
-- https://nightlies.apache.org/flink/flink-docs-release-2.2/docs/connectors/table/jdbc/

SET 'execution.runtime-mode' = 'streaming';
SET 'pipeline.name' = 'er-beds';
SET 'execution.checkpointing.interval' = '60s';

CREATE TABLE er_list (
  hpid STRING,
  sido STRING,
  collected_at STRING,
  dutyName STRING,
  dutyEmclsName STRING,
  dutyAddr STRING,
  dutyTel1 STRING,
  dutyTel3 STRING,
  wgs84Lat STRING,
  wgs84Lon STRING,
  PRIMARY KEY (hpid) NOT ENFORCED
) WITH (
  'connector' = 'upsert-kafka',
  'topic' = 'er-list',
  'properties.bootstrap.servers' = '${KAFKA_BOOTSTRAP}',
  'properties.group.id' = 'er-beds-flink',
  'key.format' = 'raw',
  'value.format' = 'json',
  'value.fields-include' = 'ALL'
);

CREATE TABLE er_beds (
  hpid STRING,
  sido STRING,
  collected_at STRING,
  hvec STRING,
  hvs01 STRING,
  hv28 STRING,
  hvctayn STRING,
  hvmriayn STRING,
  hvangioayn STRING,
  hvventiayn STRING,
  hvamyn STRING,
  hvidate STRING,
  dutyName STRING,
  dutyTel3 STRING,
  PRIMARY KEY (hpid) NOT ENFORCED
) WITH (
  'connector' = 'upsert-kafka',
  'topic' = 'er-beds',
  'properties.bootstrap.servers' = '${KAFKA_BOOTSTRAP}',
  'properties.group.id' = 'er-beds-flink',
  'key.format' = 'raw',
  'value.format' = 'json',
  'value.fields-include' = 'ALL'
);

CREATE TABLE emergency_rooms (
  hpid STRING,
  name STRING,
  level STRING,
  sido STRING,
  address STRING,
  phone STRING,
  er_phone STRING,
  lat DOUBLE,
  lng DOUBLE,
  beds_available INT,
  beds_total INT,
  pediatric_available INT,
  bed_status STRING,
  ct BOOLEAN,
  mri BOOLEAN,
  angiography BOOLEAN,
  ventilator BOOLEAN,
  ambulance BOOLEAN,
  bed_updated_at TIMESTAMP(3),
  collected_at TIMESTAMP(3),
  PRIMARY KEY (hpid) NOT ENFORCED
) WITH (
  'connector' = 'jdbc',
  'url' = '${JDBC_URL}',
  'table-name' = 'emergency_rooms',
  'username' = '${POSTGRES_USER}',
  'password' = '${POSTGRES_PASSWORD}',
  'sink.buffer-flush.interval' = '2s'
);

-- transform: everything below is tested in pipeline/flink/tests/test_er_beds_sql.py
INSERT INTO emergency_rooms
SELECT
  hpid, name, level, sido, address, phone, er_phone, lat, lng,
  beds_available, beds_total, pediatric_available,
  CASE
    WHEN beds_available IS NULL THEN 'unknown'
    WHEN beds_available > 0 THEN 'available'
    WHEN beds_available = 0 THEN 'full'
    ELSE 'overcrowded'
  END AS bed_status,
  ct, mri, angiography, ventilator, ambulance, bed_updated_at, collected_at
FROM (
  SELECT
    l.hpid AS hpid,
    COALESCE(NULLIF(l.dutyName, ''), b.dutyName, l.hpid) AS name,
    NULLIF(l.dutyEmclsName, '') AS level,
    l.sido AS sido,
    COALESCE(l.dutyAddr, '') AS address,
    NULLIF(l.dutyTel1, '') AS phone,
    COALESCE(NULLIF(b.dutyTel3, ''), NULLIF(l.dutyTel3, '')) AS er_phone,
    TRY_CAST(l.wgs84Lat AS DOUBLE) AS lat,
    TRY_CAST(l.wgs84Lon AS DOUBLE) AS lng,
    TRY_CAST(b.hvec AS INT) AS beds_available,
    TRY_CAST(b.hvs01 AS INT) AS beds_total,
    TRY_CAST(b.hv28 AS INT) AS pediatric_available,
    CASE WHEN COALESCE(b.hvctayn, '') = '' THEN CAST(NULL AS BOOLEAN) ELSE UPPER(b.hvctayn) = 'Y' END AS ct,
    CASE WHEN COALESCE(b.hvmriayn, '') = '' THEN CAST(NULL AS BOOLEAN) ELSE UPPER(b.hvmriayn) = 'Y' END AS mri,
    CASE WHEN COALESCE(b.hvangioayn, '') = '' THEN CAST(NULL AS BOOLEAN) ELSE UPPER(b.hvangioayn) = 'Y' END AS angiography,
    CASE WHEN COALESCE(b.hvventiayn, '') = '' THEN CAST(NULL AS BOOLEAN) ELSE UPPER(b.hvventiayn) = 'Y' END AS ventilator,
    CASE WHEN COALESCE(b.hvamyn, '') = '' THEN CAST(NULL AS BOOLEAN) ELSE UPPER(b.hvamyn) = 'Y' END AS ambulance,
    TO_TIMESTAMP(b.hvidate, 'yyyyMMddHHmmss') - INTERVAL '9' HOUR AS bed_updated_at,
    TO_TIMESTAMP(SUBSTRING(COALESCE(b.collected_at, l.collected_at) FROM 1 FOR 19), 'yyyy-MM-dd''T''HH:mm:ss')
      - INTERVAL '9' HOUR AS collected_at
  FROM er_list AS l
  LEFT JOIN er_beds AS b ON l.hpid = b.hpid
);
