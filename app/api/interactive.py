from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import func, text
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from app.core.security import get_current_user, get_current_user_optional
from app.core.websocket_manager import manager
from app.db import get_db
from app.models.recipe import Favorite, Recipe, RecipeIngredient, Review, ShoppingListItem
from app.models.user import User
from app.schemas.recipe import (
    RecipeOut,
    ReviewCreate,
    ReviewOut,
    SearchByIngredientsRequest,
    ShoppingItemOut,
)
from app.crud import recipe as crud_recipe

router = APIRouter(tags=["interactive"])


@router.post("/recipes/{recipe_id}/favorite", status_code=status.HTTP_201_CREATED)
def add_favorite(
    recipe_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fav = (
        db.query(Favorite)
        .filter(Favorite.user_id == current_user.id, Favorite.recipe_id == recipe_id)
        .first()
    )
    if fav:
        return {"message": "Рецепт уже в избранном"}
    db.add(Favorite(user_id=current_user.id, recipe_id=recipe_id))
    db.commit()
    return {"message": "Рецепт добавлен в избранное"}


@router.delete("/recipes/{recipe_id}/favorite")
def remove_favorite(
    recipe_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fav = (
        db.query(Favorite)
        .filter(Favorite.user_id == current_user.id, Favorite.recipe_id == recipe_id)
        .first()
    )
    if not fav:
        raise HTTPException(status_code=404, detail="Рецепт не найден в избранном")
    db.delete(fav)
    db.commit()
    return {"message": "Удалено из избранного"}


@router.post("/recipes/{recipe_id}/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
def add_review(
    recipe_id: int,
    data: ReviewCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail="Рецепт не найден")
    if recipe.is_private:
        raise HTTPException(status_code=403, detail="Комментарии отключены для приватных рецептов")

    review = Review(recipe_id=recipe_id, user_id=current_user.id, rating=data.rating, comment=data.comment)
    db.add(review)
    db.commit()
    db.refresh(review)
    return review


# --- Поиск по ингредиентам ("Что приготовить") ---
@router.post("/recipes/search-by-ingredients", response_model=List[RecipeOut])
def search_by_ingredients(
    payload: SearchByIngredientsRequest,
    match_all: bool = Query(False, description="True — должны присутствовать все ингредиенты, False — хотя бы один"),
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user_optional),
):
    unique_ids = list(dict.fromkeys(payload.ingredient_ids))
    if not unique_ids:
        return []

    query = db.query(Recipe).join(RecipeIngredient).filter(
        RecipeIngredient.ingredient_id.in_(payload.ingredient_ids)
    )

    if payload.exclude_ingredient_ids:
        excluded_recipes_subquery = db.query(RecipeIngredient.recipe_id).filter(
            RecipeIngredient.ingredient_id.in_(payload.exclude_ingredient_ids)
        )
        query = query.filter(Recipe.id.notin_(excluded_recipes_subquery))

    query = query.group_by(Recipe.id)
    if match_all:
        query = query.having(func.count(func.distinct(RecipeIngredient.ingredient_id)) == len(unique_ids))

    return query.all()


# --- Список покупок ---
@router.post("/shopping-list/add-recipe/{recipe_id}")
def add_recipe_to_shopping_list(
    recipe_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail="Рецепт не найден")

    for ring in recipe.ingredients:
        db.add(
            ShoppingListItem(
            user_id=current_user.id,
            ingredient_name=ring.ingredient.name,
            amount=ring.amount,
            amount_text=ring.amount_text,
            unit=ring.ingredient.unit,
            )
        )
    db.commit()
    return {"message": "Ингредиенты добавлены в список покупок"}


@router.get("/shopping-list", response_model=List[ShoppingItemOut])
def get_shopping_list(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.query(ShoppingListItem).filter(ShoppingListItem.user_id == current_user.id).all()


def _get_support_storage_ids(db: Session, fallback_user_id: int) -> tuple[Optional[int], Optional[int]]:
    """Возвращает существующие (recipe_id, user_id) для записи служебных сообщений поддержки в Review"""
    recipe = db.query(Recipe).order_by(Recipe.id.asc()).first()
    user = db.query(User).filter(User.id == fallback_user_id).first()
    if not user:
        user = db.query(User).order_by(User.id.asc()).first()
    if not user:
        return None, None
    if not recipe:
        recipe = Recipe(
            id=1,
            title="Классические пышные сырники",
            cooking_time=30,
            servings=2,
            author_id=user.id,
        )
        db.add(recipe)
        db.commit()
        db.refresh(recipe)
    return recipe.id, user.id


@router.websocket("/ws/chat/{user_id}")
async def websocket_chat_endpoint(
    websocket: WebSocket,
    user_id: int,
    role: str = Query("user", description="Роль: user, moderator, admin"),
    token: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    auth_user = get_current_user_optional(token=token, db=db) if token else None

    if auth_user:
        effective_user_id = auth_user.id
        effective_role = "admin" if auth_user.role_id == 3 else "user"
        sender_name = auth_user.username or f"Пользователь #{auth_user.id}"
    else:
        effective_user_id = user_id
        effective_role = "user"
        sender_name = "Гость"

    await manager.connect(websocket, effective_user_id, effective_role)

    # 1. Если зашёл админ/модератор — доставляем ему ожидающие обращения
    if effective_role in ["admin", "moderator"]:
        try:
            pending_reviews = (
                db.query(Review)
                .filter(
                    Review.rating == 1,
                    Review.comment.like("[SUPPORT] %"),
                )
                .order_by(Review.id.asc())
                .all()
            )
            if pending_reviews:
                for rev in pending_reviews:
                    text_body = rev.comment.replace("[SUPPORT] ", "", 1)
                    await websocket.send_text(f"[Техподдержка] {text_body}")
                    rev.comment = f"[SUPPORT_SENT] {text_body}"
                db.commit()
        except Exception as e:
            db.rollback()
            print(f"[WS SUPPORT] ошибка загрузки ожидающих обращений: {e}")

    # 2. Если зашёл пользователь — доставляем ответы поддержки, отправленные ему пока он был офлайн
    try:
        reply_prefix = f"[REPLY_TO:{effective_user_id}] "
        pending_replies = (
            db.query(Review)
            .filter(
                Review.rating == 1,
                Review.comment.like(f"{reply_prefix}%"),
            )
            .order_by(Review.id.asc())
            .all()
        )
        if pending_replies:
            for rep in pending_replies:
                reply_body = rep.comment.replace(reply_prefix, "", 1)
                await websocket.send_text(f"[Ответ поддержки] {reply_body}")
                rep.comment = f"[REPLY_SENT:{effective_user_id}] {reply_body}"
            db.commit()
    except Exception as e:
        db.rollback()
        print(f"[WS REPLY] ошибка загрузки офлайн-ответов: {e}")

    # 3. Доставляем пропущенные групповые рассылки, пока пользователь был офлайн
    try:
        broadcast_prefix = f"[BROADCAST_TO:{effective_user_id}] "
        pending_broadcasts = (
            db.query(Review)
            .filter(
                Review.rating == 1,
                Review.comment.like(f"{broadcast_prefix}%"),
            )
            .order_by(Review.id.asc())
            .all()
        )
        if pending_broadcasts:
            for br in pending_broadcasts:
                br_body = br.comment.replace(broadcast_prefix, "", 1)
                await websocket.send_text(f"[РАССЫЛКА ОТ АДМИНА]: {br_body}")
                br.comment = f"[BROADCAST_SENT:{effective_user_id}] {br_body}"
            db.commit()
    except Exception as e:
        db.rollback()
        print(f"[WS BROADCAST] ошибка загрузки офлайн-рассылок: {e}")

    try:
        while True:
            data = await websocket.receive_text()

            if data.startswith("!broadcast "):
                if effective_role not in ["admin", "moderator"]:
                    continue

                announcement_text = data.replace("!broadcast ", "", 1).strip()
                if not announcement_text:
                    continue

                # 1. Отправляем всем, кто сейчас онлайн
                delivered_uids = set()
                for uid, conn in list(manager.active_connections.items()):
                    try:
                        await conn["socket"].send_text(f"[РАССЫЛКА ОТ АДМИНА]: {announcement_text}")
                        delivered_uids.add(uid)
                    except Exception as e:
                        print(f"[WS BROADCAST] ошибка отправки uid={uid}: {e}")

                # 2. Всем зарегистрированным пользователям, которые сейчас офлайн, сохраняем в БД
                try:
                    rec_id, uid_for_db = _get_support_storage_ids(db, effective_user_id)
                    if rec_id and uid_for_db:
                        all_users = db.query(User).filter(User.is_blocked == False).all()  # noqa: E712
                        for u in all_users:
                            if u.id == effective_user_id or u.id in delivered_uids:
                                continue
                            db.add(
                                Review(
                                    recipe_id=rec_id,
                                    user_id=uid_for_db,
                                    rating=1,
                                    comment=f"[BROADCAST_TO:{u.id}] {announcement_text}",
                                )
                            )
                        db.commit()
                except Exception as e:
                    db.rollback()
                    print(f"[WS BROADCAST] ошибка сохранения офлайн-рассылки: {e}")

            elif data.startswith("!reply "):
                if effective_role not in ["admin", "moderator"]:
                    continue

                rest = data.replace("!reply ", "", 1).strip()
                parts = rest.split(" ", 1)
                if len(parts) < 2 or not parts[0].isdigit():
                    await websocket.send_text("Неверный формат ответа. Используйте: !reply <id> <текст>")
                    continue

                target_uid = int(parts[0])
                reply_text = parts[1].strip()
                if not reply_text:
                    continue

                sent_to_user = False
                target_conn = manager.active_connections.get(target_uid)
                if target_conn:
                    try:
                        await target_conn["socket"].send_text(f"[Ответ поддержки] {reply_text}")
                        sent_to_user = True
                    except Exception as e:
                        print(f"[WS REPLY] ошибка отправки пользователю uid={target_uid}: {e}")

                prefix = f"[REPLY_SENT:{target_uid}]" if sent_to_user else f"[REPLY_TO:{target_uid}]"
                try:
                    rec_id, uid_for_db = _get_support_storage_ids(db, effective_user_id)
                    if rec_id and uid_for_db:
                        db.add(
                            Review(
                                recipe_id=rec_id,
                                user_id=uid_for_db,
                                rating=1,
                                comment=f"{prefix} {reply_text}",
                            )
                        )
                        db.commit()
                except Exception as e:
                    db.rollback()
                    print(f"[WS REPLY] не удалось сохранить ответ: {e}")

            elif data.startswith("!support "):
                support_text = data.replace("!support ", "", 1)
                formatted_msg = (
                    f'Пользователь: "id={effective_user_id}", '
                    f'"{sender_name}", Жалоба: "{support_text}"'
                )

                sent_to_any = False
                for uid, conn in list(manager.active_connections.items()):
                    if uid != effective_user_id and conn.get("role") in ["admin", "moderator"]:
                        try:
                            await conn["socket"].send_text(f"[Техподдержка] {formatted_msg}")
                            sent_to_any = True
                        except Exception as e:
                            print(f"[WS SUPPORT] ошибка отправки админу uid={uid}: {e}")

                prefix = "[SUPPORT_SENT]" if sent_to_any else "[SUPPORT]"
                try:
                    rec_id, uid_for_db = _get_support_storage_ids(db, effective_user_id)
                    if rec_id and uid_for_db:
                        db.add(
                            Review(
                                recipe_id=rec_id,
                                user_id=uid_for_db,
                                rating=1,
                                comment=f"{prefix} {formatted_msg}",
                            )
                        )
                        db.commit()
                except Exception as e:
                    db.rollback()
                    print(f"[WS SUPPORT] не удалось сохранить обращение: {e}")

                await websocket.send_text("Ваше сообщение отправлено в техническую поддержку.")
            else:
                await websocket.send_text(f"Сервер получил: {data}")

    except WebSocketDisconnect:
        manager.disconnect(effective_user_id, websocket)
    except Exception as e:
        print(f"[WS CHAT ERROR] {e}")
        manager.disconnect(effective_user_id, websocket)


STATIC_RECIPE_TITLES = {
    1: "Классические пышные сырники",
    2: "Сырники без глютена с черникой",
    3: "Запеченные сырники в духовке",
    4: "Запеченный лосось в травах",
    5: "Классический русский борщ",
    6: "Медовик по бабушкиному рецепту",
}


def _format_dt(dt):
    if not dt:
        return None
    return dt.isoformat() if dt.tzinfo else dt.isoformat() + "Z"


@router.get("/recipes/{recipe_id}/comments")
def get_recipe_comments(recipe_id: int, db: Session = Depends(get_db)):
    """Получить историю комментариев к рецепту (доступно всем)"""
    recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if recipe and recipe.is_private:
        return []

    reviews = (
        db.query(Review)
        .filter(
            Review.recipe_id == recipe_id,
            ~Review.comment.like("[SUPPORT%"),
            ~Review.comment.like("[REPLY_%"),
            ~Review.comment.like("[BROADCAST%"),
        )
        .order_by(Review.created_at.asc(), Review.id.asc())
        .all()
    )

    result = []
    for rev in reviews:
        if not rev.comment:
            continue
        user = rev.user
        result.append(
            {
                "id": rev.id,
                "recipe_id": rev.recipe_id,
                "user_id": rev.user_id,
                "username": user.username if user else f"Пользователь #{rev.user_id}",
                "avatar_url": user.avatar_url if user else None,
                "comment": rev.comment,
                "created_at": _format_dt(rev.created_at),
            }
        )
    return result


@router.websocket("/ws/recipe/{recipe_id}/chat/{user_id}")
async def recipe_chat_endpoint(
    websocket: WebSocket,
    recipe_id: int,
    user_id: int,
    token: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    WebSocket-комната для комментариев рецепта.
    Читать могут только те, у кого есть доступ к рецепту; писать — только авторизованные по JWT.
    """
    auth_user = get_current_user_optional(token=token, db=db) if token else None
    existing_recipe = crud_recipe.get_recipe(db, recipe_id)

    if existing_recipe:
        uid = auth_user.id if auth_user else None
        rid = auth_user.role_id if auth_user else None
        if not crud_recipe.can_view_recipe(db, existing_recipe, user_id=uid, role_id=rid) or existing_recipe.is_private:
            await websocket.close(code=1008)
            return

    await manager.connect_to_recipe(websocket, recipe_id)
    try:
        while True:
            data = await websocket.receive_text()
            text_msg = data.strip()
            if not text_msg:
                continue

            if not auth_user or auth_user.is_blocked:
                await websocket.send_text(
                    '{"type": "error", "detail": "Оставлять комментарии могут только зарегистрированные пользователи."}'
                )
                continue

            recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
            if recipe and recipe.is_private:
                await websocket.send_text(
                    '{"type": "error", "detail": "Комментарии отключены для приватных рецептов."}'
                )
                continue

            if not recipe:
                recipe = Recipe(
                    id=recipe_id,
                    title=STATIC_RECIPE_TITLES.get(recipe_id, f"Рецепт #{recipe_id}"),
                    cooking_time=30,
                    servings=2,
                    author_id=auth_user.id,
                )
                db.add(recipe)
                db.commit()
                try:
                    db.execute(
                        text(
                            "SELECT setval(pg_get_serial_sequence('recipes', 'id'), COALESCE((SELECT MAX(id) FROM recipes), 1))"
                        )
                    )
                    db.commit()
                except Exception:
                    db.rollback()

            new_review = Review(
                recipe_id=recipe_id,
                user_id=auth_user.id,
                rating=5,
                comment=text_msg,
            )
            db.add(new_review)
            db.commit()
            db.refresh(new_review)

            await manager.broadcast_to_recipe(recipe_id, {
                "type": "comment",
                "id": new_review.id,
                "recipe_id": recipe_id,
                "user_id": auth_user.id,
                "username": auth_user.username,
                "avatar_url": auth_user.avatar_url,
                "comment": new_review.comment,
                "created_at": _format_dt(new_review.created_at),
            })

    except WebSocketDisconnect:
        manager.disconnect_from_recipe(recipe_id, websocket)
    except Exception as e:
        print(f"[WS ERROR] {e}")
        manager.disconnect_from_recipe(recipe_id, websocket)