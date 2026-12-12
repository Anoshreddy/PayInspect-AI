from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from sqlalchemy import JSON, Boolean, Column, DateTime, MetaData, String, Table, Text, create_engine, select


load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def database_url() -> str:
    raw = os.getenv("DATABASE_URL") or os.getenv("NEON_DATABASE_URL")
    if not raw:
        if os.getenv("ALLOW_SQLITE", "false").lower() == "true":
            return "sqlite:///./payinspect.db"
        raise RuntimeError("DATABASE_URL is required. Set ALLOW_SQLITE=true only for explicit local testing.")
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]
    if raw.startswith("postgresql://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql://"):]
    return raw


URL = database_url()
IS_POSTGRES = URL.startswith("postgresql")
_engine_options: dict[str, Any] = {"future": True, "pool_pre_ping": True}
if IS_POSTGRES:
    # Neon requires TLS. Keep the URL portable while allowing an explicit URL
    # query parameter to override the default connection mode.
    _connect_args: dict[str, Any] = {}
    if "sslmode=" not in URL:
        _connect_args["sslmode"] = os.getenv("DATABASE_SSLMODE", "require")
    _engine_options.update({
        "connect_args": _connect_args,
        "pool_size": int(os.getenv("DATABASE_POOL_SIZE", "5")),
        "max_overflow": int(os.getenv("DATABASE_MAX_OVERFLOW", "5")),
        "pool_timeout": int(os.getenv("DATABASE_POOL_TIMEOUT", "30")),
        "pool_recycle": int(os.getenv("DATABASE_POOL_RECYCLE", "1800")),
    })
else:
    _engine_options["connect_args"] = {"check_same_thread": False}
engine = create_engine(URL, **_engine_options)
metadata = MetaData()


def _table(name: str, *, schema: str | None = None) -> Table:
    return Table(name, metadata, Column("id", String(120), primary_key=True), Column("payload", JSON, nullable=False), Column("created_at", DateTime(timezone=True), nullable=False, default=utcnow), schema=schema)


runs_table = _table("runs")
evidence_table = _table("evidence")
findings_table = _table("findings")
carts_table = _table("carts", schema="store" if IS_POSTGRES else None)
orders_table = _table("orders", schema="store" if IS_POSTGRES else None)
payments_table = _table("payment_attempts", schema="store" if IS_POSTGRES else None)
products_table = _table("products", schema="store" if IS_POSTGRES else None)
ai_calls_table = _table("ai_calls")
bug_table = Table("bug_configuration", metadata, Column("id", String(20), primary_key=True), Column("name", String(100), nullable=False), Column("description", Text, nullable=False), Column("severity", String(20), nullable=False), Column("enabled", Boolean, nullable=False, default=False), schema="store" if IS_POSTGRES else None)


def init_database() -> None:
    if IS_POSTGRES:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS store")
    metadata.create_all(engine)


def save_payload(table: Table, record_id: str, payload: dict[str, Any]) -> None:
    with engine.begin() as connection:
        existing = connection.execute(select(table.c.id).where(table.c.id == record_id)).first()
        values = {"id": record_id, "payload": payload, "created_at": utcnow()}
        if existing:
            connection.execute(table.update().where(table.c.id == record_id).values(payload=payload))
        else:
            connection.execute(table.insert().values(**values))


def get_payload(table: Table, record_id: str) -> dict[str, Any] | None:
    with engine.begin() as connection:
        row = connection.execute(select(table.c.payload).where(table.c.id == record_id)).first()
    return row[0] if row else None


def list_payloads(table: Table) -> list[dict[str, Any]]:
    with engine.begin() as connection:
        rows = connection.execute(select(table.c.payload).order_by(table.c.created_at.desc())).all()
    return [row[0] for row in rows]


def delete_store_data() -> None:
    with engine.begin() as connection:
        for table in (payments_table, orders_table, carts_table):
            connection.execute(table.delete())


def ensure_products(defaults: list[dict[str, Any]]) -> None:
    with engine.begin() as connection:
        if connection.execute(select(products_table.c.id)).first():
            return
        connection.execute(products_table.insert(), [{"id": item["id"], "payload": item, "created_at": utcnow()} for item in defaults])


def load_bug_configuration(defaults: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    with engine.begin() as connection:
        rows = connection.execute(select(bug_table)).mappings().all()
        if not rows:
            connection.execute(bug_table.insert(), defaults)
            return {item["id"]: item for item in defaults}
    return {row["id"]: dict(row) for row in rows}


def save_bug_configuration(bug: dict[str, Any]) -> None:
    with engine.begin() as connection:
        connection.execute(bug_table.update().where(bug_table.c.id == bug["id"]).values(enabled=bug["enabled"], name=bug["name"], description=bug["description"], severity=bug["severity"]))


def db_health() -> dict[str, Any]:
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("SELECT 1")
        return {"configured": True, "dialect": engine.dialect.name, "persistent": True}
    except Exception as exc:
        return {"configured": True, "dialect": engine.dialect.name, "persistent": False, "error": str(exc)}
