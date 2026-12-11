# Airflow 3.4.0 + PySpark 4.3.0 (local mode): T53 retrain DAG and T54 daily_consult_report.
# Used by the local pipeline profile and the server pipeline (infra/docker-compose.pipeline.yml).
#
# Extending the official image (USER root for apt, back to airflow for pip, keep the Airflow
# version and the image's constraints file):
#   https://github.com/apache/airflow/blob/3.4.0/docker-stack-docs/build.rst
#   https://github.com/apache/airflow/blob/3.4.0/docker-stack-docs/docker-examples/extending/add-apt-packages/Dockerfile
#   https://github.com/apache/airflow/blob/3.4.0/docker-stack-docs/docker-examples/extending/add-pypi-packages-constraints/Dockerfile
# The base image is Debian trixie; Spark 4 runs on Java 17 or 21 (trixie ships 21).
FROM apache/airflow:3.4.0-python3.12

USER root
RUN apt-get update \
  && apt-get install -y --no-install-recommends openjdk-21-jre-headless \
  && apt-get autoremove -yqq --purge \
  && apt-get clean \
  && rm -rf /var/lib/apt/lists/*
USER airflow

COPY requirements.txt /tmp/pipeline-requirements.txt
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" \
      -r /tmp/pipeline-requirements.txt --constraint "${HOME}/constraints.txt"
