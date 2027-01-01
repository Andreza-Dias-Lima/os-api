from datetime import UTC, datetime

from src.database.session import SessionLocal
from src.repositories.idempotency_repository import IdempotencyRepository


BATCH_SIZE = 1000


def limpar_chaves_idempotencia_expiradas() -> int:
    now = datetime.now(UTC).replace(tzinfo=None)
    total_removed = 0

    while True:
        with SessionLocal() as db:
            removed = IdempotencyRepository(db).remover_expiradas(
                now,
                BATCH_SIZE
            )
            db.commit()

        total_removed += removed
        if removed < BATCH_SIZE:
            return total_removed


if __name__ == "__main__":
    print(
        "Chaves de idempotência expiradas removidas: "
        f"{limpar_chaves_idempotencia_expiradas()}"
    )
