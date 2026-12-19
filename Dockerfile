FROM python:3.14-slim
WORKDIR /opt/relay
COPY *.py *.jsonl *.json *.sql ./
ENV PYTHONDONTWRITEBYTECODE=1
USER 65534:65534
CMD ["python", "ablation.py"]
