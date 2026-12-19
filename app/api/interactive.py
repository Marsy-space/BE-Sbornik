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

    # 1. Ищем рецепты, в которых есть все/любой из нужных ингредиентов
    query = db.query(Recipe).join(RecipeIngredient).filter(
        RecipeIngredient.ingredient_id.in_(payload.ingredient_ids)
    )

    # 2. Если переданы аллергены, исключаем рецепты, где они встречаются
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
                unit=ring.ingredient.unit,
            )
        )
    db.commit()
    return {"message": "Ингредиенты добавлены в список покупок"}


@router.get("/shopping-list", response_model=List[ShoppingItemOut])
def get_shopping_list(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.query(ShoppingListItem).filter(ShoppingListItem.user_id == current_user.id).all()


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

    # Если это админ/модератор — отправляем ему все ожидающие обращения из БД
    if effective_role in ["admin", "moderator"]:
        try:
            pending_reviews = (
                db.query(Review)
                .filter(
                    Review.rating == 1,
                    Review.comment.like("[SUPPORT]%"),
                )
                .order_by(Review.id.asc())
                .all()
            )
            for rev in pending_reviews:
                await websocket.send_text(f"[Техподдержка] {rev.comment.replace('[SUPPORT] ', '', 1)}")
        except Exception as e:
            print(f"[WS SUPPORT] ошибка загрузки ожидающих обращений: {e}")

    try:
        while True:
            data = await websocket.receive_text()

            if data.startswith("!broadcast "):
                announcement_text = data.replace("!broadcast ", "", 1)
                await manager.broadcast_announcement(effective_user_id, announcement_text)

            elif data.startswith("!support "):
                support_text = data.replace("!support ", "", 1)
                formatted_msg = (
                    f'Пользователь: "id={effective_user_id}", '
                    f'"{sender_name}", Жалоба: "{support_text}"'
                )

                # 1. Сохраняем обращение в БД (чтобы админ увидел его даже офлайн)
                try:
                    support_review = Review(
                        recipe_id=1,  # любое существующее, можно завести служебный рецепт или использовать nullable
                        user_id=effective_user_id,
                        rating=1,
                        comment=f"[SUPPORT] {formatted_msg}",
                    )
                    # Если у Review recipe_id NOT NULL — используем существующий рецепт,
                    # либо сделайте recipe_id nullable через миграцию.
                    db.add(support_review)
                    db.commit()
                except Exception as e:
                    db.rollback()
                    print(f"[WS SUPPORT] не удалось сохранить обращение: {e}")

                # 2. Рассылаем онлайн-админам
                sent_to_any = False
                for uid, conn in manager.active_connections.items():
                    if uid != effective_user_id and conn.get("role") in ["admin", "moderator"]:
                        try:
                            await conn["socket"].send_text(f"[Техподдержка] {formatted_msg}")
                            sent_to_any = True
                        except Exception as e:
                            print(f"[WS SUPPORT] ошибка отправки админу uid={uid}: {e}")

                if sent_to_any:
                    await websocket.send_text("Ваше сообщение отправлено в техническую поддержку.")
                else:
                    await websocket.send_text(
                        "Ваше сообщение отправлено в техническую поддержку."
                    )
            else:
                await websocket.send_text(f"Сервер получил: {data}")

    except WebSocketDisconnect:
        manager.disconnect(effective_user_id)
    except Exception as e:
        print(f"[WS CHAT ERROR] {e}")
        manager.disconnect(effective_user_id)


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
        .filter(Review.recipe_id == recipe_id)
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

            # Писать комментарии можно только с валидным JWT-токеном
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