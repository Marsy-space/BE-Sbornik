from fastapi import APIRouter, Depends, HTTPException, status, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import List, Optional

from app.db import get_db
from app.models.recipe import Recipe, RecipeIngredient, Step, Category, Favorite
from app.schemas.recipe import RecipeCreate, RecipeOut, RecipeUpdate
from app.core.security import get_current_user
from app.models.user import User
from app.recipe_data import STATIC_RECIPES

RECIPE_NOT_FOUND = "Рецепт не найден"

router = APIRouter(prefix="/recipes", tags=["recipes"])

@router.get("/", response_model=List[RecipeOut])
def get_recipes(
    limit: int = 10,
    offset: int = 0,
    category_id: Optional[int] = None,
    max_cooking_time: Optional[int] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(Recipe)
    if category_id:
        query = query.filter(Recipe.category_id == category_id)
    if max_cooking_time:
        query = query.filter(Recipe.cooking_time <= max_cooking_time)
    if search:
        query = query.filter(Recipe.title.ilike(f"%{search}%"))
    
    return query.offset(offset).limit(limit).all()

optional_oauth2_scheme = HTTPBearer(auto_error=False)

@router.get("/{recipe_id}", response_model=RecipeOut)
def get_recipe(
    recipe_id: int,
    db: Session = Depends(get_db),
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