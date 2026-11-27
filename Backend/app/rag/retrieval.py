
import os
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from app.rag.embeddings import (
    SesionExpiradaError,
    embeber_consulta,
    nombre_coleccion,
    sufijo_coleccion,
)
from app.rag.nombres import normalizar_area
from app.service.vector_store import buscar_vectores, client, listar_chunks_documento


class RetrievalError(RuntimeError):
    """Error controlado durante la recuperación."""


@dataclass
class ChunkRecuperado:
    texto: str
    fuente: str
    area_id: str
    documento_id: str
    chunk_index: int
    score: float
    coleccion: str


def _entero_env(nombre: str, default: int) -> int:
    valor = os.getenv(nombre)
    if valor is None or not valor.strip():
        return default
    try:
        return int(valor)
    except ValueError:
        return default


def _float_env(nombre: str, default: float) -> float:
    valor = os.getenv(nombre)
    if valor is None or not valor.strip():
        return default
    try:
        return float(valor)
    except ValueError:
        return default


def _dimension_coleccion(nombre: str) -> int | None:
    info = client.get_collection(nombre)
    vectores = info.config.params.vectors
    if hasattr(vectores, "size"):
        return int(vectores.size)
    if isinstance(vectores, dict):
        primero = next(iter(vectores.values()), None)
        if primero is not None and hasattr(primero, "size"):
            return int(primero.size)
    return None


PALABRAS_PROCESO = ("proceso", "procedimiento", "flujo", "etapa", "paso")

PALABRAS_GENERICAS = {
    "proceso", "procedimiento", "flujo", "etapa", "etapas", "paso", "pasos",
    "diagrama", "diagramas", "esquema", "mapa", "explicame", "explica",
    "explicar", "haz", "hacer", "dame", "muestra", "resumen", "resume",
    "resumir", "sobre", "para", "como", "cual", "cuales", "del", "las",
    "los", "una", "unos", "unas", "que", "con", "por", "sus", "este",
    "esta", "estos", "estas", "acta", "actas",
}


