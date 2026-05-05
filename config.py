import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'chronos-dev-key')

    # Groq LLM
    GROQ_API_KEY = os.environ.get('GROQ_API_KEY', '')
    GROQ_MODEL   = 'llama-3.3-70b-versatile'

    # Optional keys
    REPLICATE_API_KEY   = os.environ.get('REPLICATE_API_KEY', '')
    HUGGINGFACE_API_KEY = os.environ.get('HUGGINGFACE_API_KEY', '')
    GOOGLE_API_KEY      = os.environ.get('GOOGLE_API_KEY', '')
    GOOGLE_CSE_ID       = os.environ.get('GOOGLE_CSE_ID', '')

    # Story — up to 20 panels, 16k tokens for large stories
    MAX_PANELS       = 20
    MAX_STORY_TOKENS = 16000

    # Image
    SELENIUM_HEADLESS   = True
    IMAGE_TIMEOUT       = 15
    CACHE_TIMEOUT_HOURS = 24
    DB_PATH             = 'app/data/stories.db'

    DEBUG = os.environ.get('DEBUG', 'True') == 'True'
