"""Built-in LiteLLM chat providers available to add from the UI."""

PROVIDER_CATALOG = (
    {"provider_id": "openai", "name": "OpenAI", "type": "cloud", "endpoint": None, "priority": 0},
    {"provider_id": "anthropic", "name": "Anthropic", "type": "cloud", "endpoint": None, "priority": 1},
    {"provider_id": "gemini", "name": "Google Gemini", "type": "cloud", "endpoint": None, "priority": 2},
    {"provider_id": "groq", "name": "Groq", "type": "cloud", "endpoint": None, "priority": 3},
    {"provider_id": "openrouter", "name": "OpenRouter", "type": "cloud", "endpoint": None, "priority": 4},
    {"provider_id": "mistral", "name": "Mistral AI", "type": "cloud", "endpoint": None, "priority": 5},
    {"provider_id": "deepseek", "name": "DeepSeek", "type": "cloud", "endpoint": None, "priority": 6},
    {"provider_id": "xai", "name": "xAI", "type": "cloud", "endpoint": None, "priority": 7},
    {"provider_id": "perplexity", "name": "Perplexity", "type": "cloud", "endpoint": None, "priority": 8},
    {"provider_id": "together_ai", "name": "Together AI", "type": "cloud", "endpoint": None, "priority": 9},
    {"provider_id": "fireworks_ai", "name": "Fireworks AI", "type": "cloud", "endpoint": None, "priority": 10},
    {"provider_id": "cerebras", "name": "Cerebras", "type": "cloud", "endpoint": None, "priority": 11},
)

PROVIDER_DEFAULTS = {item["provider_id"]: item for item in PROVIDER_CATALOG}
