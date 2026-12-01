
import hashlib
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.db.models import User, Role, Document
from app.api.auth import get_current_user
from app.core.permission import require_permissions
from app.config import settings

from app.ingestion.parser import extract_text
from app.ingestion.chunker import chunk_text
from app.ingestion.embedding import generate_embedding
from app.db.qdrant import client


router = APIRouter(
    prefix="/api/v1/documents",
    tags=["Documents"]
)

UPLOAD_DIR = Path("uploaded_documents")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    department: str = Form(...),
    allowed_roles: str = Form(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_permissions("documents:upload")
    ),
):
    # 1. Validate file extension
    extension = Path(file.filename or "").suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, DOCX and TXT files are supported."
        )

    # 2. Read and validate file size
    file_content = await file.read()

    if not file_content:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty."
        )

    if len(file_content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File size exceeds 10 MB limit."
        )

    # 3. Calculate checksum
    checksum = hashlib.sha256(file_content).hexdigest()

    # 4. Prevent duplicate documents
    existing_document = db.query(Document).filter(
        Document.checksum == checksum
    ).first()

    if existing_document:
        raise HTTPException(
            status_code=409,
            detail="This document has already been uploaded."
        )

    # 5. Validate requested roles
    requested_role_names = {
        role.strip().lower()
        for role in allowed_roles.split(",")
        if role.strip()
    }

    if not requested_role_names:
        raise HTTPException(
            status_code=400,
            detail="At least one allowed role must be specified."
        )

    user_role_names = {
        role.name.lower()
        for role in current_user.roles
    }

    # Managers cannot assign documents to administrators
    if "admin" not in user_role_names:
        if "admin" in requested_role_names:
            raise HTTPException(
                status_code=403,
                detail="Managers cannot assign documents to the admin role."
            )

        if department.lower() != current_user.department.lower():
            raise HTTPException(
                status_code=403,
                detail="Managers can upload documents only for their department."
            )

    # 6. Confirm roles actually exist in the database
    roles = db.query(Role).filter(
        Role.name.in_(requested_role_names)
    ).all()

    found_role_names = {role.name.lower() for role in roles}

    if found_role_names != requested_role_names:
        raise HTTPException(
            status_code=400,
            detail="One or more requested roles do not exist."
        )

    # 7. Save using a generated safe filename
    stored_filename = f"{uuid.uuid4().hex}{extension}"
    file_path = UPLOAD_DIR / stored_filename

    file_path.write_bytes(file_content)

    # 8. Create document metadata in PostgreSQL
    document = Document(
        title=title,
        filename=file.filename,
        file_path=str(file_path),
        department=department,
        uploaded_by_id=current_user.id,
        checksum=checksum,
        chunk_count=0,
        status="processing",
        allowed_roles=roles,
    )

    db.add(document)
    db.commit()
    db.refresh(document)

    try:
        # 9. Extract text
        text = extract_text(str(file_path))

        # 10. Chunk text
        chunks = chunk_text(
            text,
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP,
        )

        if not chunks:
            raise ValueError("No text chunks were generated.")

        # 11. Generate embeddings
        embeddings = generate_embedding(chunks)

        # 12. Store chunks in Qdrant
        points = []

        for index, chunk in enumerate(chunks):
            point_id = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"document-{document.id}-chunk-{index}"
                )
            )

            points.append({
                "id": point_id,
                "vector": embeddings[index],
                "payload": {
                    "document_id": document.id,
                    "chunk_id": index,
                    "title": document.title,
                    "department": document.department,
                    "allowed_roles": requested_role_names,
                    "text": chunk,
                }
            })

        from qdrant_client.models import PointStruct

        qdrant_points = [
            PointStruct(
                id=point["id"],
                vector=point["vector"],
                payload=point["payload"],
            )
            for point in points
        ]

        client.upsert(
            collection_name=settings.QDRANT_COLLECTION,
            points=qdrant_points,
        )

        # 13. Mark ingestion as completed
        document.chunk_count = len(chunks)
        document.status = "completed"

        db.commit()

        return {
            "message": "Document uploaded and indexed successfully.",
            "document_id": document.id,
            "title": document.title,
            "department": document.department,
            "allowed_roles": sorted(requested_role_names),
            "chunks_created": len(chunks),
            "status": document.status,
        }

    except Exception as exc:
        # Mark failed ingestion
        document.status = "failed"
        db.commit()

        raise HTTPException(
            status_code=500,
            detail=f"Document processing failed: {str(exc)}"
        )
