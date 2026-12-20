from typing import Optional
from fastapi import HTTPException, Request, Response, status


class LanguageCookieManager:
    """Класс для чтения, валидации и сохранения выбранного языка интерфейса в cookies."""

    SUPPORTED_LANGUAGES: tuple[str, ...] = ("ru", "be", "en")
    DEFAULT_LANGUAGE: str = "ru"
    COOKIE_KEY: str = "lang"
    COOKIE_MAX_AGE: int = 60 * 60 * 24 * 365  # 1 год

    def normalize_language(self, lang: Optional[str]) -> Optional[str]:
        if not lang:
            return None
        code = lang.strip().lower().split("-")[0].split("_")[0]
        if code in self.SUPPORTED_LANGUAGES:
            return code
        return None

    def validate_language(self, lang: str) -> str:
        normalized = self.normalize_language(lang)
        if not normalized:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Неподдерживаемый язык '{lang}'. Доступны: {', '.join(self.SUPPORTED_LANGUAGES)}",
            )
        return normalized

    def _detect_from_header(self, request: Request) -> Optional[str]:
        accept_language = request.headers.get("accept-language")
        if not accept_language:
            return None
        for part in accept_language.split(","):
            lang_tag = part.split(";")[0].strip()
            normalized = self.normalize_language(lang_tag)
            if normalized:
                return normalized
        return None

    def get_language(self, request: Request) -> str:
        cookie_lang = self.normalize_language(request.cookies.get(self.COOKIE_KEY))
        if cookie_lang:
            return cookie_lang

        header_lang = self._detect_from_header(request)
        if header_lang:
            return header_lang

        return self.DEFAULT_LANGUAGE

    def set_language_cookie(self, response: Response, lang: str) -> str:
        validated = self.validate_language(lang)
        response.set_cookie(
            key=self.COOKIE_KEY,
            value=validated,
            max_age=self.COOKIE_MAX_AGE,
            path="/",
            httponly=False,
            samesite="lax",
        )
        return validated

    def clear_language_cookie(self, response: Response) -> None:
        response.delete_cookie(key=self.COOKIE_KEY, path="/")


language_manager = LanguageCookieManager()