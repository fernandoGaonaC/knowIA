import re
import unicodedata
from dataclasses import dataclass, field
from app.core.config_local import obtener_llm

from app.rag.retrieval import ChunkRecuperado



FALLBACK = "No encontré esa información en los documentos disponibles."

_PALABRAS_VACIAS = {
    "para", "como", "este", "esta", "estos", "estas", "desde", "entre",
    "sobre", "cuando", "donde", "tiene", "tienen", "deben", "debe", "puede",
    "sera", "seran", "cada", "todo", "todos", "todas", "otro", "otra",
    "mas", "pero", "porque", "ademas", "solo", "sus", "del", "las", "los",
    "una", "unos", "unas", "que", "con", "por", "segun", "tras", "durante",
    "hacia", "despues", "antes", "proceso", "procesos", "acta", "actas",
    "segun", "cual", "cuales",
}


def _tokens_cita(texto: str) -> set[str]:
    descompuesto = unicodedata.normalize("NFKD", texto.lower())
    normalizado = "".join(
        caracter for caracter in descompuesto
        if not unicodedata.combining(caracter)
    )
    return {
        palabra
        for palabra in re.findall(r"[a-z0-9]+", normalizado)
        if len(palabra) >= 4 and palabra not in _PALABRAS_VACIAS
    }


def extraer_etapas(chunks: list[ChunkRecuperado]) -> str:
    """Extrae una lista limpia de etapas desde tablas Markdown del contexto."""
    etapas: dict[int, tuple[str, str, str]] = {}
    ultimo_nombre = ""
    for chunk in chunks:
        for linea in chunk.texto.splitlines():
            limpia = linea.strip()
            if not limpia.startswith("|"):
                continue
            celdas = [celda.strip() for celda in limpia.strip("|").split("|")]
            if not celdas:
                continue
            primera = celdas[0]
            if re.fullmatch(r"[-:\s]+", primera):
                continue
            coincidencia = re.match(r"^(\d+)\s*(.*)$", primera)
            numero = None
            nombre = ""
            if coincidencia:
                numero = int(coincidencia.group(1))
                nombre = coincidencia.group(2).strip()
            if numero is None:
                if primera and not primera.lower().startswith(
                    ("n.º", "n°", "compromiso", "riesgo", "indicador")
                ):
                    ultimo_nombre = primera
                continue
            if not nombre and len(celdas) > 1:
                # Tablas con columnas separadas: | 1 | Planificación | 5 días |
                candidato = celdas[1].strip()
                if (
                    candidato
                    and not re.fullmatch(r"[-:\s]+", candidato)
                    and not re.search(r"\d+\s*d[ií]as?", candidato, re.I)
                ):
                    nombre = candidato
            if not nombre:
                nombre = ultimo_nombre
            if not nombre:
                continue
            duracion = ""
            entregable = ""
            for celda in celdas[1:]:
                encontrado = re.search(r"(\d+)\s*d[ií]as?\s*(.*)", celda, re.I)
                if encontrado:
                    duracion = f"{encontrado.group(1)} días"
                    entregable = encontrado.group(2).strip()
                    break
            if duracion and numero not in etapas:
                etapas[numero] = (nombre, duracion, entregable)
            ultimo_nombre = nombre
    return "\n".join(
        f"{numero}. {nombre} — {duracion}"
        + (f" — {entregable}" if entregable else "")
        for numero, (nombre, duracion, entregable) in sorted(etapas.items())
    )


def _coincidencia(tokens: set[str], tokens_chunk: set[str]) -> float:
    if not tokens or not tokens_chunk:
        return 0.0
    return len(tokens & tokens_chunk) / len(tokens)


def _mejor_coincidencia(
    tokens: set[str], tokens_chunks: list[set[str]]
) -> tuple[int | None, float]:
    mejor_indice = None
    mejor_valor = 0.0
    for posicion, tokens_chunk in enumerate(tokens_chunks, start=1):
        valor = _coincidencia(tokens, tokens_chunk)
        if valor > mejor_valor:
            mejor_indice = posicion
            mejor_valor = valor
    return mejor_indice, mejor_valor


def anotar_citas(contenido: str, chunks: list[ChunkRecuperado]) -> str:
    """Añade [n] a las líneas factuales que coinciden con un chunk.

    También valida las citas que ya escribió el modelo: si una línea cita un
    fragmento sin relación léxica suficiente, la cita se descarta. Es una red
    de seguridad determinista para que las fuentes mostradas correspondan al
    contenido, incluso cuando el modelo cita de más.
    """
    if not chunks or not contenido:
        return contenido
    tokens_chunks = [_tokens_cita(chunk.texto) for chunk in chunks]
    lineas = contenido.splitlines()
    for indice, linea in enumerate(lineas):
        limpia = linea.strip()
        if not limpia:
            continue
        if limpia.startswith(("#", "```", "|", ">")):
            continue
        if re.fullmatch(r"[-=*_\s]+", limpia):
            continue
        if limpia.endswith(":"):
            continue
        tokens = _tokens_cita(limpia)
        if len(tokens) < 2:
            continue
        if limpia.startswith("**") and limpia.endswith("**"):
            continue

        mejor_indice, mejor_coincidencia = _mejor_coincidencia(
            tokens, tokens_chunks
        )
        citas = [int(numero) for numero in re.findall(r"\[(\d+)\]", limpia)]
        if citas:
            # Una cita fuera de rango se deja intacta para que
            # construir_respuesta la detecte y aplique el fallback.
            if any(not 1 <= numero <= len(chunks) for numero in citas):
                continue
            validas: list[int] = []
            for numero in dict.fromkeys(citas):
                respaldo = _coincidencia(tokens, tokens_chunks[numero - 1])
                if respaldo >= 0.2:
                    validas.append(numero)
                elif (
                    mejor_coincidencia >= 0.25
                    and numero != mejor_indice
                ):
                    # Hay un fragmento claramente mejor: la cita no se sostiene.
                    continue
                else:
                    # Sin evidencia suficiente para descartarla.
                    validas.append(numero)
            if validas:
                if validas != citas:
                    base = re.sub(r"\s*\[\d+\]", "", limpia).rstrip()
                    marcas = "".join(f" [{numero}]" for numero in validas)
                    lineas[indice] = base + marcas
                continue
            # Ninguna cita existente tiene respaldo: se eliminan y se intenta
            # asignar la mejor coincidencia real.
            limpia = re.sub(r"\s*\[\d+\]", "", limpia).rstrip()
            lineas[indice] = limpia
            tokens = _tokens_cita(limpia)
            if len(tokens) < 2:
                continue
            mejor_indice, mejor_coincidencia = _mejor_coincidencia(
                tokens, tokens_chunks
            )

        if mejor_indice is not None and mejor_coincidencia >= 0.25:
            lineas[indice] = limpia + f" [{mejor_indice}]"
    return "\n".join(lineas)


