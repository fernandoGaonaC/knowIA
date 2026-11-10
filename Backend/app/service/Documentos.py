import os
from shutil import copyfileobj
from fastapi import HTTPException, UploadFile, status
from markitdown import MarkItDown
from app.service.vector_store import agregar_vector, crear_coleccion, generarUnVectorDePrueba
from app.service.chunker import cortadorDocumento 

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
    
    crear_coleccion(area_limpia)
    
    nombre_base_limpio = nombre_base.replace(" ", "_")
    file_path_md = os.path.join(area_directorio, f"{nombre_base_limpio}.md")
    
    guardar_resultado = convertir_a_markdown(file, file_path_md)
    texto_completo = guardar_resultado["texto_contenido"]
    
    chunks = cortadorDocumento(texto_completo)
    
    for i, chunk_texto in enumerate(chunks):
        if not chunk_texto.strip():
            continue
            
        vector_generado = generarUnVectorDePrueba()
        
        payload = {
            "texto": chunk_texto,
            "fuente": filename,
            "chunk_index": i
        }
        
        agregar_vector(
            area_limpia, 
            vector=vector_generado, 
            payload=payload
        )

def convertir_a_markdown(file: UploadFile, file_path_md: str):
    temp_filename = f"temp_{file.filename}"
    try:
        with open(temp_filename, "wb") as buffer:
            copyfileobj(file.file, buffer)
            
        resultado = parser.convert(temp_filename)
        contenido_markdown = resultado.text_content
        
        with open(file_path_md, "w", encoding="utf-8") as f:
            f.write(contenido_markdown)
            
        return {
            "original_path": temp_filename,
            "md_path": file_path_md,
            "texto_contenido": contenido_markdown  
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al procesar o almacenar el archivo: {str(e)}"
        )
    finally:
        file.file.close()
        if os.path.exists(temp_filename):
            os.remove(temp_filename)
