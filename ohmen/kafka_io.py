"""Kafka wiring. Every setting comes from environment variables, so the same
image runs on the Condense-managed cluster (SASL) or a laptop broker (PLAINTEXT).

Topic names are prefixed with OHMEN_PREFIX (the team prefix the organisers
assigned, e.g. "voltstream"), because the shared cluster's ACL only allows
resources that start with it.
"""
from __future__ import annotations

import json
import os
import sys
import time

from confluent_kafka import Consumer, KafkaError, Producer
from confluent_kafka.admin import AdminClient, NewTopic


def env(*names: str, default: str | None = None) -> str | None:
    for n in names:
        v = os.environ.get(n)
        if v not in (None, ""):
            return v
    return default


PREFIX = env("OHMEN_PREFIX", default="ohmen")


def topic(kind: str) -> str:
    """Topic for a stream kind, overridable per kind (OHMEN_TOPIC_TELEMETRY=...)."""
    override = env(f"OHMEN_TOPIC_{kind.upper()}")
    return override or f"{PREFIX}.{kind}"


def _base_conf() -> dict:
    conf = {
        "bootstrap.servers": env("KAFKA_BOOTSTRAP_SERVERS", "KAFKA_BOOTSTRAP_SERVER", "KAFKA_BROKERS",
                                 "BOOTSTRAP_SERVERS", default="localhost:9092"),
        "client.id": env("OHMEN_CLIENT_ID", default=f"{PREFIX}-ohmen"),
        "reconnect.backoff.ms": 250,
        "reconnect.backoff.max.ms": 10000,
        "topic.metadata.refresh.interval.ms": 5000,
    }
    proto = env("KAFKA_SECURITY_PROTOCOL", "SECURITY_PROTOCOL")
    user = env("KAFKA_SASL_USERNAME", "KAFKA_USERNAME", "SASL_USERNAME")
    pwd = env("KAFKA_SASL_PASSWORD", "KAFKA_PASSWORD", "SASL_PASSWORD")
    if user and pwd:
        conf.update({
            "security.protocol": proto or "SASL_SSL",
            "sasl.mechanisms": env("KAFKA_SASL_MECHANISM", "SASL_MECHANISM", default="SCRAM-SHA-512"),
            "sasl.username": user,
            "sasl.password": pwd,
        })
    elif proto:
        conf["security.protocol"] = proto
    ca = env("KAFKA_SSL_CA_LOCATION")
    if ca:
        conf["ssl.ca.location"] = ca
    return conf


def producer() -> Producer:
    conf = _base_conf()
    conf.update({"linger.ms": 50, "compression.type": "lz4", "acks": "1",
                 "message.timeout.ms": 30000})
    return Producer(conf)


def consumer(group_suffix: str, topics: list[str], from_start: bool = False) -> Consumer:
    conf = _base_conf()
    conf.update({
        "group.id": env("OHMEN_GROUP", default=f"{PREFIX}.{group_suffix}"),
        "auto.offset.reset": "earliest" if from_start else "latest",
        "enable.auto.commit": True,
        "session.timeout.ms": 15000,
    })
    c = Consumer(conf)
    c.subscribe(topics)
    return c


def send(p: Producer, t: str, key: str, value: dict) -> None:
    while True:
        try:
            p.produce(t, key=key.encode(), value=json.dumps(value, separators=(",", ":")).encode())
            break
        except BufferError:
            p.poll(0.2)
    p.poll(0)


def messages(c: Consumer, timeout: float = 0.5):
    """Yield (topic, key, dict) forever; survives broker blips (rules sec. 7)."""
    while True:
        m = c.poll(timeout)
        if m is None:
            yield None
            continue
        if m.error():
            if m.error().code() != KafkaError._PARTITION_EOF:
                print(f"[kafka] {m.error()}", file=sys.stderr, flush=True)
                time.sleep(0.5)
            continue
        try:
            val = json.loads(m.value())
        except (ValueError, TypeError):
            continue
        k = m.key().decode() if m.key() else ""
        yield m.topic(), k, val


ALL_KINDS = ("telemetry", "health", "alerts", "baseline", "metrics", "truth", "control")


def ensure_topics(kinds=ALL_KINDS) -> None:
    """Create our prefixed topics if missing (best effort; on Condense they can
    also be created in the Kafka portal beforehand)."""
    if env("OHMEN_CREATE_TOPICS", default="1") != "1":
        return
    try:
        a = AdminClient(_base_conf())
        have = set(a.list_topics(timeout=10).topics)
        new = [NewTopic(topic(k), num_partitions=int(env("OHMEN_PARTITIONS", default="1")),
                        replication_factor=int(env("OHMEN_REPLICATION", default="-1")))
               for k in kinds if topic(k) not in have]
        for t, f in (a.create_topics(new).items() if new else []):
            try:
                f.result(15)
                print(f"[kafka] created {t}", flush=True)
            except Exception as e:  # noqa: BLE001 - exists / not allowed: carry on
                print(f"[kafka] create {t}: {e}", file=sys.stderr, flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"[kafka] topic check skipped: {e}", file=sys.stderr, flush=True)
