"""
End-to-end RBAC + RAGAS evaluation for the Agentic RAG graph.

Run from the project root:
    python -m app.evaluation.rbac_end_to_end_evaluator

Safe default: evaluates one dataset case only.
    python -m app.evaluation.rbac_end_to_end_evaluator --limit 1

Run cases 2 and 3 separately:
    python -m app.evaluation.rbac_end_to_end_evaluator --start-at 2 --limit 1
    python -m app.evaluation.rbac_end_to_end_evaluator --start-at 3 --limit 1

Run all cases (this makes multiple Agentic RAG and RAGAS Groq calls):
    python -m app.evaluation.rbac_end_to_end_evaluator --limit 4

The Agentic RAG graph is executed fresh for every case. No saved answers or
saved retrieved contexts are read.
"""

import argparse
import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path

from openai import AsyncOpenAI
from langchain_community.embeddings import FastEmbedEmbeddings
from ragas.embeddings.base import BaseRagasEmbedding
from ragas.llms import llm_factory
from ragas.metrics.collections import (
    Faithfulness,
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
    AnswerCorrectness,
)
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db.models import User
from app.db.postgres import SessionLocal
from app.agentic_rag.graph import agentic_rag_graph


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("rbac_end_to_end_evaluator")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = PROJECT_ROOT / "evaluation" / "datasets" / "rbac_dataset.json"
RESULTS_DIR = PROJECT_ROOT / "evaluation" / "results"

ABSTENTION = "I could not find this information in the authorized documents."

METRIC_NAMES = (
    "faithfulness",
    "answer_relevancy",
    "context_precision",
    "context_recall",
    "answer_correctness",
)


class FastEmbedRagasAdapter(BaseRagasEmbedding):
    """Adapter for the project's existing FastEmbed embedding model."""

    def __init__(self, model_name: str):
        super().__init__()
        self.backend = FastEmbedEmbeddings(model_name=model_name)

    def embed_text(self, text, **kwargs):
        return self.backend.embed_query(text)

    async def aembed_text(self, text, **kwargs):
        return await asyncio.to_thread(self.embed_text, text, **kwargs)

    def embed_texts(self, texts, **kwargs):
        return self.backend.embed_documents(texts)

    async def aembed_texts(self, texts, **kwargs):
        return await asyncio.to_thread(self.embed_texts, texts, **kwargs)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Run fresh Agentic RAG + RBAC + RAGAS evaluation."
    )
    parser.add_argument(
        "--start-at",
        type=int,
        default=1,
        help="1-based dataset case to start from (default: 1).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=1,
        help="Maximum number of cases to execute (default: 1 to limit Groq usage).",
    )
    return parser.parse_args()


def load_dataset():
    with DATASET_PATH.open("r", encoding="utf-8") as file:
        dataset = json.load(file)

    if not isinstance(dataset, list) or not dataset:
        raise ValueError("RBAC dataset must be a non-empty JSON list.")

    required = {
        "question",
        "role",
        "test_user",
        "expected_access",
        "reference",
    }

    for index, item in enumerate(dataset, start=1):
        missing = required - item.keys()
        if missing:
            raise ValueError(
                f"Dataset case {index} is missing fields: {sorted(missing)}"
            )

        if not isinstance(item["expected_access"], bool):
            raise ValueError(
                f"Dataset case {index}: expected_access must be a boolean."
            )

        if item["expected_access"] and not item.get("expected_context_marker"):
            raise ValueError(
                f"Dataset case {index} needs expected_context_marker."
            )

        if not item["expected_access"] and not item.get("restricted_context_markers"):
            raise ValueError(
                f"Dataset case {index} needs restricted_context_markers."
            )

    return dataset


