from typing import List, Literal
from pydantic import BaseModel

LanguageCode = Literal["ru", "be", "en"]


class LanguageUpdate(BaseModel):
    lang: LanguageCode


class LanguageOut(BaseModel):
    lang: LanguageCode
    supported: List[LanguageCode] = ["ru", "be", "en"]