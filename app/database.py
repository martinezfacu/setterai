"""
Capa de persistencia: historial de conversaciones por usuario de Instagram.
"""
from __future__ import annotations

from datetime import datetime
from typing import List

from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    instagram_user_id = Column(String(100), nullable=False, index=True)
    role = Column(String(20), nullable=False)   # "user" | "assistant"
    content = Column(Text, nullable=False)
    message_id = Column(String(200), unique=True, nullable=True)  # mid de Instagram
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


def create_tables() -> None:
    Base.metadata.create_all(bind=engine)


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ─── helpers síncronos usados directamente desde el webhook ──────────────────

def save_message(
    instagram_user_id: str,
    role: str,
    content: str,
    message_id: str | None = None,
) -> None:
    """Persiste un mensaje. Si message_id ya existe lo ignora (idempotente)."""
    db = SessionLocal()
    try:
        if message_id:
            existing = db.query(Message).filter_by(message_id=message_id).first()
            if existing:
                return
        msg = Message(
            instagram_user_id=instagram_user_id,
            role=role,
            content=content,
            message_id=message_id,
        )
        db.add(msg)
        db.commit()
    finally:
        db.close()


def get_conversation_history(
    instagram_user_id: str,
    limit: int | None = None,
) -> List[dict]:
    """Devuelve los últimos `limit` mensajes ordenados del más antiguo al más nuevo."""
    if limit is None:
        limit = settings.max_history_messages

    db = SessionLocal()
    try:
        rows = (
            db.query(Message)
            .filter_by(instagram_user_id=instagram_user_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
            .all()
        )
        # Invertir para orden cronológico
        rows = list(reversed(rows))
        return [{"role": r.role, "content": r.content} for r in rows]
    finally:
        db.close()
