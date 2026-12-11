from datetime import datetime

from rich.table import Column
from sqlalchemy import JSON, CheckConstraint, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

class Flag(Base):
    __tablename__ = "flags"
    __table_args__ = (
        CheckConstraint(
            "rollout_percentage BETWEEN 0 AND 100", name="ck_flags_rollout_percentage_"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(String(500))
    enabled: Mapped[bool] = mapped_column(default=False)
    rollout_percentage: Mapped[int] = mapped_column(default=100)
    rules: Mapped[list[dict]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )