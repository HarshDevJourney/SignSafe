from abc import ABC, abstractmethod
from typing import Generic, Optional, TypeVar

from sqlalchemy.orm import Session

T = TypeVar("T")


class BaseRepository(ABC, Generic[T]):
    """Abstraction: says WHAT a repository does. Subclasses say which model."""

    def __init__(self, session: Session) -> None:
        self.session = session

    @property
    @abstractmethod
    def model(self) -> type[T]: ...

    def add(self, entity: T) -> T:
        self.session.add(entity)
        self.session.flush()
        return entity

    def get(self, entity_id) -> Optional[T]:
        return self.session.get(self.model, entity_id)

    def commit(self) -> None:
        self.session.commit()
