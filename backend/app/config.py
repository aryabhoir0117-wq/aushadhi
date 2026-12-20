from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Aushadhi API"
    mongodb_uri: str = ""
    mongodb_db: str = "aushadhi"
    jwt_secret: str = "change-me"
    jwt_expire_minutes: int = 60
    frontend_origin: str = "http://localhost:5173"

    class Config:
        env_file = ".env"


settings = Settings()