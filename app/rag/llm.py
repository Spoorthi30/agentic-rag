import logging
import time

from groq import Groq
from app.config import settings

logger = logging.getLogger(__name__)

client = Groq(
    api_key=settings.GROQ_API_KEY,
    timeout=60.0,
)


def generate_answer(system_prompt: str, user_prompt: str) -> str:
    start_time = time.perf_counter()

    try:
        response = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
        )

        elapsed = time.perf_counter() - start_time

        logger.info(
            "LLM CALL SUCCESS | model=%s | duration=%.2fs",
            settings.GROQ_MODEL,
            elapsed,
        )

        return response.choices[0].message.content or ""

    except Exception:
        elapsed = time.perf_counter() - start_time

        logger.exception(
            "LLM CALL FAILED | model=%s | duration=%.2fs",
            settings.GROQ_MODEL,
            elapsed,
        )

        raise