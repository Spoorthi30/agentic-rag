from pathlib import Path

from docx import Document as DocxReader
from pypdf import PdfReader


def extract_text(file_path) -> str :
    path = Path(file_path)
    extension = path.suffix.lower()
    
    if extension == ".pdf" :
        reader = PdfReader(str(path))
        text = '\n'.join(
            page.extract_text() or ""
            for page in reader.pages
        )
        
    elif extension == ".docx":
        document = DocxReader(str(path))
        text = "\n".join(
            paragraph.text
            for paragraph in document.paragraphs
        )
    
    elif extension == '.txt' :
        text = path.read_text(encoding='utf-8')
    
    else:
        raise ValueError("Unsupported file format")
    
    text = text.strip()
    
    if not text:
        raise ValueError("No readble text found in the document")
    
    return text