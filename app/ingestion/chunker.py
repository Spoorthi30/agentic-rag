def chunk_text(
    text : str,
    chunk_size : int = 800,
    chunk_overlap : int = 150
) -> list[str] :
    if chunk_size <= 0 :
        raise ValueError("Chunk size should be positive")
    
    if chunk_size < 0 or chunk_overlap >= chunk_size :
        raise ValueError("Invalid chunk overlap")
    
    chunks = []
    start = 0
    
    while start < len(text) :
        end = min(start + chunk_size , len(text))
        
        chunk = text[start:end].strip()
        
        if chunk:
            chunks.append(chunk)
            
        if end == len(text) :
            break
        
        start += chunk_size - chunk_overlap
    
    return chunks