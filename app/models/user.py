from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.db import Base

class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(20), unique=True, nullable=False)
    description = Column(String)

    users = relationship("User", back_populates="role")

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    username = Column(String(100), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    is_blocked = Column(Boolean, default=False, nullable=False)
    accepted_rules_at = Column(DateTime)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    last_activity = Column(DateTime)
    is_verified = Column(Boolean, default=False, nullable=False) # Статус подтверждения email
    verify_token = Column(String(255), nullable=True) # Токен для подтверждения
    token_version = Column(Integer, nullable=False, default=0)
    reset_token = Column(String(255), nullable=True)
    reset_token_expires = Column(DateTime, nullable=True)
    avatar_url = Column(String(500), nullable=True) # Ссылка на аватарку
    allergens = Column(String(255), nullable=True, default="") # Список аллергенов через запятую

    role = relationship("Role", back_populates="users")
