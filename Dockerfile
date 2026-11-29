# One image for every Ohmen application on Condense.
# OHMEN_ROLE selects the app: pulse (input connector), core (transform),
# baseline (threshold rule, laptop runs only), dash (console).
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
# Some build sandboxes cannot reach PyPI; fall back to Debian's packaged client.
RUN pip install --no-cache-dir --default-timeout=60 --retries 1 -r requirements.txt \
 || (apt-get update && apt-get install -y --no-install-recommends python3-confluent-kafka \
     && rm -rf /var/lib/apt/lists/*)
COPY ohmen ./ohmen
ENV PYTHONUNBUFFERED=1 OHMEN_ROLE=core PORT=8080
EXPOSE 8080
CMD ["sh", "-c", "for p in python3.12 /usr/bin/python3; do $p -c 'import confluent_kafka' 2>/dev/null && exec $p -m ohmen; done; echo 'no Kafka client library'; exit 1"]
