"""
Central config for the AI/Analytics service. Everything reads from here so
there's a single source of truth for API keys, model names, and demo-safety
switches (USE_MOCK_AGENTS in particular saves the demo if network/LLM is
flaky on hackathon wifi).
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Alpaca
    alpaca_api_key: str = ""
    alpaca_secret_key: str = ""
    alpaca_paper: bool = True

    # LLM
    anthropic_api_key: str = ""
    groq_api_key: str = ""
    llm_provider: str = "groq"  # "groq" (free tier) or "anthropic"
    llm_model: str = "qwen/qwen3.8-27b"
    llm_timeout_seconds: int = 12
    market_data_timeout_seconds: int = 10

    # Demo safety
    use_mock_agents: bool = False


settings = Settings()
