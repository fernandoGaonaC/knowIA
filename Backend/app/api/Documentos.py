from fastapi import APIRouter, File, Form, UploadFile

from app.service.Documentos import almacenar_Docs as almacenar_documentos

router = APIRouter(prefix="/documentos", tags=["documentos"])


@router.post("/")
def carga_documentos(file: UploadFile = File(...), areas: str = Form(...)):
    resultado = almacenar_documentos(file, areas)
    return {"status": "ok", **resultado}
