from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.api.auth import obtener_token_activo
from app.services.documentos import almacenar_Docs as almacenar_documentos

router = APIRouter(prefix="/documentos", tags=["documentos"])


@router.post("/")
def carga_documentos(
    file: UploadFile = File(...),
    areas: str = Form(...),
    token: str = Depends(obtener_token_activo),
):
    resultado = almacenar_documentos(file, areas, token)
    return {"status": "ok", **resultado}
