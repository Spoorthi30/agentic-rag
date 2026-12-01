from fastembed import TextEmbedding

from app.config import settings


_embedding_model = None

def get_embedding_model():
    global _embedding_model
    
    if _embedding_model is None:
        _embedding_model = TextEmbedding(
            model_name = settings.EMBEDDING_MODEL
        )
        
    return _embedding_model

def generate_embedding(text:list[str]) -> list[list[float]]:
    if not text :
        return []
    
    model = get_embedding_model()
    
    embeddings = list(model.embed(text))
    
    return [embedding.tolist() for embedding in embeddings]

def generate_query_embedding(query:str) -> list[float]:
    model = get_embedding_model()
    
    embeddings = list(model.query_embed(query))[0]
    return embeddings.tolist()

