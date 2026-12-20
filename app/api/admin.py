from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db import get_db
from app.models.recipe import Favorite, Recipe
from app.models.user import Role, User
from app.schemas.user import UserOut

router = APIRouter(prefix="/admin", tags=["admin"])


class RoleUpdateRequest(BaseModel):
    role_id: int = Field(..., ge=1, le=3, description="1 — Guest, 2 — User, 3 — Admin")


@router.get("/users", response_model=list[UserOut])
def get_all_users(db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    return db.query(User).all()


@router.patch("/users/{user_id}/block", response_model=UserOut)
def toggle_block_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Нельзя заблокировать самого себя")

    user.is_blocked = not user.is_blocked
    db.commit()
    db.refresh(user)
    return user


@router.patch("/users/{user_id}/role", response_model=UserOut)
def update_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if user.id == admin.id and payload.role_id != 3:
        raise HTTPException(status_code=400, detail="Нельзя снять роль администратора с самого себя")

    role = db.query(Role).filter(Role.id == payload.role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Указанная роль не найдена")

    user.role_id = payload.role_id
    db.commit()
    db.refresh(user)
    return user


@router.get("/stats")
def get_stats(db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    total_users = db.query(func.count(User.id)).scalar()
    public_recipes = db.query(func.count(Recipe.id)).filter(Recipe.is_private == False).scalar()  # noqa: E712
    private_recipes = db.query(func.count(Recipe.id)).filter(Recipe.is_private == True).scalar()   # noqa: E712
    total_favorites = db.query(func.count(Favorite.user_id)).scalar()

    return {
        "total_users": total_users,
        "total_recipes": public_recipes + private_recipes,
        "public_recipes": public_recipes,
        "private_recipes": private_recipes,
        "total_favorites": total_favorites,
    }