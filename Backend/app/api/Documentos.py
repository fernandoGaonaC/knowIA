from fastapi import APIRouter, File, UploadFile
from app.service.Documentos import almacenar_Docs as almacenar_documentos
from fastapi import UploadFile, Form
router = APIRouter(prefix="/documentos", tags=["documentos"])

@router.post("/")
def carga_documentos(
    file: UploadFile = File(...),
    areas:str=Form(...)
):

    almacenar_documentos(file, areas)
    return {"status": "ok"}
