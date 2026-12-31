from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from src.exceptions.concurrent_update import ConcurrentUpdateException
from src.exceptions.persistence import PersistenceError


class SQLAlchemyUnitOfWork:
    def __init__(self, db: Session):
        self.db = db

    def commit(self) -> None:
        try:
            self.db.commit()
        except IntegrityError as error:
            raise PersistenceError from error
        except StaleDataError as error:
            self.db.rollback()
            raise ConcurrentUpdateException from error

    def rollback(self) -> None:
        self.db.rollback()