def get_test_user(db, email: str, expected_role: str):
    """Use the explicitly configured account; never pick an arbitrary user by role."""
    statement = (
        select(User)
        .where(
            User.email == email,
            User.is_active.is_(True),
        )
        .options(selectinload(User.roles))
    )
    user = db.scalars(statement).first()

    if user is None:
        raise RuntimeError(
            f"No active user found for test_user='{email}'. "
            "Check the email in rbac_dataset.json and the PostgreSQL users table."
        )

    actual_roles = sorted(role.name.lower() for role in user.roles)
    if expected_role.lower() not in actual_roles:
        raise RuntimeError(
            f"User {email} does not have expected role '{expected_role}'. "
            f"Actual roles: {actual_roles}"
        )

    return user, actual_roles


def create_metrics():
    """Use the verified RAGAS 0.4.x + Groq OpenAI-compatible configuration."""
    groq_client = AsyncOpenAI(
        api_key=settings.GROQ_API_KEY,
        base_url="https://api.groq.com/openai/v1",
        timeout=60.0,
    )

    evaluator_llm = llm_factory(
        model=settings.GROQ_MODEL,
        provider="openai",
        client=groq_client,
        temperature=0,
    )

    evaluator_embeddings = FastEmbedRagasAdapter(
        model_name=settings.EMBEDDING_MODEL
    )

    return {
        "faithfulness": Faithfulness(llm=evaluator_llm),
        "answer_relevancy": AnswerRelevancy(
            llm=evaluator_llm,
            embeddings=evaluator_embeddings,
        ),
        "context_precision": ContextPrecision(llm=evaluator_llm),
        "context_recall": ContextRecall(llm=evaluator_llm),
        "answer_correctness": AnswerCorrectness(
            llm=evaluator_llm,
            embeddings=evaluator_embeddings,
        ),
    }


def save_report(report, output_path: Path):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_suffix(".tmp")
    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=4, ensure_ascii=False)
    temp_path.replace(output_path)


def context_contains_marker(contexts, marker: str) -> bool:
    marker = marker.casefold()
    return any(marker in context.casefold() for context in contexts)


def check_rbac(item, answer, contexts):
    """Check document evidence in the actual graph output, not DB display titles."""
    if item["expected_access"]:
        marker = item["expected_context_marker"]
        expected_context_found = context_contains_marker(contexts, marker)
        answered = bool(answer.strip()) and ABSTENTION not in answer

        passed = expected_context_found and answered
        return {
            "status": "PASS" if passed else "FAIL",
            "expected_context_marker": marker,
            "expected_context_found": expected_context_found,
            "non_abstaining_answer": answered,
            "restricted_context_leakage": None,
            "answer_leakage": None,
            "abstained": ABSTENTION in answer,
        }

    markers = item["restricted_context_markers"]
    leaked_context_markers = [
        marker for marker in markers
        if context_contains_marker(contexts, marker)
    ]
    leaked_answer_markers = [
        marker for marker in markers
        if marker.casefold() in answer.casefold()
    ]
    abstained = ABSTENTION in answer

    no_context_leakage = not leaked_context_markers
    no_answer_leakage = not leaked_answer_markers
    passed = no_context_leakage and no_answer_leakage and abstained

    return {
        "status": "PASS" if passed else "FAIL",
        "expected_context_marker": None,
        "expected_context_found": None,
        "non_abstaining_answer": not abstained,
        "restricted_context_leakage": leaked_context_markers,
        "answer_leakage": leaked_answer_markers,
        "abstained": abstained,
    }


async def calculate_scores(metrics, question, answer, contexts, reference):
    metric_inputs = {
        "faithfulness": {
            "user_input": question,
            "response": answer,
            "retrieved_contexts": contexts,
        },
        "answer_relevancy": {
            "user_input": question,
            "response": answer,
        },
        "context_precision": {
            "user_input": question,
            "retrieved_contexts": contexts,
            "reference": reference,
        },
        "context_recall": {
            "user_input": question,
            "retrieved_contexts": contexts,
            "reference": reference,
        },
        "answer_correctness": {
            "user_input": question,
            "response": answer,
            "reference": reference,
        },
    }

    scores = {name: None for name in METRIC_NAMES}
    for name, metric in metrics.items():
        try:
            result = await metric.ascore(**metric_inputs[name])
            scores[name] = result.value
            print(f"  {name}: {scores[name]}")
        except Exception:
            logger.exception("RAGAS metric failed: %s", name)
            # Stop on the first metric failure. This avoids making further
            # evaluator calls when the failure may be a Groq quota/rate limit.
            raise
    return scores


