# T54 실서버 캡처 (GCP, 2026-12-16)

데이터는 시연용 가짜 데이터(source=simulated, 14일 × 150건)입니다.

| 화면 | 설명 |
|---|---|
| ![](01-airflow-dag-graph.png) | daily_consult_report DAG: store → report → purge |
| ![](02-airflow-runs-14days.png) | 14일 치 실행 기록(모두 성공) |
| ![](03-hdfs-partitions.png) | HDFS 날짜별 파티션(/medipath/consult/dt=...) |
| [report-2026-12-15.md](report-2026-12-15.md) | 일일 리포트 예시: 요약·진료과/질환 비율·오류 분석·앱 의견 통계 |
