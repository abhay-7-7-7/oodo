from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ReportShare(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "report_shares"

    token: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    scope: Mapped[str] = mapped_column(String(60), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