def es_fallback(contenido: str) -> bool:
    """Detecta el mensaje de no-encontrado, incluso con variaciones del LLM."""
    normalizado = " ".join((contenido or "").strip().lower().split())
    return (
        normalizado == FALLBACK.lower()
        or normalizado.startswith("no encontré esa información")
        or normalizado.startswith("no encontre esa informacion")
    )


class GenerationError(RuntimeError):
    """Error controlado al generar la respuesta."""


@dataclass
class Fuente:
    indice: int
    fuente: str
    area: str
    chunk_index: int
    score: float


@dataclass
class RespuestaRAG:
    respuesta: str
    fuentes: list[Fuente] = field(default_factory=list)


def _formatear_contexto(chunks: list[ChunkRecuperado]) -> str:
    bloques = []
    for indice, chunk in enumerate(chunks, start=1):
        bloques.append(
            f"[{indice}] Fuente: {chunk.fuente} | Área: {chunk.area_id} | "
            f"Fragmento: {chunk.chunk_index + 1}\n{chunk.texto.strip()}"
        )
    return "\n\n".join(bloques)


def _construir_prompt(pregunta: str, chunks: list[ChunkRecuperado]) -> str:
    contexto = _formatear_contexto(chunks)
    return (
        "Eres knowIA, un asistente que responde en español.\n"
        "Responde únicamente con la información del CONTEXTO.\n"
        "No inventes datos ni uses conocimiento externo.\n"
        f"Si el contexto no contiene la respuesta, responde exactamente: {FALLBACK}\n"
        "Cita cada afirmación con [1], [2], etc. según la fuente usada.\n\n"
        f"CONTEXTO:\n{contexto}\n\n"
        f"PREGUNTA: {pregunta}\n"
        "RESPUESTA:"
    )



def generar_respuesta(
    pregunta: str,
    chunks: list[ChunkRecuperado],
) -> RespuestaRAG:
    """Genera una respuesta fundamentada y devuelve solo las fuentes citadas."""
    if not chunks:
        return RespuestaRAG(respuesta=FALLBACK, fuentes=[])

    try:
        respuesta_llm = obtener_llm().invoke(_construir_prompt(pregunta, chunks))
        contenido = getattr(respuesta_llm, "content", respuesta_llm)
    except Exception as exc:  # noqa: BLE001 - dependencia externa
        raise GenerationError(
            f"No se pudo generar la respuesta con Ollama: {exc}"
        ) from exc

    return construir_respuesta(str(contenido), chunks)


def quitar_referencias(texto: str) -> str:
    """Elimina bloques de referencias; la UI muestra las fuentes aparte."""
    limpio = re.sub(
        r"\n*\s*(?:\*\*)?(?:Referencias|Fuentes)(?:\*\*)?\s*:?\s*\n"
        r"(?:[-=]{3,}\s*\n)?\s*"
        r"(?:[ \t]*[-*]?\s*\[\d+\][^\n]*\n?)+",
        "",
        texto or "",
        flags=re.IGNORECASE,
    )
    return limpio.strip() or texto


def construir_respuesta(contenido: str, chunks: list[ChunkRecuperado]) -> RespuestaRAG:
    """Asocia a la respuesta final solo las fuentes que el texto cita.

    Si el texto no cita ninguna fuente, o cita índices inexistentes, no se
    adjuntan fuentes: una respuesta sin cita no está fundamentada en el
    contexto recuperado y no debe presentarse como tal.
    """
    contenido = (contenido or "").strip()
    if not contenido or es_fallback(contenido) or not chunks:
        return RespuestaRAG(respuesta=FALLBACK, fuentes=[])

    fuentes = [
        Fuente(
            indice=indice,
            fuente=chunk.fuente,
            area=chunk.area_id,
            chunk_index=chunk.chunk_index,
            score=chunk.score,
        )
        for indice, chunk in enumerate(chunks, start=1)
    ]

    indices = [int(indice) for indice in re.findall(r"\[(\d+)\]", contenido)]
    if any(indice < 1 or indice > len(fuentes) for indice in indices):
        # Cita inventada: la respuesta no es verificable contra el contexto.
        return RespuestaRAG(respuesta=FALLBACK, fuentes=[])

    citados = set(indices)
    if not citados:
        return RespuestaRAG(respuesta=contenido, fuentes=[])

    fuentes = [fuente for fuente in fuentes if fuente.indice in citados]
    return RespuestaRAG(respuesta=contenido, fuentes=fuentes)
