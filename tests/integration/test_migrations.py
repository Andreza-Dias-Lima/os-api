from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


def test_upgrade_head_creates_all_required_tables(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'migration-test.db').as_posix()}"
    alembic_config = Config("alembic.ini")
    alembic_config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(alembic_config, "head")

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
    finally:
        engine.dispose()
