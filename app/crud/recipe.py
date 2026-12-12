from typing import List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models.recipe import Favorite, Ingredient, Recipe, RecipeIngredient, Step
from app.models.recipe_access import RecipeAccess
from app.schemas.recipe import RecipeCreate, RecipeUpdate
from sqlalchemy.orm import joinedload

logger = get_logger()

ALLERGEN_KEYWORDS = {
    "gluten": ["мук", "пшениц", "хлеб", "манк", "макарон", "паста", "овсян", "ржан", "ячмен", "булгур", "кускус"],
    "lactose": ["молок", "сливк", "сливочн", "сметан", "сыр", "творог", "кефир", "йогурт", "ряженк"],
    "nuts": ["орех", "миндал", "фундук", "арахис", "кешью", "фисташк", "пекан"],
    "eggs": ["яйц", "яичн"],
}


def get_allergen_ingredient_ids(db: Session, allergens: List[str]) -> List[int]:
    keywords = [k for a in allergens for k in ALLERGEN_KEYWORDS.get(a, [])]
    if not keywords:
        return []
    return [
        ing.id
        for ing in db.query(Ingredient).all()
        if any(k in ing.name.lower() for k in keywords)
    ]


def _sync_ingredients(db: Session, recipe_id: int, ingredients_data) -> None:
    db.query(RecipeIngredient).filter(RecipeIngredient.recipe_id == recipe_id).delete()
    db.flush()
    added_ids = set()
    for ing in ingredients_data:
        ing_id = ing.ingredient_id if hasattr(ing, "ingredient_id") else ing["ingredient_id"]
        amount = ing.amount if hasattr(ing, "amount") else ing["amount"]
        if ing_id not in added_ids:
            db.add(RecipeIngredient(recipe_id=recipe_id, ingredient_id=ing_id, amount=amount))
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
    ingredients_data = payload.pop("ingredients", [])
    steps_data = payload.pop("steps", [])

    recipe = Recipe(**payload, author_id=author_id)
    db.add(recipe)
    db.flush()

    if ingredients_data:
        _sync_ingredients(db, recipe.id, ingredients_data)
    if steps_data:
        _sync_steps(db, recipe.id, steps_data)

    db.commit()
    db.refresh(recipe)
    logger.info(f"Создан рецепт id={recipe.id} автором id={author_id}")
    return recipe


def get_recipe(db: Session, recipe_id: int) -> Recipe | None:
    return (
        db.query(Recipe)
        .options(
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
    min_cooking_time: Optional[int] = None,
    max_cooking_time: Optional[int] = None,
    search: Optional[str] = None,
    exclude_allergens: Optional[List[str]] = None,
    sort: str = "popular",
) -> list[Recipe]:
    query = db.query(Recipe).filter(Recipe.is_private == False)  # noqa: E712

    if category_ids:
        query = query.filter(Recipe.category_id.in_(category_ids))
    if min_cooking_time is not None:
        query = query.filter(Recipe.cooking_time >= min_cooking_time)
    if max_cooking_time is not None:
        query = query.filter(Recipe.cooking_time <= max_cooking_time)
    if search:
        search_lower = search.strip().lower()
        if search_lower:
            if db.get_bind().dialect.name == "sqlite":
                query = query.filter(func.py_lower(Recipe.title).like(f"%{search_lower}%"))
            else:
                query = query.filter(Recipe.title.ilike(f"%{search_lower}%"))
    if exclude_allergens:
        bad_ids = get_allergen_ingredient_ids(db, exclude_allergens)
        if bad_ids:
            query = query.filter(~Recipe.ingredients.any(RecipeIngredient.ingredient_id.in_(bad_ids)))

    if sort == "time":
        query = query.order_by(Recipe.cooking_time.asc(), Recipe.id.desc())
    elif sort == "new":
        query = query.order_by(Recipe.created_at.desc(), Recipe.id.desc())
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

    return query.offset(skip).limit(limit).all()


def update_recipe(
    db: Session,
    recipe_id: int,
    data: RecipeUpdate,
    actor_id: int,
    actor_role_id: int = 2,
) -> Recipe | None:
    recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not recipe:
        return None
    if recipe.author_id != actor_id and actor_role_id != 3:
        return None

    update_data = data.model_dump(exclude_unset=True) if hasattr(data, "model_dump") else data.dict(exclude_unset=True)
    steps_data = update_data.pop("steps", None)
    ingredients_data = update_data.pop("ingredients", None)

    for field, value in update_data.items():
        setattr(recipe, field, value)

    if ingredients_data is not None:
        _sync_ingredients(db, recipe.id, ingredients_data)
    if steps_data is not None:
        _sync_steps(db, recipe.id, steps_data)

    db.commit()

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

    db.delete(recipe)
    db.commit()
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