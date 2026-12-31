from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    app_name: str = "API de Ordens de Serviço"
    jwt_secret_key: str | None = None
    otel_exporter_otlp_endpoint: str | None = None
    worker_metrics_port: int = 8001


settings = Settings()