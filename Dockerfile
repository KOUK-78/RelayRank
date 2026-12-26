FROM python:3.14-slim
WORKDIR /opt/relay
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 RELAY_IN_CONTAINER=1
COPY requirements.txt ./
COPY journal_view.py research_log.py ./
COPY web/journal.js web/journal.css ./web/
RUN python -m pip install --no-cache-dir -r requirements.txt && mkdir -p runtime && chown 65534:65534 runtime
COPY api.py catalog.py deploy.py diagnostics.py engine.py export_dashboard.py learned.py mastery.py models.py policy.py practice.py rank.py relay.py relay_smoke.py store.py stress.py studio.py study.py tasks.py telemetry.py verify_sql.py week1.py ./
COPY diagnostic_records.jsonl pilot.jsonl routing_records.jsonl smoke_results.jsonl example.json quiz.json plan.json schema.sql LESSONS.md ./
COPY web/app.js web/ranking.js web/workshop.js web/dashboard.js web/dashboard.css web/studio.css web/index.html web/mark.svg web/script.json web/walkthrough.mp4 ./web/
COPY results/week2.json results/week3.json results/journal_summary.json ./results/
COPY results/release/week4.json ./results/release/
COPY results/router_v6/catalog.json results/router_v6/live.json results/router_v6/paired.json results/router_v6/power.json ./results/router_v6/
COPY results/router_v7/report.json ./results/router_v7/
COPY results/router_v8/report.json results/router_v8/followup.json ./results/router_v8/
USER 65534:65534
EXPOSE 8794 8765
HEALTHCHECK --interval=30s --timeout=10s --retries=3 CMD ["python", "deploy.py", "--probe"]
CMD ["python", "deploy.py"]
