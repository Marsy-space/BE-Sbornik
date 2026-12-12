from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import event, func
from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, HTTPException, status, Security, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session, joinedload
from typing import List, Optional
from sqlalchemy import event, func

from app.core.security import get_current_user, get_current_user_optional
from app.crud import recipe as crud_recipe
from app.db import engine, get_db
from app.models.recipe import Favorite, Recipe
from app.models.user import User
from app.recipe_data import STATIC_RECIPES
from app.schemas.recipe import RecipeCreate, RecipeOut, RecipeUpdate

RECIPE_NOT_FOUND = "Рецепт не найден"

router = APIRouter(prefix="/recipes", tags=["recipes"])


# SQLite сравнивает регистр только у латиницы: ilike("бор") не найдёт "Борщ".
@event.listens_for(engine, "connect")
def _register_sqlite_functions(dbapi_conn, _record):
    if engine.dialect.name == "sqlite":
        dbapi_conn.create_function(
            "py_lower", 1, lambda v: v.lower() if isinstance(v, str) else v
        )


ALLERGEN_KEYWORDS = {
    "gluten":  ["мук", "пшениц", "хлеб", "манк", "макарон", "паста", "овсян", "ржан", "ячмен", "булгур", "кускус"],
    "lactose": ["молок", "сливк", "сливочн", "сметан", "сыр", "творог", "кефир", "йогурт", "ряженк"],
    "nuts":    ["орех", "миндал", "фундук", "арахис", "кешью", "фисташк", "пекан"],
    "eggs":    ["яйц", "яичн"],
}


def _allergen_ingredient_ids(db: Session, allergens: List[str], exclude_flagged: bool = False) -> List[int]:
    keywords = [k for a in allergens for k in ALLERGEN_KEYWORDS.get(a, [])]
    if not keywords and not exclude_flagged:
        return []
    return [
        ing.id for ing in db.query(Ingredient).all()
        if (exclude_flagged and ing.is_allergen)
        or (keywords and any(k in ing.name.lower() for k in keywords))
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
    author_id: Optional[int] = None,
    min_cooking_time: Optional[int] = None,
    max_cooking_time: Optional[int] = None,
    search: Optional[str] = None,
    exclude_allergens: Optional[List[str]] = Query(None),  # gluten, lactose, nuts, eggs
    exclude_is_allergen: bool = False,
    sort: str = "popular",  # popular | time | new
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    query = db.query(Recipe).options(
        joinedload(Recipe.author),
        joinedload(Recipe.category),
    )

    # Приватные рецепты показываем только если автор запрашивает свои рецепты
    if author_id is not None:
        query = query.filter(Recipe.author_id == author_id)
        if not current_user or current_user.id != author_id:
            query = query.filter(Recipe.is_private == False)  # noqa: E712
    else:
        query = query.filter(Recipe.is_private == False)  # noqa: E712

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
    if exclude_allergens or exclude_is_allergen:
        bad_ids = _allergen_ingredient_ids(db, exclude_allergens or [], exclude_flagged=exclude_is_allergen)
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


@router.get("/{recipe_id}", response_model=RecipeOut)
def get_recipe(
    recipe_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    recipe = crud_recipe.get_recipe(db, recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)

    user_id = current_user.id if current_user else None
    role_id = current_user.role_id if current_user else None
    if not crud_recipe.can_view_recipe(db, recipe, user_id=user_id, role_id=role_id):
        raise HTTPException(status_code=403, detail="Это приватный рецепт")

    _mark_favorites(db, [recipe], current_user)
    return recipe


@router.post("/", response_model=RecipeOut, status_code=status.HTTP_201_CREATED)
def create_recipe(
    data: RecipeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return crud_recipe.create_recipe(db, data, author_id=current_user.id)



@router.post("/{recipe_id}/copy", response_model=RecipeOut, status_code=status.HTTP_201_CREATED)
def copy_recipe_to_my_recipes(
    recipe_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Сохранить копию любого доступного рецепта в свои приватные рецепты"""
    original = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not original:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    if original.is_private and original.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Нельзя добавить чужой приватный рецепт")

    copied = Recipe(
        title=original.title,
        description=original.description,
        cooking_time=original.cooking_time,
        servings=original.servings,
        calories=original.calories,
        category_id=original.category_id,
        image_url=original.image_url,
        author_id=current_user.id,
        is_private=True,
    )
    db.add(copied)
    db.flush()

    for ring in original.ingredients:
        db.add(RecipeIngredient(
            recipe_id=copied.id,
            ingredient_id=ring.ingredient_id,
            amount=ring.amount,
        ))

    for st in original.steps:
        db.add(Step(
            recipe_id=copied.id,
            step_number=st.step_number,
            description=st.description,
            image_url=st.image_url,
        ))

    db.commit()
    db.refresh(copied)
    return copied


@router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipe(
    recipe_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    recipe = crud_recipe.get_recipe(db, recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    if recipe.author_id != current_user.id and current_user.role_id != 3:
        raise HTTPException(status_code=403, detail="Недостаточно прав для удаления этого рецепта")

    crud_recipe.delete_recipe(db, recipe_id, actor_id=current_user.id, actor_role_id=current_user.role_id)



@router.put("/{recipe_id}", response_model=RecipeOut)
def update_recipe(
    recipe_id: int,
    data: RecipeUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    recipe = crud_recipe.get_recipe(db, recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    if recipe.author_id != current_user.id and current_user.role_id != 3:
        raise HTTPException(status_code=403, detail="Вы не можете редактировать чужой рецепт")

    updated = crud_recipe.update_recipe(
        db,
        recipe_id,
        data,
        actor_id=current_user.id,
        actor_role_id=current_user.role_id,
    )
    
    return updated



@router.get("/{recipe_id}/details")
def get_recipe_details(recipe_id: int):
    recipe = STATIC_RECIPES.get(recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    return recipe