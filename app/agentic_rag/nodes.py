from app.rag.retreiver import retrieve_chunks
import json
from app.rag.prompts import SYSTEM_PROMPT, build_user_prompt
from app.rag.llm import generate_answer
import logging

logger = logging.getLogger(__name__)

def retrieve_node(state):
    print(">>> RETRIEVE NODE EXECUTED")
    question = state.get("rewritten_question") or state["question"]
    
    logger.info(
        "AGENT NODE: RETRIEVE | question=%s | retry_count=%s",
        question,
        state.get("retry_count", 0),
    )

    chunks = retrieve_chunks(
        query=question,
        user=state["user"],
        db=state["db"],
        limit=5,
    )
    
    logger.info(
        "RETRIEVE COMPLETED | chunks_found=%s",
        len(chunks),
    )

    return {
        "chunks": chunks,
        "retry_count": state.get("retry_count", 0),
    }

def grade_relevance_node(state):
    print(">>> GRADE RELEVANCE NODE EXECUTED")
    logger.info("AGENT NODE: GRADE RELEVANCE")

    question = state.get("rewritten_question") or state["question"]
    chunks = state.get("chunks", [])

    if not chunks:
        return {"relevant": False}

    context = "\n\n".join(
        chunk["text"] for chunk in chunks
    )

    prompt = f"""
You are a document relevance grader.

Determine whether the retrieved document excerpts contain information
that can help answer the user's question.

Question:
{question}

Retrieved excerpts:
{context}

Rules:
- Judge relevance to the actual question.
- Mere topic similarity is not enough.
- If the excerpts discuss the topic but do not contain information
  needed to answer the question, classify as not relevant.
- Return ONLY valid JSON.

Format:
{{"relevant": true}}
or
{{"relevant": false}}
"""

    try:
        response = generate_answer(
            system_prompt="You are a strict document relevance grader. Return only JSON.",
            user_prompt=prompt,
        )

        result = json.loads(response.strip())
        relevant = result.get("relevant") is True

    except Exception:
        logger.exception("Relevance grading failed")
        relevant = False

    logger.info("RELEVANCE RESULT: %s", relevant)

    return {"relevant": relevant}


MAX_RETRIES = 2

ABSTENTION = "I could not find this information in the authorized documents."
def route_after_grading(state):
    if state.get("relevant", False):
        return "generate"

    if state.get("retry_count", 0) >= MAX_RETRIES:
        return "abstain"

    return "rewrite"

def rewrite_query_node(state):
    print(">>> REWRITE QUERY NODE EXECUTED")

    question = state.get("rewritten_question") or state["question"]

    print("Original question:", question)

    prompt = f"""
Rewrite the user's question to improve document retrieval.

Rules:
- Preserve the original meaning.
- Make the query clearer and more specific.
- Do not answer the question.
- Do not introduce new facts or assumptions.
- Return only the rewritten question.

Original question:
{question}
"""

    rewritten_question = generate_answer(
        system_prompt="You are a query rewriting assistant for enterprise document retrieval.",
        user_prompt=prompt,
    ).strip()

    print(">>> REWRITTEN QUESTION:", rewritten_question)

    return {
        "rewritten_question": rewritten_question,
        "retry_count": state.get("retry_count", 0) + 1,
    }


def generate_answer_node(state):
    print(">>> GENERATE ANSWER NODE EXECUTED")
    logger.info("AGENT NODE: GENERATE ANSWER")
    question = state.get("rewritten_question") or state["question"]
    chunks = state.get("chunks", [])

    if not chunks:
        return {
            "answer": "I could not find this information in the authorized documents."
        }

    context = "\n\n".join(
        f"Source: {chunk['title']}\n"
        f"Content: {chunk['text']}"
        for chunk in chunks
    )

    user_prompt = build_user_prompt(
        question=question,
        context=context,
    )

    try:
        answer = generate_answer(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
        )
    except Exception:
        logger.exception("Answer generation failed")
        answer = ABSTENTION
    
    return {"answer": answer}

def faithfulness_check_node(state):
    print(">>> FAITHFULNESS CHECK NODE EXECUTED")
    logger.info("AGENT NODE: FAITHFULNESS CHECK")
    answer = state.get("answer", "")
    chunks = state.get("chunks", [])

    if not answer or not chunks:
        return {"faithful": False}
    
    if ABSTENTION in answer:
        return {"faithful": True}

    context = "\n\n".join(
        chunk["text"] for chunk in chunks
    )

    prompt = f"""
Check whether the answer is fully supported by the provided context.

Context:
{context}

Answer:
{answer}

Rules:
- Every factual claim must be supported by the context.
- Do not judge based on general knowledge.
- If any claim is unsupported, return false.
- If the answer is an abstention, consider it faithful.

Return ONLY valid JSON:
{{"faithful": true}}
or
{{"faithful": false}}
"""

    try:
        response = generate_answer(
            system_prompt="You are a strict faithfulness evaluator. Return only JSON.",
            user_prompt=prompt,
        )

        result = json.loads(response.strip())
        faithful = result.get("faithful") is True

    except Exception:
        logger.exception("Faithfulness check failed")
        faithful = False

    logger.info("FAITHFULNESS RESULT: %s", faithful)
    return {"faithful": faithful}