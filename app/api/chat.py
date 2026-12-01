
import logging
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.api.auth import get_current_user
from app.db.models import User
from app.agentic_rag.graph import agentic_rag_graph

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/chat",
    tags=["Chat"],
)


class ChatRequest(BaseModel):
    question: str = Field(
        min_length=3,
        max_length=2000,
    )


@router.post("/ask")
def ask_question(
    request: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    start_time = time.perf_counter()

    try:
        result = agentic_rag_graph.invoke({
            "question": request.question,
            "user": current_user,
            "db": db,
            "retry_count": 0,
        })

        chunks = result.get("chunks", [])

        sources = []
        seen = set()

        for chunk in chunks:
            key = chunk.get("document_id")

            if key not in seen:
                seen.add(key)

                sources.append({
                    "document_id": chunk.get("document_id"),
                    "title": chunk.get("title"),
                })

        duration = time.perf_counter() - start_time

        logger.info(
            "CHAT REQUEST SUCCESS | user_id=%s | duration=%.2fs | retries=%s | sources=%s",
            current_user.id,
            duration,
            result.get("retry_count", 0),
            len(sources),
        )

        return {
            "answer": result.get("answer", ""),
            "sources": sources,
            "retry_count": result.get("retry_count", 0),
            "rewritten_question": result.get("rewritten_question"),
        }

    except Exception:
        duration = time.perf_counter() - start_time

        logger.exception(
            "CHAT REQUEST FAILED | user_id=%s | duration=%.2fs",
            current_user.id,
            duration,
        )

        raise HTTPException(
            status_code=500,
            detail="An error occurred while processing your question.",
        )
