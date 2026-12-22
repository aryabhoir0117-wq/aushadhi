from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Aushadhi API"
    mongodb_uri: str = ""
    mongodb_db: str = "aushadhi"
    jwt_secret: str = "change-me"
    jwt_expire_minutes: int = 60
    frontend_origin: str = "http://localhost:5173"
    cors_origins: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.7-flash"
    gemini_fallback_model: str = "gemini-3.6-flash"
    storage_dir: str = "storage"
    fcm_project_id: str = ""
    fcm_service_account_b64: str = ""

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
