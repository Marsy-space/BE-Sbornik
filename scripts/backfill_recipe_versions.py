"""Запускать из корня проекта (где лежит app/) в активированном venv
Команда для запуска: python -m scripts.backfill_recipe_versions"""

from sqlalchemy import func
from app.db import SessionLocal
from app.models.recipe import Recipe, RecipeVersion
from app.crud.recipe import _serialize_recipe, get_recipe

def backfill():
    db = SessionLocal()
    try:
        recipes = db.query(Recipe).all()
        created = 0
        for recipe in recipes:
            recipe = get_recipe(db, recipe.id)
            has_v1 = (
                db.query(RecipeVersion.id)
                .filter(RecipeVersion.recipe_id == recipe.id, RecipeVersion.version_number == 1)
                .first()
            )
            if has_v1:
                continue
            # нет версии 1 — создаём из текущего состояния
            v = RecipeVersion(
                recipe_id=recipe.id,
                version_number=1,
                snapshot=_serialize_recipe(recipe),
                changed_by=recipe.author_id,
                comment="Начальное состояние (восстановлено)",
            )
            db.add(v)
            created += 1
        db.commit()
        print(f"Создано начальных версий: {created}")
    finally:
        db.close()

if __name__ == "__main__":
    backfill()