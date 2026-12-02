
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

The project includes tests covering:

- Supported questions
- Unsupported questions
- Abstention behavior
- Prompt injection-related questions
- Retrieval query rewriting and retries
- Role-based document retrieval
- Unauthorized document access
- Authentication
- Input validation
- Query rewrite recovery

Additional manual testing was performed for role-based document access and security scenarios.


## API Documentation

The API is built using FastAPI. Interactive API documentation is available through Swagger UI when the application is running.

## Repository

GitHub: https://github.com/Spoorthi30/agentic-rag
