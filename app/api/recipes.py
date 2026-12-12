from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import event, func
from sqlalchemy.orm import Session

from app.core.security import get_current_user, get_current_user_optional
from app.crud import recipe as crud_recipe
from app.db import engine, get_db
from app.models.recipe import Favorite, Recipe
from app.models.user import User
from app.recipe_data import STATIC_RECIPES
from app.schemas.recipe import RecipeCreate, RecipeOut, RecipeUpdate

RECIPE_NOT_FOUND = "Рецепт не найден"

router = APIRouter(prefix="/recipes", tags=["recipes"])


@event.listens_for(engine, "connect")
def _register_sqlite_functions(dbapi_conn, _record):
    if engine.dialect.name == "sqlite":
        dbapi_conn.create_function(
            "py_lower", 1, lambda v: v.lower() if isinstance(v, str) else v
        )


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
    exclude_allergens: Optional[List[str]] = Query(None),
    sort: str = "popular",
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    recipes = crud_recipe.list_recipes(
        db=db,
        skip=offset,
        limit=limit,
        category_ids=category_id,
        min_cooking_time=min_cooking_time,
        max_cooking_time=max_cooking_time,
        search=search,
        exclude_allergens=exclude_allergens,
        sort=sort,
    )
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