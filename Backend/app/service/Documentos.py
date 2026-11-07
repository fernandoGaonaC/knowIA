import os
from shutil import copyfileobj
from fastapi import HTTPException, UploadFile, status
from markitdown import MarkItDown

directorio = "./RAG"
parser = MarkItDown()
    
def almacenar_Docs(file: UploadFile, areas: str):
    ALLOWED_EXTENSIONS = [".pdf", ".docx", ".txt", ".md"]
    
    filename = file.filename or "archivo_sin_nombre"
    nombre_base, ext = os.path.splitext(filename)
    
    if ext.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Archivo no permitido. Extensiones válidas: {', '.join(ALLOWED_EXTENSIONS)}"
        )


    area_limpia = areas.lower().strip().replace(" ", "_")
    area_directorio = os.path.join(directorio, area_limpia)
    os.makedirs(area_directorio, exist_ok=True)
    
    nombre_base_limpio = nombre_base.replace(" ", "_")
    ext_limpia = ext.lower()
    
    
    file_path_md = os.path.join(area_directorio, f"{nombre_base_limpio}.md")


    try:
        with open(file.filename, "wb") as buffer:
            copyfileobj(file.file, buffer)
            
        resultado = parser.convert(file.filename)
        contenido_markdown = resultado.text_content
        
        with open(file_path_md, "w", encoding="utf-8") as f:
            f.write(contenido_markdown)
            
        return {
            "original_path": file.filename,
            "md_path": file_path_md
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al procesar o almacenar el archivo: {str(e)}"
        )
    finally:
        file.file.close()
