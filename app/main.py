from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.db import Base, engine, SessionLocal
from app.models import User, Role, Recipe, RecipeAccess, Category, Ingredient, Favorite, Review
from app.core.logging import get_logger
from app.api import auth, recipes, favorites, admin, upload, interactive, dictionaries, logs, language
from sqlalchemy import text, inspect
import os

logger = get_logger()

Base.metadata.create_all(bind=engine)

inspector = inspect(engine)
with engine.begin() as conn:
    # Проверка users.allergens
    if inspector.has_table("users"):
        user_cols = {c["name"] for c in inspector.get_columns("users")}
        if "allergens" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN allergens VARCHAR(255) DEFAULT ''"))

    # Проверка ingredients.is_allergen
    if inspector.has_table("ingredients"):
        ing_cols = {c["name"] for c in inspector.get_columns("ingredients")}
        if "is_allergen" not in ing_cols:
            conn.execute(text("ALTER TABLE ingredients ADD COLUMN is_allergen BOOLEAN NOT NULL DEFAULT FALSE"))

    # Проверка categories.image_url (ДОБАВЛЕНО ИСПРАВЛЕНИЕ)
    if inspector.has_table("categories"):
        cat_cols = {c["name"] for c in inspector.get_columns("categories")}
        if "image_url" not in cat_cols:
            conn.execute(text("ALTER TABLE categories ADD COLUMN image_url VARCHAR(500)"))
    if inspector.has_table("recipe_ingredients"):
        ri_cols = {c["name"] for c in inspector.get_columns("recipe_ingredients")}
        if "amount_text" not in ri_cols:
            conn.execute(text("ALTER TABLE recipe_ingredients ADD COLUMN amount_text VARCHAR(100)"))

    if inspector.has_table("shopping_list"):
        sl_cols = {c["name"] for c in inspector.get_columns("shopping_list")}
        if "amount_text" not in sl_cols:
            conn.execute(text("ALTER TABLE shopping_list ADD COLUMN amount_text VARCHAR(100)"))
    if "reset_token" not in user_cols:
        conn.execute(text("ALTER TABLE users ADD COLUMN reset_token VARCHAR(255)"))
    if "reset_token_expires" not in user_cols:
        conn.execute(text("ALTER TABLE users ADD COLUMN reset_token_expires TIMESTAMP WITH TIME ZONE"))
    if "token_version" not in user_cols:
        conn.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"))


# 3. Заполнение базовых справочников
def seed_roles():
    db = SessionLocal()
    try:
        if db.query(Role).count() == 0:
            db.add_all([
                Role(id=1, name="Guest", description="Неавторизованный пользователь"),
                Role(id=2, name="User", description="Авторизованный пользователь"),
                Role(id=3, name="Admin", description="Администратор системы"),
            ])
            db.commit()
            logger.info("Роли добавлены в базу")
    finally:
        db.close()

seed_roles()

def seed_dictionaries():
    db = SessionLocal()
    try:
        # Проверка категорий
        if db.query(Category).count() == 0:
            db.add_all([
                Category(name="Завтраки", description="Быстрые и сытные блюда для начала дня"),
                Category(name="Супы", description="Первые блюда"),
                Category(name="Салаты", description="Холодные закуски"),
                Category(name="Десерты", description="Сладкое"),
            ])
        # Проверка ингредиентов
        if db.query(Ingredient).count() == 0:
            db.add_all([
                Ingredient(name="Картофель", unit="гр", is_allergen=False),
                Ingredient(name="Морковь", unit="гр", is_allergen=False),
                Ingredient(name="Соль", unit="гр", is_allergen=False),
                Ingredient(name="Свёкла", unit="гр", is_allergen=False),
                Ingredient(name="Мясо", unit="гр", is_allergen=False),
                Ingredient(name="Пшеничная мука", unit="гр", is_allergen=True),
                Ingredient(name="Молоко", unit="мл", is_allergen=True),
                Ingredient(name="Яйца", unit="шт", is_allergen=True),
                Ingredient(name="Грецкий орех", unit="гр", is_allergen=True),
            ])
        db.commit()
    finally:
        db.close()

seed_dictionaries()

# 4. Создание приложения и подключение роутеров
app = FastAPI(
    title="Сборник рецептов API",
    description="Backend-сервис для платформы рецептов",
    version="1.0.0",
)

cors_origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:8080,http://127.0.0.1:8080,http://localhost:5173,http://127.0.0.1:5173",
).split(",")
logger.info(f"CORS_ORIGINS from env: {cors_origins}")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in cors_origins if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count"],
)
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(auth.router)
app.include_router(recipes.router)
app.include_router(favorites.router)
app.include_router(admin.router)
app.include_router(upload.router)
app.include_router(interactive.router)
app.include_router(dictionaries.router)
app.include_router(logs.router)
app.include_router(language.router)


@app.get("/")
def root():
    return {"message": "Сборник рецептов API работает"}