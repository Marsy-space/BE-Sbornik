from datetime import datetime
from typing import List, Optional
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.logging import get_logger
from app.core.files import delete_upload_if_unused
from app.models.recipe import Favorite, Ingredient, Recipe, RecipeIngredient, Step, RecipeVersion
from app.models.recipe_access import RecipeAccess
from app.models.user import User
from app.schemas.recipe import RecipeCreate, RecipeUpdate

logger = get_logger()

ALLERGEN_KEYWORDS = {
    "gluten": ["мук", "пшениц", "хлеб", "манк", "макарон", "паста", "овсян", "ржан", "ячмен", "булгур", "кускус"],
    "lactose": ["молок", "сливк", "сливочн", "сметан", "сыр", "творог", "кефир", "йогурт", "ряженк"],
    "nuts": ["орех", "миндал", "фундук", "арахис", "кешью", "фисташк", "пекан"],
    "eggs": ["яйц", "яичн", "яйцо"],
}


def _text_contains(db: Session, column, needle: str):
    if db.get_bind().dialect.name == "sqlite":
        return func.py_lower(column).like(f"%{needle}%")
    return column.ilike(f"%{needle}%")


def get_allergen_ingredient_ids(
    db: Session,
    allergens: List[str],
    exclude_flagged: bool = False,
) -> List[int]:
    keywords = [k for a in allergens for k in ALLERGEN_KEYWORDS.get(a, [])]
    if not keywords and not exclude_flagged:
        return []
    return [
        ing.id
        for ing in db.query(Ingredient).all()
        if (exclude_flagged and ing.is_allergen)
        or (keywords and any(k in ing.name.lower() for k in keywords))
    ]


def _sync_ingredients(db: Session, recipe_id: int, ingredients_data) -> None:
    db.query(RecipeIngredient).filter(RecipeIngredient.recipe_id == recipe_id).delete()
    db.flush()
    added_ids = set()
    for ing in ingredients_data:
        ing_id = ing.ingredient_id if hasattr(ing, "ingredient_id") else ing["ingredient_id"]
        amount = (ing.amount if hasattr(ing, "amount") else ing.get("amount")) or 0.0
        amount_text = ing.amount_text if hasattr(ing, "amount_text") else ing.get("amount_text")
        if ing_id not in added_ids:
            db.add(RecipeIngredient(
                recipe_id=recipe_id,
                ingredient_id=ing_id,
                amount=amount,
                amount_text=amount_text,
            ))
            added_ids.add(ing_id)


def _sync_steps(db: Session, recipe_id: int, steps_data) -> None:
    db.query(Step).filter(Step.recipe_id == recipe_id).delete()
    for st in steps_data:
        step_number = st.step_number if hasattr(st, "step_number") else st["step_number"]
        description = st.description if hasattr(st, "description") else st["description"]
        image_url = st.image_url if hasattr(st, "image_url") else st.get("image_url")
        db.add(
            Step(
                recipe_id=recipe_id,
                step_number=step_number,
                description=description,
                image_url=image_url,
            )
        )


def create_recipe(db: Session, data: RecipeCreate, author_id: int) -> Recipe:
    payload = data.model_dump() if hasattr(data, "model_dump") else data.dict()
    payload.pop("save_private_copy", None)
    ingredients_data = payload.pop("ingredients", [])
    steps_data = payload.pop("steps", [])

    recipe = Recipe(**payload, author_id=author_id)
    db.add(recipe)
    db.flush()

    if ingredients_data:
        _sync_ingredients(db, recipe.id, ingredients_data)
    if steps_data:
        _sync_steps(db, recipe.id, steps_data)

    db.flush()
    db.refresh(recipe)
    save_recipe_version(db, recipe, changed_by=author_id, comment="Создание рецепта")
    db.commit()
    db.refresh(recipe)
    logger.info(f"Создан рецепт id={recipe.id} автором id={author_id}")
    return recipe


