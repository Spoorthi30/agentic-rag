from fastapi import FastAPI
from app.config import settings
from app.api.auth import router as auth_router
from app.api.document import router as documents_router
from app.api.chat import router as chat_router  


app = FastAPI(title=settings.APP_NAME)
from app.api.admin import router as admin_router

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(documents_router)
app.include_router(chat_router)

@app.get("/")
def root():
    return {"message": "Secure Agentic RAG API is running"}
