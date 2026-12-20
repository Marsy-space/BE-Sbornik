from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, Float, Boolean, JSON
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.db import Base

FK_RECIPES_ID = "recipes.id"
FK_USERS_ID = "users.id"
CASCADE_ALL_DELETE = "all, delete-orphan"

class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(String(255), nullable=True)
    image_url = Column(String(500), nullable=True)
    recipes = relationship("Recipe", back_populates="category")

class Ingredient(Base):
    __tablename__ = "ingredients"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    unit = Column(String(20), nullable=False, default="гр")
    is_allergen = Column(Boolean, default=False, nullable=False)

class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"
    recipe_id = Column(Integer, ForeignKey(FK_RECIPES_ID, ondelete="CASCADE"), primary_key=True)
    ingredient_id = Column(Integer, ForeignKey("ingredients.id", ondelete="CASCADE"), primary_key=True)
    amount = Column(Float, nullable=False, default=0.0)
    amount_text = Column(String(100), nullable=True)
    ingredient = relationship("Ingredient")

class Step(Base):
    __tablename__ = "steps"
    id = Column(Integer, primary_key=True, index=True)
    recipe_id = Column(Integer, ForeignKey(FK_RECIPES_ID, ondelete="CASCADE"), nullable=False)
    step_number = Column(Integer, nullable=False)
    description = Column(Text, nullable=False)
    image_url = Column(String(500), nullable=True)
    recipe = relationship("Recipe", back_populates="steps")

class Recipe(Base):
    __tablename__ = "recipes"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    cooking_time = Column(Integer, nullable=False)
    servings = Column(Integer, default=1)
    calories = Column(Integer, nullable=True)
    author_id = Column(Integer, ForeignKey(FK_USERS_ID, ondelete="CASCADE"), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    image_url = Column(String(500), nullable=True)
    is_private = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    author = relationship("User")
    category = relationship("Category", back_populates="recipes")
    steps = relationship("Step", back_populates="recipe", cascade=CASCADE_ALL_DELETE, order_by="Step.step_number")
    ingredients = relationship("RecipeIngredient", cascade=CASCADE_ALL_DELETE)
    reviews = relationship("Review", back_populates="recipe", cascade=CASCADE_ALL_DELETE)
    access_list = relationship("RecipeAccess", back_populates="recipe", cascade=CASCADE_ALL_DELETE)
    favorites = relationship("Favorite", cascade=CASCADE_ALL_DELETE)
    versions = relationship("RecipeVersion", back_populates="recipe", cascade=CASCADE_ALL_DELETE, order_by="RecipeVersion.version_number")


class Favorite(Base):
    __tablename__ = "favorites"
    user_id = Column(Integer, ForeignKey(FK_USERS_ID, ondelete="CASCADE"), primary_key=True)
    recipe_id = Column(Integer, ForeignKey(FK_RECIPES_ID, ondelete="CASCADE"), primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Review(Base):
    __tablename__ = "reviews"
    id = Column(Integer, primary_key=True, index=True)
    recipe_id = Column(Integer, ForeignKey(FK_RECIPES_ID, ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey(FK_USERS_ID, ondelete="CASCADE"), nullable=False)
    rating = Column(Integer, nullable=False)
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    recipe = relationship("Recipe", back_populates="reviews")
    user = relationship("User")

class ShoppingListItem(Base):
    __tablename__ = "shopping_list"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey(FK_USERS_ID, ondelete="CASCADE"), nullable=False)
    ingredient_name = Column(String(100), nullable=False)
    amount = Column(Float, nullable=False, default=0.0)
    amount_text = Column(String(100), nullable=True)
    unit = Column(String(20), nullable=False)
    is_bought = Column(Boolean, default=False)


class RecipeVersion(Base):
    __tablename__ = "recipe_versions"

    id = Column(Integer, primary_key=True, index=True)
    recipe_id = Column(Integer, ForeignKey(FK_RECIPES_ID, ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    snapshot = Column(JSON, nullable=False)  # полный снимок рецепта
    changed_by = Column(Integer, ForeignKey(FK_USERS_ID, ondelete="SET NULL"), nullable=True)
    comment = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    recipe = relationship("Recipe", back_populates="versions")
    author = relationship("User")