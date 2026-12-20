import os
import json
from sqlalchemy import cast, String
from sqlalchemy.orm import Session
from app.models.user import User
from app.models.recipe import Recipe, Step, Category, RecipeVersion

UPLOAD_PREFIX = "/static/uploads/"


def _extract_filename(url: str | None) -> str | None:
    if not url or not isinstance(url, str):
        return None
    if not url.startswith(UPLOAD_PREFIX):
        return None
    filename = url[len(UPLOAD_PREFIX):]
    # защита от path traversal: имя не должно содержать слеши
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        return None
    return filename


def is_url_used(db: Session, url: str | None) -> bool:
    """Проверяет, ссылается ли кто-то ещё в БД на этот url."""
    if not url:
        return False

    if db.query(User.id).filter(User.avatar_url == url).first():
        return True
    if db.query(Recipe.id).filter(Recipe.image_url == url).first():
        return True
    if db.query(Step.id).filter(Step.image_url == url).first():
        return True
    if db.query(Category.id).filter(Category.image_url == url).first():
        return True

    # проверяем, есть ли url в снимках версий
    versions = db.query(RecipeVersion.snapshot).all()
    for (snap,) in versions:
        if not snap:
            continue
        text = json.dumps(snap, ensure_ascii=False) if not isinstance(snap, str) else snap
        if url in text:
            return True

    return False


def delete_upload_if_unused(db: Session, url: str | None) -> bool:
    """
    Удаляет файл из static/uploads, если на него больше нет ссылок в БД.
    Возвращает True, если файл был удалён.
    """
    filename = _extract_filename(url)
    if not filename:
        return False

    db.flush()

    if is_url_used(db, url):
        return False

    file_path = os.path.join("static", "uploads", filename)
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            return True
    except OSError:
        pass
    return False