def get_recipe(db: Session, recipe_id: int) -> Recipe | None:
    return (
        db.query(Recipe)
        .options(
            joinedload(Recipe.author),
            joinedload(Recipe.category),
            joinedload(Recipe.ingredients).joinedload(RecipeIngredient.ingredient),
            joinedload(Recipe.steps),
        )
        .filter(Recipe.id == recipe_id)
        .first()
    )


def list_recipes(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    category_ids: Optional[List[int]] = None,
    author_id: Optional[int] = None,
    author_name: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    min_cooking_time: Optional[int] = None,
    max_cooking_time: Optional[int] = None,
    search: Optional[str] = None,
    exclude_allergens: Optional[List[str]] = None,
    exclude_is_allergen: bool = False,
    sort: str = "popular",
    current_user_id: Optional[int] = None,
) -> list[Recipe]:
    query = db.query(Recipe).options(
        joinedload(Recipe.author),
        joinedload(Recipe.category),
    )

    if author_id is not None:
        query = query.filter(Recipe.author_id == author_id)
        if not current_user_id or current_user_id != author_id:
            query = query.filter(Recipe.is_private == False)  # noqa: E712
    else:
        query = query.filter(Recipe.is_private == False)  # noqa: E712

    if author_name and author_name.strip():
        needle_author = author_name.strip().lower()
        query = query.join(Recipe.author).filter(_text_contains(db, User.username, needle_author))

    if date_from is not None:
        query = query.filter(Recipe.created_at >= date_from)
    if date_to is not None:
        query = query.filter(Recipe.created_at <= date_to)

    if category_ids:
        query = query.filter(Recipe.category_id.in_(category_ids))
    if min_cooking_time is not None:
        query = query.filter(Recipe.cooking_time >= min_cooking_time)
    if max_cooking_time is not None:
        query = query.filter(Recipe.cooking_time <= max_cooking_time)

    if search:
        search_clean = search.strip()
        search_lower = search_clean.lower()
        if search_lower:
            search_conditions = [
                _text_contains(db, Recipe.title, search_lower),
                _text_contains(db, Recipe.description, search_lower),
                Recipe.ingredients.any(
                    RecipeIngredient.ingredient.has(_text_contains(db, Ingredient.name, search_lower))
                ),
                Recipe.steps.any(_text_contains(db, Step.description, search_lower)),
            ]

            # Если введено чистое число (например "30") — ищем по времени приготовления (и калориям)
            if search_clean.isdigit():
                num_val = int(search_clean)
                search_conditions.append(Recipe.cooking_time == num_val)
                search_conditions.append(Recipe.calories == num_val)
            else:
                # Поддержка запросов вида "30 мин", "30 минут" и "250 ккал", "250 кал"
                import re

                m_time = re.fullmatch(r"(\d+)\s*(мин|минуты|минут)", search_lower)
                if m_time:
                    search_conditions.append(Recipe.cooking_time == int(m_time.group(1)))

                m_cal = re.fullmatch(r"(\d+)\s*(ккал|кал|калории|калорий)", search_lower)
                if m_cal:
                    search_conditions.append(Recipe.calories == int(m_cal.group(1)))

            query = query.filter(or_(*search_conditions))
            
    if exclude_allergens or exclude_is_allergen:
        bad_ids = get_allergen_ingredient_ids(
            db,
            exclude_allergens or [],
            exclude_flagged=exclude_is_allergen,
        )
        if bad_ids:
            query = query.filter(~Recipe.ingredients.any(RecipeIngredient.ingredient_id.in_(bad_ids)))

    if sort == "time":
        query = query.order_by(Recipe.cooking_time.asc(), Recipe.id.desc())
    elif sort in ("new", "date_desc"):
        query = query.order_by(Recipe.created_at.desc(), Recipe.id.desc())
    elif sort == "date_asc":
        query = query.order_by(Recipe.created_at.asc(), Recipe.id.asc())
    elif sort == "title":
        query = query.order_by(Recipe.title.asc(), Recipe.id.desc())
    else:
        fav_count = (
            db.query(Favorite.recipe_id.label("recipe_id"), func.count().label("cnt"))
            .group_by(Favorite.recipe_id)
            .subquery()
        )
        query = (
            query.outerjoin(fav_count, fav_count.c.recipe_id == Recipe.id)
            .order_by(func.coalesce(fav_count.c.cnt, 0).desc(), Recipe.id.desc())
        )

    return query.distinct().offset(skip).limit(limit).all()


