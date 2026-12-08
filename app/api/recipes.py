from fastapi import APIRouter, Depends, HTTPException, status, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import List, Optional

from app.db import get_db, engine
from app.models.recipe import Recipe, RecipeIngredient, Step, Category, Favorite, Ingredient
from app.schemas.recipe import RecipeCreate, RecipeOut, RecipeUpdate
from app.core.security import get_current_user, get_current_user_optional
from app.models.user import User
from app.recipe_data import STATIC_RECIPES

RECIPE_NOT_FOUND = "Рецепт не найден"

router = APIRouter(prefix="/recipes", tags=["recipes"])

# SQLite сравнивает регистр только у латиницы: ilike("бор") не найдёт "Борщ".
# Регистрируем свою функцию нижнего регистра, которая понимает кириллицу.
@event.listens_for(engine, "connect")
def _register_sqlite_functions(dbapi_conn, _record):
    if engine.dialect.name == "sqlite":
        dbapi_conn.create_function(
            "py_lower", 1, lambda v: v.lower() if isinstance(v, str) else v
        )

# Аллергены определяем по названию ингредиента (отдельной таблицы аллергенов в БД нет).
# Подстроки в нижнем регистре; список можно расширять.
ALLERGEN_KEYWORDS = {
    "gluten":  ["мук", "пшениц", "хлеб", "манк", "макарон", "паста", "овсян", "ржан", "ячмен", "булгур", "кускус"],
    "lactose": ["молок", "сливк", "сливочн", "сметан", "сыр", "творог", "кефир", "йогурт", "ряженк"],
    "nuts":    ["орех", "миндал", "фундук", "арахис", "кешью", "фисташк", "пекан"],
    "eggs":    ["яйц", "яичн"],
}

def _allergen_ingredient_ids(db: Session, allergens: List[str]) -> List[int]:
    keywords = [k for a in allergens for k in ALLERGEN_KEYWORDS.get(a, [])]
    if not keywords:
        return []
    # Сравнение в Python, чтобы регистр кириллицы работал в любой СУБД (в т.ч. SQLite)
    return [
        ing.id for ing in db.query(Ingredient).all()
        if any(k in ing.name.lower() for k in keywords)
    ]

def _mark_favorites(db: Session, recipes: List[Recipe], user: Optional[User]) -> List[Recipe]:
    fav_ids = set()
    if user and recipes:
        rows = db.query(Favorite.recipe_id).filter(
            Favorite.user_id == user.id,
            Favorite.recipe_id.in_([r.id for r in recipes]),
        ).all()
        fav_ids = {row[0] for row in rows}
    for r in recipes:
        r.is_favorite = r.id in fav_ids
    return recipes

@router.get("/", response_model=List[RecipeOut])
def get_recipes(
    limit: int = 10,
    offset: int = 0,
    category_id: Optional[List[int]] = Query(None),
    min_cooking_time: Optional[int] = None,
    max_cooking_time: Optional[int] = None,
    search: Optional[str] = None,
    exclude_allergens: Optional[List[str]] = Query(None),  # gluten, lactose, nuts, eggs
    sort: str = "popular",  # popular | time | new
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    # В публичный каталог попадают только неприватные рецепты
    query = db.query(Recipe).filter(Recipe.is_private == False)  # noqa: E712

    if category_id:
        query = query.filter(Recipe.category_id.in_(category_id))
    if min_cooking_time:
        query = query.filter(Recipe.cooking_time >= min_cooking_time)
    if max_cooking_time:
        query = query.filter(Recipe.cooking_time <= max_cooking_time)
    if search:
        if db.get_bind().dialect.name == "sqlite":
            query = query.filter(func.py_lower(Recipe.title).like(f"%{search.lower()}%"))
        else:
            query = query.filter(Recipe.title.ilike(f"%{search}%"))
    if exclude_allergens:
        bad_ids = _allergen_ingredient_ids(db, exclude_allergens)
        if bad_ids:
            query = query.filter(~Recipe.ingredients.any(RecipeIngredient.ingredient_id.in_(bad_ids)))

    if sort == "time":
        query = query.order_by(Recipe.cooking_time.asc(), Recipe.id.desc())
    elif sort == "new":
        query = query.order_by(Recipe.created_at.desc(), Recipe.id.desc())
    else:  # popular — по числу добавлений в избранное
        fav_count = (
            db.query(Favorite.recipe_id.label("recipe_id"), func.count().label("cnt"))
            .group_by(Favorite.recipe_id)
            .subquery()
        )
        query = (
            query.outerjoin(fav_count, fav_count.c.recipe_id == Recipe.id)
            .order_by(func.coalesce(fav_count.c.cnt, 0).desc(), Recipe.id.desc())
        )

    recipes = query.offset(offset).limit(limit).all()
    return _mark_favorites(db, recipes, current_user)

optional_oauth2_scheme = HTTPBearer(auto_error=False)

@router.get("/{recipe_id}", response_model=RecipeOut)
def get_recipe(
    recipe_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail="Рецепт не найден")

    if recipe.is_private:
        # Если рецепт приватный, пускаем только автора (или тех, кому разрешено)
        if not current_user or recipe.author_id != current_user.id:
            # Тут можно добавить проверку RecipeAccess, если будем делать "друзей"
            raise HTTPException(status_code=403, detail="Это приватный рецепт")

    _mark_favorites(db, [recipe], current_user)
    credentials: Optional[HTTPAuthorizationCredentials] = Security(optional_oauth2_scheme)
):
    recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    
    if recipe.is_private:
        if not credentials:
            raise HTTPException(status_code=403, detail="Это приватный рецепт. Войдите в систему.")
        
        try:
            current_user = get_current_user(credentials.credentials, db)
            if recipe.author_id != current_user.id:
                raise HTTPException(status_code=403, detail="Это приватный рецепт")
        except Exception:
            raise HTTPException(status_code=403, detail="Недействительный токен")
            
    return recipe

