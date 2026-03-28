import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """App configuration loaded from environment variables."""

    TINYFISH_API_KEY: str = os.getenv("TINYFISH_API_KEY", "")
    TINYFISH_API_URL: str = os.getenv("TINYFISH_API_URL", "https://agent.tinyfish.ai/v1/automation/run-sse")
    TINYFISH_BASE_URL: str = os.getenv("TINYFISH_BASE_URL", "")
    TINYFISH_BROWSER_PROFILE: str = os.getenv("TINYFISH_BROWSER_PROFILE", "stealth")
    TINYFISH_PROXY_ENABLED: bool = os.getenv("TINYFISH_PROXY_ENABLED", "false").lower() == "true"
    TINYFISH_PROXY_COUNTRY_CODE: str = os.getenv("TINYFISH_PROXY_COUNTRY_CODE", "")

    # LLM provider: "openai" | "ollama" | "huggingface" | "groq"
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "openai")

    # OpenAI
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o")

    # Ollama (local)
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3")

    # Hugging Face Inference API (free tier)
    HF_API_KEY: str = os.getenv("HF_API_KEY", "")
    HF_MODEL: str = os.getenv("HF_MODEL", "mistralai/Mistral-7B-Instruct-v0.3")

    # Groq (free, fast — https://console.groq.com)
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    # Dev flags
    SKIP_LLM_NORMALIZATION: bool = os.getenv("SKIP_LLM_NORMALIZATION", "false").lower() == "true"

    # Server
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    DEBUG: bool = os.getenv("DEBUG", "true").lower() == "true"


settings = Settings()
