from app.db.qdrant import initialize_collection, client
from app.config import settings

initialize_collection()

print(
    client.get_collection(settings.QDRANT_COLLECTION)
)