def update_recipe(db, recipe_id, data, actor_id, actor_role_id=2):
    recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not recipe:
        return None
    if recipe.author_id != actor_id and actor_role_id != 3:
        return None

    db.refresh(recipe)

    old_image_url = recipe.image_url
    old_step_images = {st.image_url for st in recipe.steps if st.image_url}

    update_data = data.model_dump(exclude_unset=True) if hasattr(data, "model_dump") else data.dict(exclude_unset=True)
    steps_data = update_data.pop("steps", None)
    ingredients_data = update_data.pop("ingredients", None)

    for field, value in update_data.items():
        setattr(recipe, field, value)

    if ingredients_data is not None:
        _sync_ingredients(db, recipe.id, ingredients_data)
    if steps_data is not None:
        _sync_steps(db, recipe.id, steps_data)

    db.flush()
    db.refresh(recipe)
    save_recipe_version(db, recipe, changed_by=actor_id, comment="Редактирование рецепта")
    db.commit()

    # удаление неиспользуемых файлов
    new_step_images = {st.image_url for st in db.query(Step).filter(Step.recipe_id == recipe.id).all() if st.image_url}
    candidates = ({old_image_url} if old_image_url else set()) | (old_step_images - new_step_images)
    for url in candidates:
        if url and url != recipe.image_url:
            delete_upload_if_unused(db, url)

    logger.info(f"Обновлён рецепт id={recipe_id} пользователем id={actor_id}")
    return get_recipe(db, recipe_id)


def delete_recipe(
    db: Session,
    recipe_id: int,
    actor_id: int,
    actor_role_id: int = 2,
) -> bool:
    recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not recipe:
        return False
    if recipe.author_id != actor_id and actor_role_id != 3:
        return False

    image_urls = set()
    if recipe.image_url:
        image_urls.add(recipe.image_url)
    for st in recipe.steps:
        if st.image_url:
            image_urls.add(st.image_url)

    db.delete(recipe)
    db.commit()

    # удаляем файлы, если на них больше никто не ссылается
    for url in image_urls:
        delete_upload_if_unused(db, url)

    logger.info(f"Удалён рецепт id={recipe_id} пользователем id={actor_id}")
    return True


def set_privacy(db: Session, recipe_id: int, author_id: int, is_private: bool) -> Recipe | None:
    recipe = (
        db.query(Recipe)
        .filter(Recipe.id == recipe_id, Recipe.author_id == author_id)
        .first()
    )
    if not recipe:
        return None
    recipe.is_private = is_private
    db.commit()
    db.refresh(recipe)
    logger.info(f"Рецепт id={recipe_id} теперь {'приватный' if is_private else 'публичный'}")
    return recipe


def can_view_recipe(db: Session, recipe: Recipe, user_id: int | None, role_id: int | None = None) -> bool:
    """Проверяет, может ли пользователь видеть рецепт."""
    if not recipe.is_private:
        return True
    if user_id is None:
        return False
    if role_id == 3 or recipe.author_id == user_id:
        return True
    access = (
        db.query(RecipeAccess)
        .filter(RecipeAccess.recipe_id == recipe.id, RecipeAccess.user_id == user_id)
        .first()
    )
    return access is not None


