import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path

from langchain_community.embeddings import FastEmbedEmbeddings
from openai import AsyncOpenAI

from ragas.llms import llm_factory
from ragas.embeddings.base import BaseRagasEmbedding

from ragas.metrics.collections import (
    Faithfulness,
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
    AnswerCorrectness,
)

from app.config import settings
from app.db.postgres import SessionLocal
from app.db.models import User, Role
from app.agentic_rag.graph import agentic_rag_graph


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATASET_PATH = (
    PROJECT_ROOT / "evaluation" / "datasets" / "ragas_dataset.json"
)

RESULTS_DIR = PROJECT_ROOT / "evaluation" / "results"

ABSTENTION = (
    "I could not find this information in the authorized documents."
)


def load_dataset():
    with open(DATASET_PATH, "r", encoding="utf-8") as file:
        return json.load(file)


def get_admin_user(db):
    admin = (
        db.query(User)
        .join(User.roles)
        .filter(
            Role.name == "admin",
            User.is_active.is_(True),
        )
        .first()
    )

    if not admin:
        raise RuntimeError("No active admin user found in the database.")

    return admin

class FastEmbedRagasAdapter(BaseRagasEmbedding):
    """Adapt the existing FastEmbed model to RAGAS's modern interface."""

    def __init__(self, model_name):
        super().__init__()
        self.backend = FastEmbedEmbeddings(
            model_name=model_name
        )

    def embed_text(self, text, **kwargs):
        return self.backend.embed_query(text)

    async def aembed_text(self, text, **kwargs):
        return await asyncio.to_thread(
            self.embed_text, text, **kwargs
        )

    def embed_texts(self, texts, **kwargs):
        return self.backend.embed_documents(texts)

    async def aembed_texts(self, texts, **kwargs):
        return await asyncio.to_thread(
            self.embed_texts, texts, **kwargs
        )

def create_metrics():
    # Groq OpenAI-compatible API for RAGAS evaluation.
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

    # Reuse the existing FastEmbed model.
    evaluator_embeddings = FastEmbedRagasAdapter(
        model_name=settings.EMBEDDING_MODEL
    )

    return {
        "faithfulness": Faithfulness(
            llm=evaluator_llm
        ),

        "answer_relevancy": AnswerRelevancy(
            llm=evaluator_llm,
            embeddings=evaluator_embeddings,
        ),

        "context_precision": ContextPrecision(
            llm=evaluator_llm
        ),

        "context_recall": ContextRecall(
            llm=evaluator_llm
        ),

        "answer_correctness": AnswerCorrectness(
            llm=evaluator_llm,
            embeddings=evaluator_embeddings,
        ),
    }   
async def calculate_scores(metrics, question, answer, contexts, reference):
    scores = {}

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

    for name, metric in metrics.items():
        try:
            result = await metric.ascore(**metric_inputs[name])

            scores[name] = result.value

            if name == "faithfulness":
                print("\nFAITHFULNESS DEBUG DETAILS:")
                print(result)

        except Exception:
            logger.exception("Metric calculation failed: %s", name)
            scores[name] = None

    return scores


async def run_evaluation():
    dataset = load_dataset()

    db = SessionLocal()

    try:
        admin = get_admin_user(db)
        all_metrics = create_metrics()
        metrics = {
            "faithfulness": all_metrics["faithfulness"],
            "answer_relevancy": all_metrics["answer_relevancy"],
            "context_precision": all_metrics["context_precision"],
            "context_recall": all_metrics["context_recall"],
            "answer_correctness": all_metrics["answer_correctness"],
        }

        results = []

        for index, item in enumerate(dataset, start=1):
            question = item["question"]
            reference = item["reference"]

            print(f"\n{'=' * 65}")
            print(f"Evaluation {index}/{len(dataset)}")
            print("Question:", question)

            # Run the actual Agentic RAG graph as Admin.
            agent_result = agentic_rag_graph.invoke({
                "question": question,
                "user": admin,
                "db": db,
                "retry_count": 0,
            })

            answer = agent_result.get("answer", "")
            chunks = agent_result.get("chunks", [])

            contexts = [
                chunk["text"]
                for chunk in chunks
                if chunk.get("text")
            ]

            print("Answer:", answer)
            print("Retrieved chunks:", len(contexts))

            # Evaluate only when the graph retrieved context.
            if not contexts or ABSTENTION in answer:
                print("RAGAS metrics skipped: no usable answer/context.")

                scores = {
                    name: None
                    for name in metrics
                }
            else:
                scores = await calculate_scores(
                    metrics=metrics,
                    question=question,
                    answer=answer,
                    contexts=contexts,
                    reference=reference,
                )

            print("Scores:", scores)

            results.append({
                "question": question,
                "reference": reference,
                "answer": answer,
                "retrieved_contexts": contexts,
                "retry_count": agent_result.get("retry_count", 0),
                "scores": scores,
            })

        # Calculate average for each metric, ignoring failed/skipped scores.
        averages = {}

        for metric_name in metrics:
            values = [
                item["scores"][metric_name]
                for item in results
                if item["scores"][metric_name] is not None
            ]

            averages[metric_name] = (
                round(sum(values) / len(values), 4)
                if values else None
            )

        report = {
            "evaluation_date": datetime.now().isoformat(),
            "evaluation_role": "admin",
            "total_questions": len(dataset),
            "average_scores": averages,
            "results": results,
        }

        RESULTS_DIR.mkdir(parents=True, exist_ok=True)

        output_file = RESULTS_DIR / (
            f"ragas_report_{datetime.now():%Y%m%d_%H%M%S}.json"
        )

        with open(output_file, "w", encoding="utf-8") as file:
            json.dump(report, file, indent=4, ensure_ascii=False)

        print("\n" + "=" * 65)
        print("RAGAS EVALUATION SUMMARY")
        print("=" * 65)

        for name, value in averages.items():
            print(f"{name}: {value}")

        print("\nReport saved to:", output_file)

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(run_evaluation())