def _normalizar(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(
        caracter for caracter in descompuesto
        if not unicodedata.combining(caracter)
    )


def _terminos_relevantes(pregunta: str) -> set[str]:
    normalizada = _normalizar(pregunta)
    terminos = set()
    for palabra in normalizada.replace("-", " ").split():
        limpia = "".join(c for c in palabra if c.isalnum())
        if len(limpia) >= 4 and limpia not in PALABRAS_GENERICAS:
            terminos.add(limpia)
    return terminos


def _coincide(termino: str, texto: str) -> bool:
    if termino in texto:
        return True
    if termino.endswith("s") and termino[:-1] in texto:
        return True
    return False


def _tokens_Identidad_fuente(fuente: str, texto_primer_chunk: str = "") -> set[str]:
    """Extrae tokens distintivos del nombre de archivo y encabezado (app, versión, número de acta)."""
    base = _normalizar(fuente.rsplit(".", 1)[0].replace("_", " ").replace("-", " "))
    tokens: set[str] = set()
    for palabra in base.split():
        limpia = "".join(c for c in palabra if c.isalnum())
        if not limpia or limpia in PALABRAS_GENERICAS or limpia in ("pdf", "docx", "md", "txt"):
            continue
        # Conserva números de acta ("01", "001", "02") y nombres/versiones ("whatsapp", "v315", "v14")
        if limpia.isdigit():
            tokens.add(limpia.lstrip("0") or "0")
            tokens.add(limpia.zfill(2))
            tokens.add(limpia.zfill(3))
        elif len(limpia) >= 3:
            tokens.add(limpia)
    for linea in texto_primer_chunk.splitlines()[:6]:
        norm = _normalizar(linea)
        if "aplicacion:" in norm:
            app = norm.split("aplicacion:", 1)[1].split("|")[0].strip()
            for p in app.split():
                limpia = "".join(c for c in p if c.isalnum())
                if len(limpia) >= 3 and limpia not in PALABRAS_GENERICAS:
                    tokens.add(limpia)
    return tokens


def _documentos_mencionados(
    pregunta: str, resultados: list[ChunkRecuperado]
) -> set[tuple[str, str]]:
    """Detecta si la consulta menciona explícitamente el documento/aplicación/número de acta."""
    pregunta_norm = _normalizar(pregunta)
    palabras_pregunta = {
        "".join(c for c in p if c.isalnum())
        for p in pregunta_norm.replace("-", " ").split()
    }
    # Detectar menciones explícitas tipo "acta 01", "acta 1", "acta n.º 002"
    import re
    numeros_acta_pregunta = {
        m.lstrip("0") or "0"
        for m in re.findall(r"\bacta\s*(?:n\.?[º°o]?\s*)?0*(\d{1,3})\b", pregunta_norm)
    }

    por_doc: dict[tuple[str, str], list[ChunkRecuperado]] = {}
    for r in resultados:
        if r.documento_id:
            por_doc.setdefault((r.coleccion, r.documento_id), []).append(r)

    coincidentes: set[tuple[str, str]] = set()
    for clave, chunks_doc in por_doc.items():
        primero = min(chunks_doc, key=lambda c: c.chunk_index)
        tokens_doc = _tokens_Identidad_fuente(primero.fuente, primero.texto)
        # Coincidencia por número de acta explícito
        if numeros_acta_pregunta and (numeros_acta_pregunta & tokens_doc):
            coincidentes.add(clave)
            continue
        # Coincidencia por nombre de aplicación o identificador específico del documento (no numérico corto)
        tokens_nombre = {
            t for t in tokens_doc
            if not t.isdigit() and len(t) >= 4 and not t.startswith("v")
            and t not in ("gestion", "actualizaciones", "aplicaciones", "moviles", "entrega", "formalizacion")
        }
        if any(t in palabras_pregunta or t in pregunta_norm for t in tokens_nombre):
            coincidentes.add(clave)
    return coincidentes


def _puntuar_relevancia_chunk(pregunta: str, chunk: ChunkRecuperado) -> float:
    """Combina el score vectorial con la coincidencia léxica de términos de la pregunta."""
    terminos = _terminos_relevantes(pregunta)
    if not terminos:
        return chunk.score
    texto_norm = _normalizar(chunk.texto)
    aciertos = sum(1 for t in terminos if _coincide(t, texto_norm))
    bonus_lexico = 0.15 * (aciertos / len(terminos))
    return chunk.score + bonus_lexico


def _expandir_documento_especifico(
    pregunta: str,
    resultados: list[ChunkRecuperado],
    top_k: int,
) -> list[ChunkRecuperado] | None:
    """Cuando la consulta menciona un documento o aplicación específica, recupera todos sus chunks relevantes.

    En actas con plantilla idéntica, una pregunta sobre una app o sobre varias secciones
    de la misma acta (ej. responsable + novedades + ausentes + firmas) necesita los chunks
    de esa acta en lugar de rellenar el top_k con encabezados de otras actas.
    """
    mencionados = _documentos_mencionados(pregunta, resultados)
    if not mencionados:
        return None

    expandidos: list[ChunkRecuperado] = []
    for coleccion, documento_id in mencionados:
        Existentes = [
            r for r in resultados
            if r.coleccion == coleccion and r.documento_id == documento_id
        ]
        mejor_score = max((r.score for r in Existentes), default=0.7)
        try:
            puntos = listar_chunks_documento(coleccion, documento_id, limite=16)
        except Exception:  # noqa: BLE001 - fallback seguro a los ya recuperados
            puntos = []
        if puntos:
            for punto in puntos:
                ch = _chunk_desde_punto(punto, coleccion, mejor_score)
                ch.score = _puntuar_relevancia_chunk(pregunta, ch)
                expandidos.append(ch)
        else:
            for ch in Existentes:
                expandidos.append(ch)

    if not expandidos:
        return None

    # Si es un único documento corto (<= top_k chunks), devolver sus chunks en orden de documento
    if len(mencionados) == 1 and len(expandidos) <= top_k:
        expandidos.sort(key=lambda c: c.chunk_index)
        return expandidos

    # Si supera top_k o hay varios documentos mencionados, priorizar los chunks con mayor relevancia híbrida
    expandidos.sort(key=lambda c: c.score, reverse=True)
    seleccion = expandidos[:top_k]
    if len(mencionados) == 1:
        seleccion.sort(key=lambda c: c.chunk_index)
    return seleccion


def _es_consulta_de_proceso(pregunta: str) -> bool:
    texto = _normalizar(pregunta)
    return any(palabra in texto for palabra in PALABRAS_PROCESO)


def _chunk_desde_punto(punto, coleccion: str, score: float) -> ChunkRecuperado:
    payload = punto.payload or {}
    return ChunkRecuperado(
        texto=str(payload.get("texto", "")),
        fuente=str(payload.get("fuente", "desconocido")),
        area_id=str(payload.get("area_id", "")),
        documento_id=str(payload.get("documento_id", "")),
        chunk_index=int(payload.get("chunk_index", 0)),
        score=score,
        coleccion=coleccion,
    )


def _expandir_documento_proceso(
    pregunta: str,
    resultados: list[ChunkRecuperado],
    seleccionados: list[ChunkRecuperado],
    top_k: int,
) -> list[ChunkRecuperado]:
    """Incluye el documento de proceso completo cuando la consulta lo pide.

    Un acta de proceso suele repartir sus etapas en varios chunks. Si la
    consulta pide explícitamente un proceso y el documento de proceso es
    competitivo frente al resto, se recuperan sus primeros chunks en orden
    para que el redactor no improvise las etapas que faltan.
    """
    if not resultados or not _es_consulta_de_proceso(pregunta):
        return seleccionados
    candidatos = [
        resultado for resultado in resultados
        if resultado.area_id == "proceso"
        or resultado.coleccion.startswith("proceso")
    ]
    if not candidatos:
        return seleccionados
    mejor = max(candidatos, key=lambda resultado: resultado.score)
    margen = _float_env("RAG_MARGEN_PROCESO", 0.05)
    if mejor.score < resultados[0].score - margen:
        return seleccionados

    terminos = _terminos_relevantes(pregunta)
    if not terminos:
        return seleccionados
    try:
        puntos = listar_chunks_documento(
            mejor.coleccion, mejor.documento_id, limite=64
        )
    except Exception:  # noqa: BLE001 - la expansión es opcional
        return seleccionados
    texto_documento = _normalizar(
        mejor.fuente + " " + " ".join(
            str((punto.payload or {}).get("texto", "")) for punto in puntos
        )
    )
    if not any(_coincide(termino, texto_documento) for termino in terminos):
        return seleccionados

    limite = max(_entero_env("RAG_MAX_CHUNKS_PROCESO", 4), 1)
    if top_k > 1:
        limite = min(limite, top_k - 1)
    puntos = puntos[:limite]
    expandidos = [
        _chunk_desde_punto(punto, mejor.coleccion, mejor.score)
        for punto in puntos
    ]
    claves = {
        (chunk.coleccion, chunk.documento_id, chunk.chunk_index)
        for chunk in expandidos
    }
    resto = [
        chunk for chunk in seleccionados
        if (chunk.coleccion, chunk.documento_id, chunk.chunk_index) not in claves
    ]
    return (expandidos + resto)[:top_k]


@lru_cache(maxsize=4)
def _colecciones_compatibles(dimension: int) -> list[str]:
    """Colecciones del modelo/dimensión actuales, opcionalmente por área."""
    sufijo = sufijo_coleccion(dimension)
    compatibles: list[str] = []
    for descripcion in client.get_collections().collections:
        if not descripcion.name.endswith(sufijo):
            continue
        try:
            if _dimension_coleccion(descripcion.name) == dimension:
                compatibles.append(descripcion.name)
        except Exception:  # noqa: BLE001 - una colección rota no debe tumbar la consulta
            continue
    return compatibles


def _seleccionar_diversos(
    resultados: list[ChunkRecuperado],
    top_k: int,
    max_por_documento: int,
) -> list[ChunkRecuperado]:
    """Limita cuántos fragmentos aporta un mismo documento.

    Sin este límite, un documento con muchos chunks (por ejemplo un proceso
    largo) desplaza a las actas individuales y la respuesta solo cubre una
    parte del proceso.
    """
    seleccion: list[ChunkRecuperado] = []
    por_documento: dict[str, int] = {}
    for resultado in resultados:
        if len(seleccion) >= top_k:
            break
        documento = resultado.documento_id or f"{resultado.coleccion}:{resultado.fuente}"
        if por_documento.get(documento, 0) >= max_por_documento:
            continue
        seleccion.append(resultado)
        por_documento[documento] = por_documento.get(documento, 0) + 1
    return seleccion


def recuperar_chunks(
    pregunta: str,
    area: str | None = None,
    top_k: int | None = None,
    score_threshold: float | None = None,
    token: str | None = None,
) -> list[ChunkRecuperado]:
    """Busca los fragmentos más relevantes para una pregunta.

    Si se indica `area`, busca solo en la colección de esa área. Si no, busca
    en todas las colecciones compatibles con el modelo y dimensión actuales.
    La selección final aplica una cuota por colección y un máximo de chunks
    por documento para evitar que un solo documento acapare el contexto.
    """
    pregunta = pregunta.strip()
    if not pregunta:
        return []

    if top_k is None:
        top_k = _entero_env("RAG_TOP_K", 5)
    if score_threshold is None:
        score_threshold = _float_env("RAG_SCORE_THRESHOLD", 0.2)
    if top_k <= 0:
        return []
    por_coleccion = max(_entero_env("RAG_POR_COLECCION", 4), 1)
    max_por_documento = max(_entero_env("RAG_MAX_POR_DOC", 2), 1)

    if not token:
        raise SesionExpiradaError(
            "Inicia sesión con GitHub para consultar los documentos."
        )

    vector = embeber_consulta(pregunta, token)
    dimension = len(vector)

    if area:
        try:
            area_normalizada = normalizar_area(area)
        except ValueError as exc:
            raise RetrievalError(str(exc)) from exc
        colecciones = [nombre_coleccion(area_normalizada, dimension)]
    else:
        try:
            colecciones = _colecciones_compatibles(dimension)
        except Exception as exc:  # noqa: BLE001 - dependencia externa
            raise RetrievalError(
                f"No se pudo consultar Qdrant: {exc}"
            ) from exc

    resultados: list[ChunkRecuperado] = []
    for coleccion in colecciones:
        try:
            if not client.collection_exists(coleccion):
                continue
            puntos = buscar_vectores(
                coleccion,
                vector,
                limite=top_k if area else por_coleccion,
                score_threshold=score_threshold,
            )
        except Exception as exc:  # noqa: BLE001 - dependencia externa
            raise RetrievalError(
                f"No se pudo buscar en la colección '{coleccion}': {exc}"
            ) from exc
        for punto in puntos:
            resultados.append(_chunk_desde_punto(punto, coleccion, float(punto.score)))

    resultados.sort(key=lambda resultado: resultado.score, reverse=True)
    especificos = _expandir_documento_especifico(pregunta, resultados, top_k)
    if especificos is not None:
        return especificos
    seleccionados = _seleccionar_diversos(resultados, top_k, max_por_documento)
    return _expandir_documento_proceso(pregunta, resultados, seleccionados, top_k)
