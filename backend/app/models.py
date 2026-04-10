"""
Modelos de dados da API ViewX.
Define o schema de cada Reel e as respostas da API.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, HttpUrl


class ReelItem(BaseModel):
    """Dados de um único Reel do Instagram."""
    id: str
    url: str
    thumbnail_url: Optional[str] = None
    published_at: Optional[datetime] = None
    views: Optional[int] = None
    likes: Optional[int] = None
    comments: Optional[int] = None
    # BÔNUS
    caption: Optional[str] = None
    # SUPER BÔNUS
    facebook_crosspost: bool = False
    facebook_url: Optional[str] = None


class ReelsResponse(BaseModel):
    """Resposta de sucesso com lista de Reels."""
    username: str
    profile_pic_url: Optional[str] = None
    full_name: Optional[str] = None
    followers: Optional[int] = None
    reels: list[ReelItem]
    scraped_at: datetime
    scraper_method: str  # qual método funcionou: "api", "playwright_json", "playwright_html"


class ErrorResponse(BaseModel):
    """Resposta de erro padronizada."""
    error: str          # código: user_not_found, private_account, rate_limited, scraping_failed
    message: str        # mensagem humana
    username: Optional[str] = None
