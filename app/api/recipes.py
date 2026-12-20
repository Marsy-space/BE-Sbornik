from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status, Response
from sqlalchemy import event, func
from sqlalchemy.orm import Session, joinedload

from app.core.security import get_current_user, get_current_user_optional
from app.crud import recipe as crud_recipe, recipe_access as crud_access
from app.models.recipe_access import RecipeAccess
from app.db import engine, get_db
from app.models.recipe import Favorite, Recipe, RecipeIngredient, Step, RecipeVersion, Ingredient, Category
from app.models.user import User
from app.recipe_data import STATIC_RECIPES
from app.schemas.recipe import RecipeCreate, RecipeOut, RecipeUpdate, RecipeAccessGrantRequest, RecipeAccessOut, RecipeVersionOut, RecipeVersionDetailOut
from app.crud.recipe import save_recipe_version, restore_recipe_version, copy_recipe_from_version

RECIPE_NOT_FOUND = "Рецепт не найден"

router = APIRouter(prefix="/recipes", tags=["recipes"])


# SQLite сравнивает регистр только у латиницы: ilike("бор") не найдёт "Борщ".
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
    response: Response,
    limit: int = 10,
    offset: int = 0,
    category_id: Optional[List[int]] = Query(None),
    author_id: Optional[int] = None,
    author_name: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    min_cooking_time: Optional[int] = None,
    max_cooking_time: Optional[int] = None,
    search: Optional[str] = None,
    exclude_allergens: Optional[List[str]] = Query(None),
    exclude_is_allergen: bool = False,
    sort: str = "popular",
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    recipes = crud_recipe.list_recipes(
        db=db,
        skip=offset,
        limit=limit,
        category_ids=category_id,
        author_id=author_id,
        author_name=author_name,
        date_from=date_from,
        date_to=date_to,
        min_cooking_time=min_cooking_time,
        max_cooking_time=max_cooking_time,
        search=search,
        exclude_allergens=exclude_allergens,
        exclude_is_allergen=exclude_is_allergen,
        sort=sort,
        current_user_id=current_user.id if current_user else None,
    )

    # считаем общее количество с теми же фильтрами без пагинации
    all_recipes = crud_recipe.list_recipes(
        db=db,
        skip=0,
        limit=100000,
        category_ids=category_id,
        author_id=author_id,
        author_name=author_name,
        date_from=date_from,
        date_to=date_to,
        min_cooking_time=min_cooking_time,
        max_cooking_time=max_cooking_time,
        search=search,
        exclude_allergens=exclude_allergens,
        exclude_is_allergen=exclude_is_allergen,
        sort=sort,
        current_user_id=current_user.id if current_user else None,
    )
    response.headers["X-Total-Count"] = str(len(all_recipes))

    return _mark_favorites(db, recipes, current_user)

