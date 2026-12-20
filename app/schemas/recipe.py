from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
from app.schemas.user import UserOut

# Ingredient Schemas
class IngredientBase(BaseModel):
    name: str
    unit: str = "гр"

class IngredientCreate(IngredientBase):
    is_allergen: bool = False

class IngredientOut(IngredientBase):
    id: int
    is_allergen: bool
    class Config:
        from_attributes = True

class RecipeIngredientInput(BaseModel):
    ingredient_id: int
    amount: float = 0.0
    amount_text: Optional[str] = None

class RecipeIngredientOut(BaseModel):
    ingredient: IngredientOut
    amount: float = 0.0
    amount_text: Optional[str] = None
    class Config:
        from_attributes = True

# Step Schemas
class StepInput(BaseModel):
    step_number: int
    description: str
    image_url: Optional[str] = None

class StepOut(StepInput):
    id: int
    class Config:
        from_attributes = True

# Category Schemas
class CategoryOut(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    recipes_count: int = 0 
    class Config:
        from_attributes = True

# Recipe Schemas
class RecipeCreate(BaseModel):
    title: str
    description: Optional[str] = None
    cooking_time: int = Field(gt=0, description="Время приготовления в минутах")
    servings: int = Field(default=1, gt=0)
    calories: Optional[int] = None
    category_id: Optional[int] = None
    image_url: Optional[str] = None
    is_private: bool = False
    ingredients: List[RecipeIngredientInput] = []
    steps: List[StepInput] = []
    save_private_copy: bool = False

class RecipeUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    cooking_time: Optional[int] = Field(default=None, gt=0)
    servings: Optional[int] = Field(default=None, gt=0)
    calories: Optional[int] = None
    category_id: Optional[int] = None
    image_url: Optional[str] = None
    is_private: Optional[bool] = None
    ingredients: Optional[List[RecipeIngredientInput]] = None
    steps: Optional[List[StepInput]] = None

class RecipeOut(BaseModel):
    id: int
    title: str
    description: Optional[str]
    cooking_time: int
    servings: int
    calories: Optional[int]
    image_url: Optional[str]
    is_private: bool = False
    is_favorite: bool = False
    author_id: int
    author: Optional[UserOut] = None
    category: Optional[CategoryOut]
    ingredients: List[RecipeIngredientOut]
    steps: List[StepOut]
    created_at: datetime
    class Config:
        from_attributes = True

# Review Schemas
class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = None

class ReviewOut(BaseModel):
    id: int
    recipe_id: int
    user_id: int
    rating: int
    comment: Optional[str]
    created_at: datetime
    class Config:
        from_attributes = True

# Search Schemas
class SearchByIngredientsRequest(BaseModel):
    ingredient_ids: List[int]  # Ингредиенты, которые должны быть в рецепте
    exclude_ingredient_ids: List[int] = []  # Ингредиенты, которых быть НЕ должно (аллергены)

# Shopping List Schemas
class ShoppingItemOut(BaseModel):
    id: int
    ingredient_name: str
    amount: float = 0.0
    amount_text: Optional[str] = None
    unit: str
    is_bought: bool
    class Config:
        from_attributes = True


class RecipeAccessGrantRequest(BaseModel):
    emails: List[str]


class RecipeAccessOut(BaseModel):
    user_id: int
    email: str
    username: str
    avatar_url: Optional[str] = None
    granted_at: datetime

    class Config:
        from_attributes = True


class RecipeVersionOut(BaseModel):
    id: int
    recipe_id: int
    version_number: int
    changed_by: Optional[int] = None
    changed_by_username: Optional[str] = None
    comment: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class RecipeVersionDetailOut(RecipeVersionOut):
    snapshot: dict