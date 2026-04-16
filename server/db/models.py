import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, Text
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def _utcnow():
    return datetime.now(timezone.utc)


def _uuid():
    return str(uuid.uuid4())


class Analysis(Base):
    __tablename__ = "analyses"

    id = Column(Text, primary_key=True, default=_uuid)
    ticker = Column(Text, nullable=False, index=True)
    analysis_date = Column(Text, nullable=False)
    status = Column(Text, nullable=False, default="pending")
    decision = Column(Text, nullable=True)
    confidence = Column(Float, nullable=True)
    config_snapshot = Column(Text, nullable=False, default="{}")
    reports = Column(Text, nullable=False, default="{}")
    full_state = Column(Text, nullable=False, default="{}")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class Setting(Base):
    __tablename__ = "settings"

    key = Column(Text, primary_key=True)
    value = Column(Text, nullable=False, default="{}")
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class ApiKey(Base):
    __tablename__ = "api_keys"

    name = Column(Text, primary_key=True)
    encrypted_value = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
