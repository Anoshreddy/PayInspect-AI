from __future__ import annotations

from pathlib import Path

from .database import IS_POSTGRES, engine, ensure_products
from .store import PRODUCTS


def apply_migrations() -> None:
    if not IS_POSTGRES:
        raise RuntimeError("Migration runner requires a PostgreSQL DATABASE_URL; use init_database for explicit SQLite local testing.")
    migration_dir = Path(__file__).resolve().parents[2] / "database" / "migrations"
    with engine.begin() as connection:
        for migration in sorted(migration_dir.glob("*.sql")):
            sql = migration.read_text(encoding="utf-8")
            for statement in sql.split(";"):
                if statement.strip():
                    connection.exec_driver_sql(statement)
            print(f"applied {migration.name}")
    ensure_products(PRODUCTS)
    print(f"seeded {len(PRODUCTS)} ChaiCart products")


if __name__ == "__main__":
    apply_migrations()
