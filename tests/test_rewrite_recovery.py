from unittest.mock import patch

from app.agentic_rag.graph import agentic_rag_graph


def test_rewrite_recovers_and_answers_after_first_retry():
    """
    Deterministic test:
    1. First retrieval returns irrelevant content.
    2. Relevance grader rejects it.
    3. Query is rewritten.
    4. Retry retrieval returns relevant content.
    5. Relevance grader accepts it.
    6. Answer is generated and passes faithfulness.
    """

    irrelevant_chunks = [
        {
            "document_id": 99,
            "title": "Irrelevant Document",
            "text": "The office cafeteria closes at 6 PM.",
        }
    ]

    relevant_chunks = [
        {
            "document_id": 6,
            "title": "Employee Workplace Policy",
            "text": "Employees may claim up to ₹5,000 per year for approved learning courses.",
        }
    ]

    rewritten_query = (
        "What is the annual learning benefit available "
        "for approved employee courses?"
    )

    expected_answer = (
        "Employees may claim up to ₹5,000 per year "
        "for approved learning courses."
    )

    # Mock retrieval: first call irrelevant, second call relevant
    mocked_retrieval = [irrelevant_chunks, relevant_chunks]

    # Mock LLM responses in the exact order the graph calls it:
    mocked_llm_responses = [
        '{"relevant": false}',  # First relevance grading
        rewritten_query,         # Query rewrite
        '{"relevant": true}',    # Second relevance grading
        expected_answer,         # Answer generation
        '{"faithful": true}',    # Faithfulness check
    ]

    with (
        patch(
            "app.agentic_rag.nodes.retrieve_chunks",
            side_effect=mocked_retrieval,
        ) as mock_retrieve,
        patch(
            "app.agentic_rag.nodes.generate_answer",
            side_effect=mocked_llm_responses,
        ) as mock_llm,
    ):

        result = agentic_rag_graph.invoke(
            {
                "question": "What financial support helps staff improve their skills?",
                "user": object(),
                "db": object(),
                "retry_count": 0,
            }
        )

    # Verify successful recovery after rewrite
    assert result["retry_count"] == 1
    assert result["rewritten_question"] == rewritten_query
    assert "₹5,000" in result["answer"]
    assert "Employee Workplace Policy" in result["answer"]

    # Verify the graph actually retried retrieval
    assert mock_retrieve.call_count == 2

    # Verify all expected LLM stages were executed
    assert mock_llm.call_count == 5

    print("\n========== REWRITE RECOVERY TEST PASSED ==========")
    print("Original query: What financial support helps staff improve their skills?")
    print("Rewritten query:", result["rewritten_question"])
    print("Retry count:", result["retry_count"])
    print("Answer:", result["answer"])