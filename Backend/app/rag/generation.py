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


_ETAPA_EN_LISTA = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:\*\*)?(\d{1,2})[.)]\s+(.{3,90}?)(?:\*\*)?\s*$"
)


def _es_chunk_de_proceso(chunk: ChunkRecuperado) -> bool:
    return chunk.area_id == "proceso" or chunk.coleccion.startswith("proceso")


def _etapas_en_lista(texto: str) -> dict[int, str]:
    """Detecta etapas escritas como lista numerada ("1. Requerimiento").

    Las actas de proceso usan este formato en lugar de tablas, así que sin
    este paso no se detecta ninguna etapa y no se puede dibujar el flujo.
    """
    etapas: dict[int, str] = {}
    for linea in texto.splitlines():
        limpia = linea.strip()
        if not limpia or limpia.startswith("|"):
            continue
        coincidencia = _ETAPA_EN_LISTA.match(limpia)
        if not coincidencia:
            continue
        numero = int(coincidencia.group(1))
        nombre = coincidencia.group(2).strip().rstrip(".:;")
        if not nombre or nombre.lower().startswith(("fuente", "referencia", "http")):
            continue
        etapas.setdefault(numero, nombre)
    return etapas


def extraer_etapas(chunks: list[ChunkRecuperado]) -> str:
    """Extrae una lista limpia de etapas desde tablas o listas del contexto."""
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
            responsable = ""
            duracion = ""
            entregable = ""
            for idx_celda, celda in enumerate(celdas[1:], start=1):
                encontrado = re.search(r"(\d+)\s*d[ií]as?\s*(.*)", celda, re.I)
                if encontrado:
                    duracion = f"{encontrado.group(1)} días"
                    entregable = encontrado.group(2).strip()
                    # Buscar responsable en la celda previa no vacía
                    for previa in reversed(celdas[1:idx_celda]):
                        if previa and not re.fullmatch(r"[-:\s]+", previa):
                            responsable = previa.strip()
                            break
                    break
            if duracion and numero not in etapas:
                etapas[numero] = (nombre, duracion, entregable)
            ultimo_nombre = nombre

    # Los documentos de proceso describen sus etapas como lista numerada
    # ("1. Requerimiento"), no como tabla. Sin este paso no se detectan y el
    # diagrama del proceso nunca se llega a construir. Solo se usa cuando la
    # tabla no aportó etapas, para no mezclar secciones del documento con
    # etapas del flujo.
    if len(etapas) < 2:
        for chunk in chunks:
            if not _es_chunk_de_proceso(chunk):
                continue
            for numero, nombre in _etapas_en_lista(chunk.texto).items():
                etapas.setdefault(numero, (nombre, "", ""))

    return "\n".join(
        f"{numero}. {nombre}"
        + (f" — {duracion}" if duracion else "")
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


def _es_fila_encabezado_o_separador_tabla(limpia: str) -> bool:
    if not limpia.startswith("|"):
        return False
    celdas = [c.strip() for c in limpia.strip("|").split("|")]
    if not celdas:
        return True
    if all(re.fullmatch(r"[-:\s]*", c) for c in celdas):
        return True
    primera = celdas[0].lower()
    if primera in ("n.º", "n°", "n.º novedad", "n.º etapa", "hito", "nombre", "autor", "indicador", "riesgo", "rol", "compromiso", "campo", "elemento", "tipo"):
        return True
    return False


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
        if limpia.startswith(("#", "```", ">")):
            continue
        if limpia.startswith("|"):
            if _es_fila_encabezado_o_separador_tabla(limpia):
                continue
        if re.fullmatch(r"[-=*_\s]+", limpia):
            continue
        # Descartar viñetas vacías tipo "* [1]" o "- [2]" o líneas de cabecera copiadas del prompt
        if re.fullmatch(r"[-*+]\s*(?:\[\d+\]\s*)+", limpia):
            lineas[indice] = ""
            continue
        if re.match(r"^(?:\[\d+\]\s*)?Fuente:\s+\S+\s*\|\s*Área:\s+", limpia, re.IGNORECASE):
            lineas[indice] = ""
            continue
        if limpia.endswith(":"):
            continue
        tokens = _tokens_cita(limpia)
        if len(tokens) < 2:
            continue
        if limpia.startswith("**") and limpia.endswith("**"):
            continue

        es_afirmacion_negativa = bool(
            re.match(
                r"^(?:[-*+]\s*)?(?:no\s+se\s+(?:menciona|especifica|encontr[oó]|proporciona|dispone|indica)|"
                r"\(?no\s+se\s+especifica)",
                limpia,
                re.IGNORECASE,
            )
        )

        mejor_indice, mejor_coincidencia = _mejor_coincidencia(
            tokens, tokens_chunks
        )
        # Normalizar citas múltiples tipo "[1, 2]" a "[1] [2]"
        limpia = re.sub(
            r"\[(\d+(?:\s*,\s*\d+)+)\]",
            lambda m: " ".join(f"[{n.strip()}]" for n in m.group(1).split(",")),
            limpia,
        )
        citas = [int(numero) for numero in re.findall(r"\[(\d+)\]", limpia)]
        if citas:
            # Una cita fuera de rango se deja intacta para que
            # construir_respuesta la detecte y aplique el fallback.
            if any(not 1 <= numero <= len(chunks) for numero in citas):
                continue
            if es_afirmacion_negativa:
                # Las afirmaciones de ausencia de información no deben citar un chunk espurio
                base = re.sub(r"\s*\[\d+\]", "", limpia).rstrip()
                lineas[indice] = base
                continue
            validas: list[int] = []
            for numero in dict.fromkeys(citas):
                respaldo = _coincidencia(tokens, tokens_chunks[numero - 1])
                if respaldo >= 0.2 and (
                    mejor_indice is None
                    or numero == mejor_indice
                    or respaldo >= mejor_coincidencia - 0.15
                ):
                    validas.append(numero)
                elif (
                    mejor_coincidencia >= 0.25
                    and numero != mejor_indice
                ):
                    # Hay un fragmento claramente mejor: la cita no se sostiene.
                    continue
                elif respaldo >= 0.15:
                    validas.append(numero)
            if validas:
                if validas != citas:
                    base = re.sub(r"\s*\[\d+\]", "", limpia).rstrip()
                    if base.startswith("|") and base.endswith("|"):
                        lineas[indice] = base[:-1].rstrip() + "".join(f" [{n}]" for n in validas) + " |"
                    else:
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

        if not es_afirmacion_negativa and mejor_indice is not None and mejor_coincidencia >= 0.25:
            if limpia.startswith("|") and limpia.endswith("|"):
                lineas[indice] = limpia[:-1].rstrip() + f" [{mejor_indice}] |"
            else:
                lineas[indice] = limpia + f" [{mejor_indice}]"
    return "\n".join(linea for linea in lineas if linea is not None)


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
    token: str | None = None,
) -> RespuestaRAG:
    """Genera una respuesta fundamentada y devuelve solo las fuentes citadas."""
    if not chunks:
        return RespuestaRAG(respuesta=FALLBACK, fuentes=[])

    try:
        respuesta_llm = obtener_llm(token).invoke(_construir_prompt(pregunta, chunks))
        contenido = getattr(respuesta_llm, "content", respuesta_llm)
    except Exception as exc:  # noqa: BLE001 - dependencia externa
        raise GenerationError(
            f"No se pudo generar la respuesta con GitHub Models: {exc}"
        ) from exc

    return construir_respuesta(str(contenido), chunks)


def quitar_referencias(texto: str) -> str:
    """Elimina bloques de referencias; la UI muestra las fuentes aparte."""
    limpio = re.sub(
        r"\n*\s*(?:\*\*)?(?:Referencias?|Fuentes?)(?:\*\*)?\s*:?\s*(?:\[\d+\][^\n]*)?\n?"
        r"(?:[-=]{3,}\s*\n)?\s*"
        r"(?:[ \t]*[-*]?\s*(?:\[\d+\]|Fuente:)[^\n]*\n?)*",
        "",
        texto or "",
        flags=re.IGNORECASE,
    )
    limpio = re.sub(
        r"\n?[ \t]*(?:\[\d+\]\s*)?Fuente:\s+[^\n]+\|\s*Área:\s+[^\n]+",
        "",
        limpio,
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
