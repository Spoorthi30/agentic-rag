from app.ingestion.embedding import (
    generate_embedding,
    generate_query_embedding,
)

documents = [
    "Employees are entitled to annual leave according to company policy.",
    "The engineering department uses FastAPI for backend services.",
]

doc_embeddings = generate_embedding(documents)
query_embedding = generate_query_embedding(
    "What is the annual leave policy?"
)

print("Document embeddings:", len(doc_embeddings))
print("Embedding dimension:", len(doc_embeddings[0]))
print("Query embedding dimension:", len(query_embedding))