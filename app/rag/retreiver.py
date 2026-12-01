
from qdrant_client.models import (
    Filter,
    FieldCondition,
    MatchAny,
)

from sqlalchemy.orm import Session

from app.db.models import Document, Role, document_roles
from app.db.qdrant import client
from app.config import settings
from app.ingestion.embedding import generate_query_embedding


def retrieve_chunks(query: str, user, db: Session, limit: int = 5):
    user_roles = {role.name for role in user.roles}

    if not user_roles:
        return []

    # ADMIN: access all completed documents
    if "admin" in user_roles:
        authorized_document_ids = (
            db.query(Document.id)
            .filter(Document.status == "completed")
            .all()
        )

    # OTHER ROLES: access only their authorized documents
    else:
        authorized_document_ids = (
            db.query(Document.id)
            .join(document_roles, Document.id == document_roles.c.document_id)
            .join(Role, Role.id == document_roles.c.role_id)
            .filter(
                Role.name.in_(user_roles),
                Document.status == "completed",
            )
            .distinct()
            .all()
        )

    authorized_document_ids = [row[0] for row in authorized_document_ids]

    if not authorized_document_ids:
        return []

    query_vector = generate_query_embedding(query)

    # ADMIN: filter only by authorized document IDs
    if "admin" in user_roles:
        search_filter = Filter(
            must=[
                FieldCondition(
                    key="document_id",
                    match=MatchAny(any=authorized_document_ids),
                )
            ]
        )

    # OTHER ROLES: document ID + role restrictions
    else:
        search_filter = Filter(
            must=[
                FieldCondition(
                    key="document_id",
                    match=MatchAny(any=authorized_document_ids),
                ),
                FieldCondition(
                    key="allowed_roles",
                    match=MatchAny(any=list(user_roles)),
                ),
            ]
        )

    search_result = client.query_points(
        collection_name=settings.QDRANT_COLLECTION,
        query=query_vector,
        query_filter=search_filter,
        limit=limit,
        with_payload=True,
    )

    results = []

    for point in search_result.points:
        if point.score < settings.RETRIEVAL_SCORE_THRESHOLD:
            continue

        results.append({
            "document_id": point.payload.get("document_id"),
            "chunk_id": point.payload.get("chunk_id"),
            "title": point.payload.get("title"),
            "department": point.payload.get("department"),
            "text": point.payload.get("text"),
            "score": point.score,
        })

    return results