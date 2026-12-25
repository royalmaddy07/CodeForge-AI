"""Lazy model creation keeps offline use and configuration errors predictable."""
from codeforge.config import TutorError

def create_llm(settings):
    settings.require_key()
    from langchain_google_genai import ChatGoogleGenerativeAI
    return ChatGoogleGenerativeAI(model=settings.model, temperature=0, timeout=45, max_retries=2, max_output_tokens=2048)

def response_text(response):
    content = response.content
    if isinstance(content, str):
        return content
    return "".join(block.get("text", "") for block in content if isinstance(block, dict))