@router.post("/", response_model=RecipeOut, status_code=status.HTTP_201_CREATED)
def create_recipe(
    data: RecipeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    recipe = Recipe(
        title=data.title,
        description=data.description,
        cooking_time=data.cooking_time,
        servings=data.servings,
        calories=data.calories,
        category_id=data.category_id,
        image_url=data.image_url,
        author_id=current_user.id
    )
    db.add(recipe)
    db.flush()

    added_ingredients = set()
    for ing in data.ingredients:
        if ing.ingredient_id not in added_ingredients:
            db.add(RecipeIngredient(recipe_id=recipe.id, ingredient_id=ing.ingredient_id, amount=ing.amount))
            added_ingredients.add(ing.ingredient_id)

    for st in data.steps:
        db.add(Step(recipe_id=recipe.id, step_number=st.step_number, description=st.description, image_url=st.image_url))

    db.commit()
    db.refresh(recipe)
    return recipe

@router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipe(
    recipe_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    if recipe.author_id != current_user.id and current_user.role_id != 3:
        raise HTTPException(status_code=403, detail="Недостаточно прав для удаления этого рецепта")

    db.delete(recipe)
    db.commit()

@router.put("/{recipe_id}", response_model=RecipeOut)
def update_recipe(
    recipe_id: int,
    data: RecipeUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    if recipe.author_id != current_user.id and current_user.role_id != 3:
        raise HTTPException(status_code=403, detail="Вы не можете редактировать чужой рецепт")

    # Обновляем простые поля
    update_data = data.dict(exclude_unset=True)

    steps_data = update_data.pop("steps", None)
    ingredients_data = update_data.pop("ingredients", None)

    for key, value in update_data.items():
        setattr(recipe, key, value)

    # Обновляем шаги (если они переданы)
    if steps_data is not None:
        db.query(Step).filter(Step.recipe_id == recipe.id).delete()
        for st in steps_data:
            db.add(Step(
                recipe_id=recipe.id,
                step_number=st["step_number"],
                description=st["description"],
                image_url=st.get("image_url")
            ))

    # Обновляем ингредиенты (если они переданы)
    if ingredients_data is not None:
        db.query(RecipeIngredient).filter(RecipeIngredient.recipe_id == recipe.id).delete()

        added_ingredients = set()
        for ing in ingredients_data:
            if ing["ingredient_id"] not in added_ingredients:
                db.add(RecipeIngredient(
                    recipe_id=recipe.id,
                    ingredient_id=ing["ingredient_id"],
                    amount=ing["amount"]
                ))
                added_ingredients.add(ing["ingredient_id"])

    db.commit()
    db.refresh(recipe)
    return recipe

@router.get("/{recipe_id}/details")
def get_recipe_details(recipe_id: int):
    """Возвращает полную информацию о рецепте (шаги, ингредиенты) из статического словаря"""
    recipe = STATIC_RECIPES.get(recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    return recipe