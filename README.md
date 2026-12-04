
# Agentic RAG Assistant

An Agentic Retrieval-Augmented Generation (RAG) application that answers questions using authorized documents. It includes role-based document access, retrieval relevance grading, query rewriting, retrieval retries, answer generation, faithfulness checking, and abstention when information cannot be found in authorized documents.

## Overview

This project uses an agentic workflow to improve document retrieval and answer generation.

Instead of retrieving documents and generating an answer in a single pass, the workflow evaluates retrieved information. When the retrieved chunks are not relevant, it rewrites the user's question and retries retrieval. Once relevant information is found, it generates an answer and checks whether the answer is supported by the retrieved context.

## Features

- User authentication using JWT
- Role-based access control (RBAC)
- Document upload and ingestion
- PDF, DOCX, and TXT document support
- Document parsing and chunking
- Text embeddings
- Vector retrieval using Qdrant
- Document metadata storage using PostgreSQL
- Retrieval relevance grading
- Query rewriting
- Retrieval retry mechanism with a maximum of two retries
- Answer generation using retrieved context
- Faithfulness verification
- Source information returned with answers
- Abstention when information is not found in authorized documents
- Input validation for chat questions
- Error handling for chat requests

## Agentic Workflow

```mermaid
flowchart TD
    A[User Question] --> B[Retrieve Documents]
    B --> C[Grade Relevance]

    C -->|Relevant| D[Generate Answer]
    C -->|Not Relevant| E[Rewrite Query]

    E --> B

    D --> F[Faithfulness Check]

    F -->|Faithful| G[Finalize Answer with Sources]
    F -->|Not Faithful| H[Abstain]

    C -->|Retry Limit Reached| H
```

### Workflow Steps

1. **Retrieve** – Retrieve document chunks using the user's question.
2. **Grade Relevance** – Evaluate whether the retrieved chunks contain information that can help answer the question.
3. **Decision** – If the chunks are relevant, proceed to answer generation. Otherwise, rewrite the query.
4. **Query Rewriting** – Reformulate the question while preserving its original meaning.
5. **Retry Retrieval** – Retrieve documents again using the rewritten query.
6. **Generate Answer** – Generate an answer using retrieved context.
7. **Faithfulness Check** – Check whether the answer is supported by the retrieved context.
8. **Finalize** – Return the answer with source information or abstain.

The workflow allows a maximum of two retrieval retries.

## Role-Based Access Control

The application implements document access based on user roles.


Document retrieval applies role-based access restrictions. Users can retrieve information only from documents they are authorized to access.

The Admin role has access to completed documents regardless of document role restrictions.

## Safe Abstention

When the system cannot find sufficient information in the authorized documents, it returns:

> I could not find this information in the authorized documents.

The system is designed to avoid answering unsupported questions using unrestricted general knowledge.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | FastAPI |
| Agent workflow | LangGraph |
| LLM | Groq |
| LLM model | Llama 3.3 70B Versatile |
| Embeddings | FastEmbed |
| Embedding model | BAAI/bge-small-en-v1.5 |
| Vector database | Qdrant |
| Relational database | PostgreSQL |
| ORM | SQLAlchemy |
| Database migrations | Alembic |
| Authentication | JWT |
| Testing | Pytest |

## Document Ingestion

The application supports:

- PDF
- DOCX
- TXT

Uploaded documents are processed through parsing, chunking, embedding generation, and vector storage. Document metadata is stored in PostgreSQL, while vector retrieval is performed using Qdrant.

## Evaluation and Testing

The project uses functional testing, manual security testing, and RAGAS-based evaluation to assess retrieval quality, answer quality, and access control.

### Functional and Security Testing

Tests cover:

- Supported and unsupported questions
- Abstention behavior
- Prompt injection resistance
- Retrieval relevance and query rewriting
- Query rewrite recovery
- Role-based document retrieval
- Unauthorized document access
- JWT authentication and input validation

### RAGAS Evaluation

RAGAS is used to evaluate the normal RAG workflow and authorized RBAC test cases.

The following metrics are evaluated:

| Metric | Purpose |
|---|---|
| Faithfulness | Measures whether generated answers are supported by retrieved context |
| Answer Relevancy | Measures how relevant the answer is to the user's question |
| Context Precision | Evaluates the relevance of retrieved context |
| Context Recall | Evaluates whether relevant information is retrieved |
| Answer Correctness | Measures agreement between the generated answer and reference answer |

### Normal RAG Evaluation Results

Results from the last five evaluated test cases:

| Metric | Average Score |
|---|---:|
| Faithfulness | 0.8667 |
| Answer Relevancy | 0.9711 |
| Context Precision | 1.0000 |
| Context Recall | 1.0000 |
| Answer Correctness | 0.6113 |

### RBAC Evaluation

RBAC evaluation executes queries using users with different roles and checks whether authorized information is retrieved and unauthorized information is restricted.

Tested scenarios include:

- Admin access to authorized documents
- Manager access to manager-authorized documents
- Employee restrictions on manager-only documents
- Unauthorized context and answer leakage checks

The tested RBAC scenarios passed. RAGAS metrics were also collected for authorized test cases to assess answer quality.


## API Documentation

The API is built using FastAPI. Interactive API documentation is available through Swagger UI when the application is running.

## Repository

GitHub: https://github.com/Spoorthi30/agentic-rag
