from langgraph.graph import StateGraph, START, END

from app.agentic_rag.state import AgentState
from app.agentic_rag.nodes import (
    retrieve_node,
    grade_relevance_node,
    route_after_grading,
    rewrite_query_node,
    generate_answer_node,
    faithfulness_check_node,
)


def abstain_node(state):
    return {
        "answer": "I could not find this information in the authorized documents."
    }


def route_after_faithfulness(state):
    if state.get("faithful", False):
        return "finish"

    return "abstain"


def finalize_node(state):
    answer = state.get("answer", "")
    chunks = state.get("chunks", [])

    abstention = "I could not find this information in the authorized documents."

    if abstention in answer:
        return {"answer": abstention}

    titles = list(dict.fromkeys(
        chunk["title"] for chunk in chunks
    ))

    if titles:
        answer += "\n\nSources: " + ", ".join(titles)

    return {"answer": answer}


workflow = StateGraph(AgentState)

workflow.add_node("retrieve", retrieve_node)
workflow.add_node("grade_relevance", grade_relevance_node)
workflow.add_node("rewrite", rewrite_query_node)
workflow.add_node("generate", generate_answer_node)
workflow.add_node("check_faithfulness", faithfulness_check_node)
workflow.add_node("abstain", abstain_node)
workflow.add_node("finalize", finalize_node)

workflow.add_edge(START, "retrieve")
workflow.add_edge("retrieve", "grade_relevance")

workflow.add_conditional_edges(
    "grade_relevance",
    route_after_grading,
    {
        "generate": "generate",
        "rewrite": "rewrite",
        "abstain": "abstain",
    },
)

workflow.add_edge("rewrite", "retrieve")
workflow.add_edge("generate", "check_faithfulness")

workflow.add_conditional_edges(
    "check_faithfulness",
    route_after_faithfulness,
    {
        "finish": "finalize",
        "abstain": "abstain",
    },
)

workflow.add_edge("finalize", END)
workflow.add_edge("abstain", END)

agentic_rag_graph = workflow.compile()

print("AGENTIC RAG GRAPH COMPILED")