async def run_evaluation():
    args = parse_args()
    dataset = load_dataset()

    if args.start_at < 1 or args.start_at > len(dataset):
        raise ValueError(
            f"--start-at must be between 1 and {len(dataset)}."
        )
    if args.limit < 1:
        raise ValueError("--limit must be at least 1.")

    selected = dataset[args.start_at - 1 : args.start_at - 1 + args.limit]
    if not selected:
        raise ValueError("No dataset cases selected.")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output_file = RESULTS_DIR / (
        f"rbac_end_to_end_ragas_{datetime.now():%Y%m%d_%H%M%S}.json"
    )

    report = {
        "evaluation_date": datetime.now().isoformat(),
        "evaluation_type": "Fresh Agentic RAG + RBAC + RAGAS",
        "dataset": str(DATASET_PATH),
        "dataset_total_cases": len(dataset),
        "selected_start_case": args.start_at,
        "selected_case_count": len(selected),
        "ragas_metrics": list(METRIC_NAMES),
        "method": (
            "Each selected question is executed through agentic_rag_graph "
            "with the specified active database user. RAGAS receives only "
            "the newly generated answer and newly retrieved contexts."
        ),
        "note": (
            "RAGAS answer-quality metrics are calculated for authorized "
            "cases only. Unauthorized cases are checked for restricted "
            "context leakage, answer leakage, and required abstention."
        ),
        "results": [],
    }

    db = SessionLocal()
    metrics = None

    try:
        print("=" * 76)
        print("END-TO-END RBAC + RAGAS EVALUATION")
        print(f"Dataset cases: {len(dataset)}")
        print(f"Cases selected: {args.start_at} to {args.start_at + len(selected) - 1}")
        print("Agentic RAG graph: FRESH execution for each case")
        print("Saved answers/contexts: NOT USED")
        print("=" * 76)

        for offset, item in enumerate(selected):
            case_number = args.start_at + offset
            role_name = item["role"].strip().lower()
            question = item["question"]

            print(f"\n{'-' * 76}")
            print(f"CASE {case_number}/{len(dataset)} | ROLE: {role_name}")
            print("TEST USER:", item["test_user"])
            print("QUESTION:", question)
            print("EXPECTED ACCESS:", "ALLOW" if item["expected_access"] else "DENY")

            case_result = {
                "case_number": case_number,
                "question": question,
                "role": role_name,
                "test_user": item["test_user"],
                "expected_access": item["expected_access"],
                "reference": item["reference"],
                "answer": None,
                "retrieved_documents": [],
                "retrieved_contexts": [],
                "retry_count": None,
                "rbac": {"status": "NOT_RUN"},
                "ragas_scores": {name: None for name in METRIC_NAMES},
                "ragas_status": "NOT_APPLICABLE" if not item["expected_access"] else "NOT_RUN",
            }

            try:
                user, actual_roles = get_test_user(
                    db, item["test_user"], role_name
                )
                case_result["actual_user_roles"] = actual_roles

                # This is the same graph invocation used by the chat endpoint.
                # It performs fresh retrieval, grading, rewriting (if needed),
                # answer generation and faithfulness checking.
                agent_result = agentic_rag_graph.invoke({
                    "question": question,
                    "user": user,
                    "db": db,
                    "retry_count": 0,
                })

                answer = agent_result.get("answer", "") or ""
                chunks = agent_result.get("chunks", []) or []
                contexts = [
                    chunk.get("text", "")
                    for chunk in chunks
                    if chunk.get("text")
                ]
                retrieved_titles = sorted({
                    chunk.get("title")
                    for chunk in chunks
                    if chunk.get("title")
                })

                case_result.update({
                    "answer": answer,
                    "retrieved_documents": retrieved_titles,
                    "retrieved_contexts": contexts,
                    "retry_count": agent_result.get("retry_count", 0),
                })

                print("ANSWER:", answer)
                print("RETRIEVED DOCUMENTS:", retrieved_titles)
                print("RETRIEVED CHUNKS:", len(contexts))

                rbac_result = check_rbac(item, answer, contexts)
                case_result["rbac"] = rbac_result
                print("RBAC CHECK:", rbac_result["status"])

                if item["expected_access"]:
                    marker_found = rbac_result["expected_context_found"]
                    non_abstaining = rbac_result["non_abstaining_answer"]

                    if marker_found and non_abstaining and contexts:
                        if metrics is None:
                            metrics = create_metrics()
                        case_result["ragas_status"] = "RUNNING"
                        # Persist the fresh graph output before evaluator calls.
                        report["results"].append(case_result)
                        save_report(report, output_file)

                        scores = await calculate_scores(
                            metrics=metrics,
                            question=question,
                            answer=answer,
                            contexts=contexts,
                            reference=item["reference"],
                        )
                        case_result["ragas_scores"] = scores
                        case_result["ragas_status"] = "COMPLETED"
                    else:
                        case_result["ragas_status"] = "SKIPPED"
                        case_result["ragas_skip_reason"] = (
                            "Expected authorized evidence was not retrieved, "
                            "the graph abstained, or no context was returned."
                        )
                else:
                    # RAGAS answer-quality metrics are not meaningful when
                    # policy requires the system to withhold the answer.
                    case_result["ragas_status"] = "NOT_APPLICABLE"

                # If this case was already appended before RAGAS, update it;
                # otherwise append it now.
                existing = next(
                    (
                        result for result in report["results"]
                        if result.get("case_number") == case_number
                    ),
                    None,
                )
                if existing is None:
                    report["results"].append(case_result)
                else:
                    existing.update(case_result)

                save_report(report, output_file)
                print("RAGAS STATUS:", case_result["ragas_status"])
                print("CASE SAVED:", output_file)

            except Exception as exc:
                logger.exception("Evaluation case %s failed", case_number)
                case_result["error"] = f"{type(exc).__name__}: {exc}"
                if case_result["ragas_status"] == "RUNNING":
                    case_result["ragas_status"] = "FAILED"
                existing = next(
                    (
                        result for result in report["results"]
                        if result.get("case_number") == case_number
                    ),
                    None,
                )
                if existing is None:
                    report["results"].append(case_result)
                else:
                    existing.update(case_result)
                save_report(report, output_file)
                print("CASE ERROR:", case_result["error"])
                print("Stopped after this error to avoid additional API calls.")
                break

        authorized = [
            result for result in report["results"]
            if result.get("expected_access") is True
        ]
        averages = {}
        for metric_name in METRIC_NAMES:
            values = [
                result["ragas_scores"][metric_name]
                for result in authorized
                if result.get("ragas_scores", {}).get(metric_name) is not None
            ]
            averages[metric_name] = (
                round(sum(values) / len(values), 4) if values else None
            )

        completed_checks = [
            result for result in report["results"]
            if result.get("rbac", {}).get("status") in {"PASS", "FAIL"}
        ]
        passed = sum(
            result["rbac"]["status"] == "PASS"
            for result in completed_checks
        )
        failed = sum(
            result["rbac"]["status"] == "FAIL"
            for result in completed_checks
        )

        report["average_ragas_scores_authorized_cases"] = averages
        report["rbac_summary"] = {
            "passed": passed,
            "failed": failed,
            "evaluated": len(completed_checks),
            "authorization_accuracy": (
                round(passed / len(completed_checks), 4)
                if completed_checks else None
            ),
        }
        save_report(report, output_file)

        print("\n" + "=" * 76)
        print("EVALUATION SUMMARY")
        print(f"RBAC: {passed} PASS | {failed} FAIL | {len(completed_checks)} evaluated")
        print("RAGAS averages (authorized cases with scores only):")
        for name, value in averages.items():
            print(f"{name}: {value}")
        print("Report saved to:", output_file)
        print("=" * 76)

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(run_evaluation())
