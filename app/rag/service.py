
from sqlalchemy.orm import Session

from app.rag.retreiver import retrieve_chunks
from app.rag.llm import generate_answer
from app.rag.prompts import SYSTEM_PROMPT, build_user_prompt
import re

def answer_question(
    question: str,
    user,
    db: Session,
):
    # 1. Secure retrieval based on authenticated user
    chunks = retrieve_chunks(
        query=question,
        user=user,
        db=db,
        limit=5,
    )

    # 2. Abstain if no authorized context is found
    if not chunks:
        return {
            "answer": (
                "I could not find relevant information "
                "in your authorized documents."
            ),
            "sources": [],
        }

    # 3. Build context from retrieved chunks
    context_parts = []

    for chunk in chunks:
        context_parts.append(
            f"""
Source: {chunk['title']}
Document ID: {chunk['document_id']}
Chunk ID: {chunk['chunk_id']}
Content:
{chunk['text']}
"""
        )

    context = "\n\n".join(context_parts)

    # 4. Generate grounded answer
    user_prompt = build_user_prompt(
        question=question,
        context=context,
    )

    answer = generate_answer(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
    )
    
    answer = re.sub(r"【.*?】", "", answer)
    answer = re.sub(r"\(Source:.*?\)", "", answer)
    answer = re.sub(r"\[Source:.*?\]", "", answer)

    answer = answer.strip()

    abstention = "I could not find this information in the authorized documents."

    if abstention not in answer:
        source_titles = list(dict.fromkeys(chunk["title"] for chunk in chunks))

        if source_titles:
            answer += "\n\nSources: " + ", ".join(source_titles)

    # 5. Return source metadata
    sources = [
        {
            "document_id": chunk["document_id"],
            "title": chunk["title"],
            "chunk_id": chunk["chunk_id"],
            "score": round(chunk["score"], 4),
        }
        for chunk in chunks
    ]

    return {
        "answer": answer,
        "sources": sources,
    }
