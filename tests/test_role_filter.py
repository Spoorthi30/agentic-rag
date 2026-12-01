from qdrant_client.models import Filter, FieldCondition, MatchAny
from app.db.qdrant import client
from app.config import settings

document_id = 2

roles_to_test = ["admin", "manager", "employee", "finance"]

for role in roles_to_test:
    result, _ = client.scroll(
        collection_name=settings.QDRANT_COLLECTION,
        scroll_filter=Filter(
            must=[
                FieldCondition(
                    key="document_id",
                    match=MatchAny(any=[document_id]),
                ),
                FieldCondition(
                    key="allowed_roles",
                    match=MatchAny(any=[role]),
                ),
            ]
        ),
        limit=20,
        with_payload=True,
    )

    print(f"\nRole: {role}")
    print(f"Retrieved chunks: {len(result)}")

    if result:
        print("Access: ALLOWED")
    else:
        print("Access: DENIED")