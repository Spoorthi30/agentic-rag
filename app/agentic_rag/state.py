from typing import TypedDict, Any


class AgentState(TypedDict, total=False):
    # User input
    question: str
    rewritten_question: str

    # Retrieved context
    chunks: list[dict[str, Any]]
    relevant: bool

    # Generated response
    answer: str
    faithful: bool

    # Workflow control
    retry_count: int

    # Authentication and database context
    user: Any
    db: Any