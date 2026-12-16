from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from typing import Annotated
from fastapi import Depends

from app.config import settings

engine = create_engine(settings.database_url)

SessionLocal = sessionmaker(expire_on_commit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session

SessionDep = Annotated[Session, Depends(get_session)]