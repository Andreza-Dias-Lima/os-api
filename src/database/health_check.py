from sqlalchemy import Engine, text


class SQLAlchemyDatabaseHealthCheck:
    def __init__(self, engine: Engine):
        self.engine = engine

    def check(self) -> int | None:
        with self.engine.connect() as connection:
            return connection.execute(text("SELECT 1")).scalar()
