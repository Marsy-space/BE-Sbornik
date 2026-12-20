import uuid
import os
from datetime import datetime, timedelta, timezone
from app.models.recipe import Recipe, Favorite, Review, ShoppingListItem
from app.models.recipe_access import RecipeAccess
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from app.db import get_db
from app.schemas.user import UserCreate, UserLogin, UserOut, Token, UserPublicOut, EmailUpdate, ProfileUpdate, ForgotPasswordRequest, ResetPasswordRequest, ChangePasswordRequest
from app.crud import user as crud_user
from app.core.security import verify_password, create_access_token, get_current_user, hash_password
from app.core.email import send_verification_email, send_password_reset_email
from app.models.user import User
from app.core.files import delete_upload_if_unused
from typing import Annotated

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(data: UserCreate, db: Session = Depends(get_db)):
    if crud_user.get_user_by_email(db, data.email):
        raise HTTPException(status_code=400, detail="Пользователь с таким email уже существует")
    if not data.accepted_rules:
        raise HTTPException(status_code=400, detail="Необходимо принять условия сервиса")
    return crud_user.create_user(db, data)

@router.post("/login", response_model=Token)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = crud_user.get_user_by_email(db, form_data.username)
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Неверный email или пароль")
    if user.is_blocked:
        raise HTTPException(status_code=403, detail="Пользователь заблокирован")
    if not user.accepted_rules_at:
        raise HTTPException(status_code=403, detail="RULES_NOT_ACCEPTED")

    token = create_access_token({"sub": str(user.id), "tv": user.token_version})
    return {"access_token": token, "token_type": "bearer"}

@router.post("/accept-rules", response_model=Token)
def accept_rules(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = crud_user.get_user_by_email(db, form_data.username)
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Неверный email или пароль")
    if user.is_blocked:
        raise HTTPException(status_code=403, detail="Пользователь заблокирован")

    user.accepted_rules_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    token = create_access_token({"sub": str(user.id), "tv": user.token_version})
    return {"access_token": token, "token_type": "bearer"}

@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user

@router.get("/verify-email")
def verify_email(token: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.verify_token == token).first()
    if not user:
        raise HTTPException(status_code=400, detail="Неверный или устаревший токен")
    
    user.is_verified = True
    user.verify_token = None # Удаляем токен после использования
    db.commit()
    return {"message": "Email успешно подтвержден!"}

@router.patch("/me", response_model=UserOut)
def update_profile(
    data: ProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if data.username is not None:
        current_user.username = data.username.strip()
    if data.allergens is not None:
        current_user.allergens = ",".join(
            a.strip() for a in data.allergens if a and a.strip()
        )
    db.commit()
    db.refresh(current_user)
    return current_user

@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id
    avatar_url = current_user.avatar_url

    user_recipes = db.query(Recipe).filter(Recipe.author_id == user_id).all()
    image_urls = {r.image_url for r in user_recipes if r.image_url}
    for r in user_recipes:
        for st in r.steps:
            if st.image_url:
                image_urls.add(st.image_url)

    db.query(RecipeAccess).filter(RecipeAccess.user_id == user_id).delete(synchronize_session=False)
    db.query(Favorite).filter(Favorite.user_id == user_id).delete(synchronize_session=False)
    db.query(Review).filter(Review.user_id == user_id).delete(synchronize_session=False)
    db.query(ShoppingListItem).filter(ShoppingListItem.user_id == user_id).delete(synchronize_session=False)

    for r in user_recipes:
        db.delete(r)

    db.flush()
    crud_user.delete_user(db, user_id)

    for url in image_urls | ({avatar_url} if avatar_url else set()):
        delete_upload_if_unused(db, url)

@router.patch("/me/email")
def update_email(data: EmailUpdate, db: Session = Depends(get_db), current_user: Annotated[User, Depends(get_current_user)] = None):
    if crud_user.get_user_by_email(db, data.new_email):
        raise HTTPException(status_code=400, detail="Email уже занят")
    
    current_user.email = data.new_email
    current_user.is_verified = False
    current_user.verify_token = uuid.uuid4().hex
    db.commit()
    
    send_verification_email(data.new_email, current_user.verify_token)
    return {"message": "Email обновлен. Подтвердите новый адрес."}

@router.post("/me/avatar")
def upload_avatar(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(get_current_user)] = None
):
    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    content_type_map = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }
    file_extension = os.path.splitext(file.filename or "")[1].lower()
    if not file_extension and file.content_type:
        file_extension = content_type_map.get(file.content_type.lower(), "")

    if file_extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail="Разрешены только форматы JPG, PNG и WebP"
        )

    file_name = f"avatar_{current_user.id}_{uuid.uuid4().hex}{file_extension}"
    file_path = os.path.join("static/uploads", file_name)
    
    os.makedirs("static/uploads", exist_ok=True)
    
    MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 МБ
    content = file.file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="Размер файла не должен превышать 5 МБ")

    with open(file_path, "wb") as buffer:
        buffer.write(content)

    old_avatar_url = current_user.avatar_url

    with open(file_path, "wb") as buffer:
        buffer.write(content)
    
    current_user.avatar_url = f"/static/uploads/{file_name}"
    db.commit()

    if old_avatar_url and old_avatar_url != current_user.avatar_url:
        delete_upload_if_unused(db, old_avatar_url)
    
    return {"avatar_url": current_user.avatar_url}

@router.get("/users/{user_id}/public", response_model=UserPublicOut)
def get_public_user_profile(user_id: int, db: Session = Depends(get_db)):
    user = crud_user.get_user(db, user_id)
    if not user or user.is_blocked:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    return user

@router.post("/forgot-password")
def forgot_password(data: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = crud_user.get_user_by_email(db, data.email)

    if user:
        user.reset_token = uuid.uuid4().hex
        user.reset_token_expires = datetime.now(timezone.utc) + timedelta(minutes=15)
        db.commit()

        try:
            send_password_reset_email(user.email, user.reset_token)
        except Exception as e:
            print(f"[EMAIL] Ошибка отправки письма для сброса: {e}")

    # Всегда отвечаем одинаково — защита от перебора email
    return {"message": "Если email зарегистрирован, письмо отправлено."}


@router.post("/reset-password")
def reset_password(data: ResetPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.reset_token == data.token).first()

    if not user or not user.reset_token_expires:
        raise HTTPException(status_code=400, detail="Неверный или устаревший токен")

    expires = user.reset_token_expires
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)

    if expires < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Срок действия токена истёк")

    user.password_hash = hash_password(data.new_password)
    user.reset_token = None
    user.reset_token_expires = None
    user.token_version = (user.token_version or 0) + 1
    db.commit()

    return {"message": "Пароль успешно изменён"}

@router.post("/change-password")
def change_password(
    data: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not verify_password(data.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Неверный текущий пароль")

    if data.current_password == data.new_password:
        raise HTTPException(status_code=400, detail="Новый пароль должен отличаться от текущего")

    current_user.password_hash = hash_password(data.new_password)
    current_user.token_version = (current_user.token_version or 0) + 1
    db.commit()

    # возвращаем новый токен, чтобы пользователь остался в системе
    token = create_access_token({
        "sub": str(current_user.id),
        "tv": current_user.token_version,
    })
    return {
        "message": "Пароль успешно изменён",
        "access_token": token,
        "token_type": "bearer",
    }