def _serialize_recipe(recipe: Recipe) -> dict:
    return {
        "title": recipe.title,
        "description": recipe.description,
        "cooking_time": recipe.cooking_time,
        "servings": recipe.servings,
        "calories": recipe.calories,
        "category_id": recipe.category_id,
        "image_url": recipe.image_url,
        "is_private": recipe.is_private,
        "ingredients": [
            {
                "ingredient_id": ri.ingredient_id,
                "amount": ri.amount,
                "amount_text": ri.amount_text,
            }
            for ri in recipe.ingredients
        ],
        "steps": [
            {
                "step_number": st.step_number,
                "description": st.description,
                "image_url": st.image_url,
            }
            for st in sorted(recipe.steps, key=lambda s: s.step_number)
        ],
    }


def save_recipe_version(
    db: Session,
    recipe: Recipe,
    changed_by: Optional[int] = None,
    comment: Optional[str] = None,
) -> RecipeVersion:
    """Сохраняет текущее состояние рецепта как новую версию."""
    last = (
        db.query(func.max(RecipeVersion.version_number))
        .filter(RecipeVersion.recipe_id == recipe.id)
        .scalar()
    )
    next_number = (last or 0) + 1

    version = RecipeVersion(
        recipe_id=recipe.id,
        version_number=next_number,
        snapshot=_serialize_recipe(recipe),
        changed_by=changed_by,
        comment=comment,
    )
    db.add(version)
    return version


def restore_recipe_version(
    db: Session,
    recipe_id: int,
    version_id: int,
    actor_id: int,
    actor_role_id: int = 2,
) -> Recipe | None:
    recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not recipe:
        return None
    if recipe.author_id != actor_id and actor_role_id != 3:
        return None

    version = (
        db.query(RecipeVersion)
        .filter(RecipeVersion.id == version_id, RecipeVersion.recipe_id == recipe_id)
        .first()
    )
    if not version:
        return None

    snap = version.snapshot

    recipe.title = snap.get("title", recipe.title)
    recipe.description = snap.get("description")
    recipe.cooking_time = snap.get("cooking_time", recipe.cooking_time)
    recipe.servings = snap.get("servings", recipe.servings)
    recipe.calories = snap.get("calories")
    recipe.category_id = snap.get("category_id")
    recipe.image_url = snap.get("image_url")
    recipe.is_private = snap.get("is_private", recipe.is_private)

    _sync_ingredients(db, recipe.id, snap.get("ingredients", []))
    _sync_steps(db, recipe.id, snap.get("steps", []))

    db.flush()
    db.refresh(recipe)
    save_recipe_version(
        db, recipe, changed_by=actor_id,
        comment=f"Восстановление версии #{version.version_number}",
    )
    db.commit()
    db.refresh(recipe)
    logger.info(f"Рецепт id={recipe_id} восстановлен из версии {version_id} пользователем id={actor_id}")
    return get_recipe(db, recipe_id)


def copy_recipe_from_version(
    db: Session,
    recipe_id: int,
    version_id: int,
    actor_id: int,
) -> Recipe | None:
    """Создаёт приватную копию рецепта на основе снимка конкретной версии."""
    version = (
        db.query(RecipeVersion)
        .filter(RecipeVersion.id == version_id, RecipeVersion.recipe_id == recipe_id)
        .first()
    )
    if not version:
        return None

    snap = version.snapshot

    copied = Recipe(
        title=snap.get("title") or "Без названия",
        description=snap.get("description"),
        cooking_time=snap.get("cooking_time") or 1,
        servings=snap.get("servings") or 1,
        calories=snap.get("calories"),
        category_id=snap.get("category_id"),
        image_url=snap.get("image_url"),
        author_id=actor_id,
        is_private=True,
    )
    db.add(copied)
    db.flush()

    _sync_ingredients(db, copied.id, snap.get("ingredients", []))
    _sync_steps(db, copied.id, snap.get("steps", []))

    db.flush()
    db.refresh(copied)
    save_recipe_version(
        db, copied, changed_by=actor_id,
        comment=f"Копия из версии #{version.version_number}",
    )
    db.commit()
    db.refresh(copied)
    logger.info(
        f"Создана копия рецепта id={copied.id} из версии {version_id} "
        f"рецепта id={recipe_id} пользователем id={actor_id}"
    )
    return copied