@router.get("/shared-with-me", response_model=List[RecipeOut])
def get_shared_with_me(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Приватные рецепты, к которым текущему пользователю открыли доступ по email"""
    recipes = (
        db.query(Recipe)
        .join(RecipeAccess, RecipeAccess.recipe_id == Recipe.id)
        .options(joinedload(Recipe.author), joinedload(Recipe.category))
        .filter(
            RecipeAccess.user_id == current_user.id,
            Recipe.is_private == True,  # noqa: E712
            Recipe.author_id != current_user.id,
        )
        .order_by(RecipeAccess.granted_at.desc())
        .all()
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
    created = crud_recipe.create_recipe(db, data, author_id=current_user.id)
    if not data.is_private and getattr(data, "save_private_copy", False):
        private_data = (
            data.model_copy(update={"is_private": True, "save_private_copy": False})
            if hasattr(data, "model_copy")
            else data.copy(update={"is_private": True, "save_private_copy": False})
        )
        crud_recipe.create_recipe(db, private_data, author_id=current_user.id)
    return created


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
            amount_text=ring.amount_text,
        ))

    for st in original.steps:
        db.add(Step(
            recipe_id=copied.id,
            step_number=st.step_number,
            description=st.description,
            image_url=st.image_url,
        ))

    db.flush()
    db.refresh(copied)
    save_recipe_version(db, copied, changed_by=current_user.id, comment="Копия рецепта")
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
    return recipe[cite: 14]

@router.get("/{recipe_id}/access", response_model=List[RecipeAccessOut])
def get_recipe_access_list(
    recipe_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    recipe = crud_recipe.get_recipe(db, recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    if recipe.author_id != current_user.id and current_user.role_id != 3:
        raise HTTPException(status_code=403, detail="Нет прав для просмотра списка доступа")

    rows = (
        db.query(RecipeAccess)
        .options(joinedload(RecipeAccess.user))
        .filter(RecipeAccess.recipe_id == recipe_id)
        .all()
    )
    return [
        RecipeAccessOut(
            user_id=row.user.id,
            email=row.user.email,
            username=row.user.username,
            avatar_url=row.user.avatar_url,
            granted_at=row.granted_at,
        )
        for row in rows
        if row.user
    ]


@router.post("/{recipe_id}/access")
def grant_recipe_access(
    recipe_id: int,
    payload: RecipeAccessGrantRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Открыть доступ к приватному рецепту одному пользователю или группе по списку email"""
    recipe = crud_recipe.get_recipe(db, recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    if recipe.author_id != current_user.id and current_user.role_id != 3:
        raise HTTPException(status_code=403, detail="Вы не можете управлять доступом к чужому рецепту")
    if not recipe.is_private:
        raise HTTPException(status_code=400, detail="Рецепт публичный — он уже доступен всем")

    granted = []
    not_found = []

    for raw_email in payload.emails:
        email_clean = raw_email.strip().lower()
        if not email_clean:
            continue
        target = db.query(User).filter(func.lower(User.email) == email_clean).first()
        if not target:
            not_found.append(raw_email.strip())
            continue
        if target.id == recipe.author_id:
            continue
        acc = crud_access.grant_access(db, recipe_id, recipe.author_id, target.id)
        if acc:
            granted.append(target.email)

    return {"granted": granted, "not_found": not_found}


@router.delete("/{recipe_id}/access/{target_user_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_recipe_access(
    recipe_id: int,
    target_user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    recipe = crud_recipe.get_recipe(db, recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    if recipe.author_id != current_user.id and current_user.role_id != 3:
        raise HTTPException(status_code=403, detail="Нет прав для изменения доступа")

    crud_access.revoke_access(db, recipe_id, recipe.author_id, target_user_id)


@router.get("/{recipe_id}/versions", response_model=List[RecipeVersionOut])
def get_recipe_versions(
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

    versions = (
        db.query(RecipeVersion)
        .options(joinedload(RecipeVersion.author))
        .filter(RecipeVersion.recipe_id == recipe_id)
        .order_by(RecipeVersion.version_number.desc())
        .all()
    )
    return [
        RecipeVersionOut(
            id=v.id,
            recipe_id=v.recipe_id,
            version_number=v.version_number,
            changed_by=v.changed_by,
            changed_by_username=v.author.username if v.author else None,
            comment=v.comment,
            created_at=v.created_at,
        )
        for v in versions
    ]


@router.get("/{recipe_id}/versions/{version_id}", response_model=RecipeVersionDetailOut)
def get_recipe_version(
    recipe_id: int,
    version_id: int,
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

    v = (
        db.query(RecipeVersion)
        .options(joinedload(RecipeVersion.author))
        .filter(RecipeVersion.id == version_id, RecipeVersion.recipe_id == recipe_id)
        .first()
    )
    if not v:
        raise HTTPException(status_code=404, detail="Версия не найдена")

    snapshot = dict(v.snapshot or {})
    ing_list = snapshot.get("ingredients", [])
    if ing_list:
        ids = [x.get("ingredient_id") for x in ing_list if x.get("ingredient_id")]
        ings = db.query(Ingredient).filter(Ingredient.id.in_(ids)).all() if ids else []
        ing_map = {ing.id: {"name": ing.name, "unit": ing.unit} for ing in ings}
        enriched = []
        for x in ing_list:
            info = ing_map.get(x.get("ingredient_id"), {})
            enriched.append({
                "ingredient_id": x.get("ingredient_id"),
                "name": info.get("name", f"Ингредиент #{x.get('ingredient_id')}"),
                "unit": info.get("unit", "гр"),
                "amount": x.get("amount"),
                "amount_text": x.get("amount_text"),
            })
        snapshot["ingredients"] = enriched
    cat_id = snapshot.get("category_id")
    if cat_id:
        cat = db.query(Category).filter(Category.id == cat_id).first()
        snapshot["category_name"] = cat.name if cat else None
    else:
        snapshot["category_name"] = None

    return RecipeVersionDetailOut(
        id=v.id,
        recipe_id=v.recipe_id,
        version_number=v.version_number,
        changed_by=v.changed_by,
        changed_by_username=v.author.username if v.author else None,
        comment=v.comment,
        created_at=v.created_at,
        snapshot=snapshot,
    )


@router.post("/{recipe_id}/versions/{version_id}/restore", response_model=RecipeOut)
def restore_recipe_version_endpoint(
    recipe_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    restored = restore_recipe_version(
        db, recipe_id, version_id,
        actor_id=current_user.id,
        actor_role_id=current_user.role_id,
    )
    if restored is None:
        raise HTTPException(status_code=403, detail="Нет прав или версия не найдена")
    return restored


@router.post("/{recipe_id}/versions/{version_id}/copy", response_model=RecipeOut, status_code=status.HTTP_201_CREATED)
def copy_recipe_version_to_my_recipes(
    recipe_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Сохранить выбранную версию рецепта в свои приватные рецепты."""
    recipe = crud_recipe.get_recipe(db, recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)

    if not crud_recipe.can_view_recipe(db, recipe, user_id=current_user.id, role_id=current_user.role_id):
        raise HTTPException(status_code=403, detail="Это приватный рецепт")

    copied = copy_recipe_from_version(db, recipe_id, version_id, actor_id=current_user.id)
    if copied is None:
        raise HTTPException(status_code=404, detail="Версия не найдена")
    return copied