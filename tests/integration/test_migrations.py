from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def migration_config(database_url):
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def test_upgrade_head_creates_all_required_tables(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'migration-test.db').as_posix()}"
    command.upgrade(migration_config(database_url), "head")

    engine = create_engine(database_url)
    try:
        inspector = inspect(engine)
        expected_columns = {
            "ordens_servico": {
                "id",
                "solicitante_id",
                "descricao",
                "status",
                "criado_em",
                "version",
            },
            "idempotency_keys": {
                "id",
                "chave",
                "ordem_servico_id",
                "resposta",
                "criado_em",
            },
            "outbox_events": {
                "id",
                "event_type",
                "payload",
                "published",
                "created_at",
                "published_at",
            },
        }

        assert set(expected_columns).issubset(inspector.get_table_names())
        for table_name, columns in expected_columns.items():
            actual_columns = {
                column["name"] for column in inspector.get_columns(table_name)
            }
            assert columns.issubset(actual_columns)
        assert any(
            constraint["column_names"] == ["chave"]
            for constraint in inspector.get_unique_constraints(
                "idempotency_keys"
            )
        )
    finally:
        engine.dispose()


def test_upgrade_repairs_ordens_servico_missing_from_existing_database(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'repair-test.db').as_posix()}"
    config = migration_config(database_url)
    command.upgrade(config, "bf7e62150b16")

    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(text("DROP TABLE ordens_servico"))

        command.upgrade(config, "head")

        inspector = inspect(engine)
        assert "ordens_servico" in inspector.get_table_names()
        assert {
            "id",
            "solicitante_id",
            "descricao",
            "status",
            "criado_em",
            "version",
        }.issubset(
            {
                column["name"]
                for column in inspector.get_columns("ordens_servico")
            }
        )
    finally:
        engine.dispose()


def test_version_migration_initializes_existing_orders(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'version-test.db').as_posix()}"
    config = migration_config(database_url)
    command.upgrade(config, "d3a6c7e4f911")

    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO ordens_servico "
                    "(id, solicitante_id, descricao, status, criado_em) "
                    "VALUES ('legacy-id', '123', 'Descrição legada', "
                    "'CRIADA', CURRENT_TIMESTAMP)"
                )
            )

        command.upgrade(config, "head")

        with engine.connect() as connection:
            version = connection.execute(
                text(
                    "SELECT version FROM ordens_servico "
                    "WHERE id = 'legacy-id'"
                )
            ).scalar_one()
        assert version == 1
    finally:
        engine.dispose()
