import os
from dataclasses import dataclass
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

@dataclass
class LLMConfig:
    provider: str
    api_key: Optional[str]
    model: str
    base_url: Optional[str] = None
    temperature: float = 0.1

@dataclass
class AppConfig:
    primary_llm: LLMConfig
    secondary_llm: LLMConfig
    dual_model_enabled: bool = True
    strictness: str = "strict"
    generate_bdd: bool = True
    generate_autofix: bool = True

def load_config() -> AppConfig:
    primary_provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    
    if primary_provider == "gemini":
        primary_key = os.getenv("GEMINI_API_KEY", "")
        primary_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        primary_base = None
    elif primary_provider == "openai":
        primary_key = os.getenv("OPENAI_API_KEY", "")
        primary_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        primary_base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    elif primary_provider == "groq":
        primary_key = os.getenv("GROQ_API_KEY", "")
        primary_model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        primary_base = "https://api.groq.com/openai/v1"
    else:  # ollama
        primary_key = "ollama"
        primary_model = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
        primary_base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

    primary = LLMConfig(
        provider=primary_provider,
        api_key=primary_key,
        model=primary_model,
        base_url=primary_base,
        temperature=0.1
    )

    sec_provider = os.getenv("SECONDARY_LLM_PROVIDER", primary_provider).lower()
    sec_key = os.getenv("SECONDARY_GEMINI_API_KEY") or primary_key
    sec_model = os.getenv("SECONDARY_GEMINI_MODEL", "gemini-1.5-pro" if primary_provider == "gemini" else primary_model)
    
    secondary = LLMConfig(
        provider=sec_provider,
        api_key=sec_key,
        model=sec_model,
        base_url=primary_base,
        temperature=0.2
    )

    return AppConfig(
        primary_llm=primary,
        secondary_llm=secondary,
        dual_model_enabled=os.getenv("DUAL_MODEL_ENABLED", "true").lower() in ("true", "1", "yes"),
        strictness=os.getenv("VALIDATION_STRICTNESS", "strict"),
        generate_bdd=os.getenv("GENERATE_BDD_TESTS", "true").lower() in ("true", "1", "yes"),
        generate_autofix=os.getenv("GENERATE_AUTO_FIX", "true").lower() in ("true", "1", "yes"),
    )
