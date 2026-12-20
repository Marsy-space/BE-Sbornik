from fastapi import APIRouter, Request, Response

from app.core.language import language_manager
from app.schemas.language import LanguageOut, LanguageUpdate

router = APIRouter(prefix="/language", tags=["language"])


@router.get("", response_model=LanguageOut)
def get_current_language(request: Request):
    """Возвращает сохранённый язык из cookie (key='lang') или язык по умолчанию."""
    current_lang = language_manager.get_language(request)
    return LanguageOut(lang=current_lang)


@router.post("", response_model=LanguageOut)
def set_current_language(payload: LanguageUpdate, response: Response):
    """Сохраняет выбранный пользователем язык в cookie (key='lang')."""
    saved_lang = language_manager.set_language_cookie(response, payload.lang)
    return LanguageOut(lang=saved_lang)


@router.delete("", response_model=LanguageOut)
def reset_language(response: Response):
    """Сбрасывает cookie языка и возвращает язык по умолчанию."""
    language_manager.clear_language_cookie(response)
    return LanguageOut(lang=language_manager.DEFAULT_LANGUAGE)