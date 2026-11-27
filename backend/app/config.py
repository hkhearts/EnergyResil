"""
Application configuration using Pydantic Settings.
Reads from .env file automatically.
"""
import os
from pydantic_settings import BaseSettings
from typing import List

IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


class Settings(BaseSettings):
    # AI
    GEMINI_API_KEY: str = ""
    
    # News
    NEWS_API_KEY: str = ""
    
    # Oil Prices
    ALPHA_VANTAGE_KEY: str = ""
    EIA_API_KEY: str = ""
    
    # Weather
    OPENWEATHER_API_KEY: str = ""
    
    # App Security
    SECRET_KEY: str = "supersecretkey_change_in_production_32chars"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    
    # Database
    DATABASE_URL: str = (
        "sqlite+aiosqlite:////tmp/energy_resilience.db"
        if IS_VERCEL
        else "sqlite+aiosqlite:///./energy_resilience.db"
    )
    
    # CORS
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    
    # Scheduler
    NEWS_FETCH_INTERVAL: int = 10
    PRICE_FETCH_INTERVAL: int = 5
    WEATHER_FETCH_INTERVAL: int = 30

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",")]

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
