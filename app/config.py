from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Anthropic
    anthropic_api_key: str

    # Instagram / Meta Graph API
    instagram_access_token: str
    instagram_user_id: str           # ID numérico de tu cuenta IG Business
    app_secret: str                  # Meta App Secret para verificar firmas del webhook
    webhook_verify_token: str        # Token personalizado para validar el webhook

    # Persistencia
    database_url: str = "sqlite:///./setter_db.sqlite"

    # Comportamiento del setter
    max_history_messages: int = 20   # Mensajes previos que se pasan al modelo
    instagram_api_version: str = "v19.0"


settings = Settings()
