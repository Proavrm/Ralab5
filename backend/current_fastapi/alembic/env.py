"""Alembic RaLab5. PostgreSQL uniquement."""
from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool, text

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

database_url = os.environ.get("RALAB_DATABASE_URL", "").strip()
if not database_url:
    raise RuntimeError(
        "RALAB_DATABASE_URL est obligatoire pour Alembic. "
        "Indiquez l'URL PostgreSQL de la base déjà en service."
    )
if database_url.startswith("sqlite"):
    raise RuntimeError(
        "Alembic exige une URL PostgreSQL. RALAB_DATABASE_URL ne doit pas commencer par sqlite."
    )
config.set_main_option("sqlalchemy.url", database_url)

target_metadata = None
SCHEMAS = ("core", "qsse", "security", "reference")


def _ensure_schemas(connection) -> None:
    for schema in SCHEMAS:
        connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
    connection.commit()


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, include_schemas=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(config.get_section(config.config_ini_section, {}), prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        _ensure_schemas(connection)
        context.configure(connection=connection, target_metadata=target_metadata, include_schemas=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
