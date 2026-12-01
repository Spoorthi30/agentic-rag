from qdrant_client import QdrantClient,models

from app.config import settings


client = QdrantClient(
    url=settings.QDRANT_URL,
    timeout=30,
)

def initialize_collection():
    if client.collection_exists(settings.QDRANT_COLLECTION):
        return
    
    client.create_collection(
        collection_name = settings.QDRANT_COLLECTION,
        vectors_config = models.VectorParams(
            size = 384,
            distance = models.Distance.COSINE    
        )
    )
    
    client.create_payload_index(
        collection_name=settings.QDRANT_COLLECTION,
        field_name="document_id",
        field_schema=models.PayloadSchemaType.INTEGER,
    )

    client.create_payload_index(
        collection_name=settings.QDRANT_COLLECTION,
        field_name="department",
        field_schema=models.PayloadSchemaType.KEYWORD,
    )

    client.create_payload_index(
        collection_name=settings.QDRANT_COLLECTION,
        field_name="allowed_roles",
        field_schema=models.PayloadSchemaType.KEYWORD,
    )