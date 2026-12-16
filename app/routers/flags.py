from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.db import SessionDep
from app.models import Flag
from app.schemas import FlagCreate, FlagRead

router = APIRouter(prefix="/flags", tags=["flags"])


@router.post("", response_model=FlagRead, status_code=201)
def create_flag(data: FlagCreate, session: SessionDep) -> Flag:
    existing_flag = session.scalar(select(Flag).where(Flag.key == data.key))
    if existing_flag is not None:
        raise HTTPException(status_code=409, detail=f"Flag '{data.key}' already exists")
    flag = Flag(**data.model_dump())
    session.add(flag)
    session.commit()
    session.refresh(flag)
    return flag