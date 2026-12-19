"""
Скрипт-«сборщик мусора» для static/uploads.

Ищет файлы в static/uploads, на которые нет ссылок в БД
(users.avatar_url, recipes.image_url, steps.image_url, categories.image_url),
и удаляет их.

Запуск:
    python -m scripts.cleanup_uploads --dry-run  # только показать, что будет удалено
    python -m scripts.cleanup_uploads            # удалить
"""

import os
import sys
from sqlalchemy import or_

from app.db import SessionLocal
from app.models.user import User
from app.models.recipe import Recipe, Step, Category

UPLOAD_DIR = os.path.join("static", "uploads")


def get_used_filenames(db) -> set[str]:
    """Собирает все имена файлов, на которые есть ссылки в БД."""
    used = set()

    for url in db.query(User.avatar_url).filter(User.avatar_url.isnot(None)).all():
        if url[0] and url[0].startswith("/static/uploads/"):
            used.add(os.path.basename(url[0]))

    for url in db.query(Recipe.image_url).filter(Recipe.image_url.isnot(None)).all():
        if url[0] and url[0].startswith("/static/uploads/"):
            used.add(os.path.basename(url[0]))

    for url in db.query(Step.image_url).filter(Step.image_url.isnot(None)).all():
        if url[0] and url[0].startswith("/static/uploads/"):
            used.add(os.path.basename(url[0]))

    for url in db.query(Category.image_url).filter(Category.image_url.isnot(None)).all():
        if url[0] and url[0].startswith("/static/uploads/"):
            used.add(os.path.basename(url[0]))

    return used


def main():
    dry_run = "--dry-run" in sys.argv

    if not os.path.isdir(UPLOAD_DIR):
        print(f"Папка не найдена: {UPLOAD_DIR}")
        return

    db = SessionLocal()
    try:
        used = get_used_filenames(db)
        all_files = [
            f for f in os.listdir(UPLOAD_DIR)
            if os.path.isfile(os.path.join(UPLOAD_DIR, f))
        ]

        orphans = [f for f in all_files if f not in used]

        print(f"Всего файлов: {len(all_files)}")
        print(f"Используются в БД: {len(used)}")
        print(f"Сирот (не используются): {len(orphans)}")

        if dry_run:
            print("\nРежим --dry-run: файлы НЕ удаляются.")
            for f in orphans:
                print(f"  [сирота] {f}")
            return

        deleted = 0
        for f in orphans:
            path = os.path.join(UPLOAD_DIR, f)
            try:
                os.remove(path)
                deleted += 1
                print(f"  удалён: {f}")
            except OSError as e:
                print(f"  ошибка удаления {f}: {e}")

        print(f"\nУдалено файлов: {deleted}")
    finally:
        db.close()


if __name__ == "__main__":
    main()