# One image for every Ohmen application on Condense.
# OHMEN_ROLE selects the app: pulse (input connector), core (transform),
# baseline (threshold rule, laptop runs only), dash (console).
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ohmen ./ohmen
ENV PYTHONUNBUFFERED=1 OHMEN_ROLE=core PORT=8080
EXPOSE 8080
CMD ["python", "-m", "ohmen"]
