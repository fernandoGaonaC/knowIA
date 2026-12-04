import re
import unicodedata
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import obtener_config_rag

_config = obtener_config_rag()

text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=_config.chunking.chunk_size,
    chunk_overlap=_config.chunking.chunk_overlap,
    length_function=len,
)

ENCABEZADO_SECCION = re.compile(r"^\s*(?:#+\s*)?(\d+(?:\.\d+)?)\.\s+(.+?)\s*$")
SEPARADOR_TABLA = re.compile(r"^\s*\|(?:\s*[-:]+\s*\|)+\s*$")


def _normalizar_espacios(texto: str) -> str:
    return " ".join(texto.strip().split())


def extraer_metadatos_acta(texto: str) -> dict[str, str]:
    """Extrae metadatos del encabezado de un acta (número, aplicación, proceso, versión)."""
    meta: dict[str, str] = {}
    for linea in texto.splitlines()[:25]:
        limpia = _normalizar_espacios(linea.strip("| "))
        if not limpia:
            continue
        if "acta" not in meta:
            m_acta = re.search(r"\bActa\s+N\.?[º°o]?\s*([0-9]{1,4}-\d{4})\b", limpia, re.IGNORECASE)
            if m_acta:
                meta["acta"] = f"Acta N.º {m_acta.group(1)}"
        if "aplicacion" not in meta:
            m_app = re.search(r"\bAplicaci[oó]n:\s*([^\n|]+)", limpia, re.IGNORECASE)
            if m_app:
                meta["aplicacion"] = _normalizar_espacios(m_app.group(1))
        if "proceso" not in meta:
            m_proc = re.search(r"\bProceso:\s*([^\n|]+)", limpia, re.IGNORECASE)
            if m_proc:
                meta["proceso"] = _normalizar_espacios(m_proc.group(1))
        if "version" not in meta:
            m_ver = re.search(r"\bVersi[oó]n\s+entregada\s+(v?\d+(?:\.\d+)+)", limpia, re.IGNORECASE)
            if m_ver:
                meta["version"] = m_ver.group(1)
            else:
                m_ver_proc = re.search(r"\bVersi[oó]n\s+del\s+proceso\s+([0-9.]+)", limpia, re.IGNORECASE)
                if m_ver_proc:
                    meta["version"] = m_ver_proc.group(1)
    return meta


def _prefijo_contexto(meta: dict[str, str], seccion: str) -> str:
    partes: list[str] = []
    if meta.get("acta"):
        partes.append(meta["acta"])
    if meta.get("aplicacion"):
        partes.append(f"Aplicación: {meta['aplicacion']}")
    elif meta.get("proceso"):
        partes.append(f"Proceso: {meta['proceso']}")
    if meta.get("version"):
        partes.append(f"Versión: {meta['version']}")
    if seccion:
        partes.append(f"Sección: {seccion}")
    return f"[{' | '.join(partes)}]" if partes else ""


def _es_fragmento_huerfano(linea: str) -> bool:
    """Detecta fragmentos cortos de celda partida por PyMuPDF/MarkItDown antes o después de una fila."""
    limpia = linea.strip()
    if not limpia or limpia.startswith("|"):
        return False
    if ENCABEZADO_SECCION.match(limpia):
        return False
    if limpia.lower().startswith((
        "acta ", "aplicación:", "aplicacion:", "proceso:", "versión ", "version ",
        "responsable ", "modalidad ", "código del proceso", "codigo del proceso",
        "objetivo:", "documento simulado", "____", "entrega -", "dueña del proceso",
        "compromiso ", "autor ",
    )):
        return False
    # Filas completas sin pipes que empiezan por número (ej. "1 Bloqueo de chats...")
    if re.match(r"^\d+\s+\S+", limpia):
        return False
    # Filas de integrantes o cronograma sin pipes que terminan en estado/asistencia o fecha
    if re.search(r"\b(Completado|Pendiente|Presente|Ausente(?:\s*\(justificada\))?)\s*$", limpia):
        return False
    # Autor + comentario completo en una sola línea (ej. "Andrés Mora (QA) Se detectaron...")
    if re.match(r"^[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)+\s*\([^)]+\)\s+\S+", limpia):
        return False
    return len(limpia) <= 75


def normalizar_texto_documento(texto: str) -> str:
    """Reconstruye filas de tabla partidas en múltiples líneas por la extracción de PDF."""
    lineas_raw = [linea.rstrip() for linea in texto.splitlines()]
    # 1. Eliminar separadores de tabla repetitivos intermedios, conservando solo el que sigue a un encabezado
    sin_sep_redundantes: list[str] = []
    for linea in lineas_raw:
        if SEPARADOR_TABLA.match(linea):
            previa = sin_sep_redundantes[-1].strip() if sin_sep_redundantes else ""
            if any(
                enc in previa.lower()
                for enc in ("novedad", "etapa", "hito", "nombre", "autor", "indicador", "riesgo", "rol")
            ):
                sin_sep_redundantes.append(linea)
            continue
        sin_sep_redundantes.append(linea)

    # 2. Unir filas de tabla partidas de múltiples líneas (ej. Acta 06 etapas 4 y 5)
    compactadas: list[str] = []
    i = 0
    while i < len(sin_sep_redundantes):
        actual = sin_sep_redundantes[i].strip()
        if actual.startswith("|") and not SEPARADOR_TABLA.match(actual):
            celdas = [c.strip() for c in actual.strip("|").split("|")]
            # Si una fila con pipes tiene la primera celda vacía o es continuación de la celda anterior
            if (
                i + 1 < len(sin_sep_redundantes)
                and sin_sep_redundantes[i + 1].strip().startswith("|")
                and not SEPARADOR_TABLA.match(sin_sep_redundantes[i + 1].strip())
            ):
                sig_celdas = [c.strip() for c in sin_sep_redundantes[i + 1].strip().strip("|").split("|")]
                # Detectar patrón de fila partida en 2 o 3 renglones con pipes (como en Acta 06 etapas 4 y 5)
                if len(celdas) == len(sig_celdas) and (
                    not celdas[0] or not sig_celdas[0] or sig_celdas[0].islower() or re.fullmatch(r"\d+", sig_celdas[0])
                ):
                    combinadas = list(celdas)
                    j = i + 1
                    while j < len(sin_sep_redundantes):
                        cand = sin_sep_redundantes[j].strip()
                        if not cand.startswith("|") or SEPARADOR_TABLA.match(cand):
                            break
                        c_cand = [c.strip() for c in cand.strip("|").split("|")]
                        if len(c_cand) != len(combinadas):
                            break
                        # No fusionar si c_cand ya es una nueva fila numerada con su propio plazo/estado
                        if re.match(r"^\d+\b", c_cand[0]) and any(c for c in combinadas if re.search(r"\d+\s*d[ií]as|Completado|Pendiente", c)):
                            break
                        for k in range(len(combinadas)):
                            if c_cand[k]:
                                if re.fullmatch(r"\d+", c_cand[k]) and combinadas[k] and not re.match(r"^\d+", combinadas[k]):
                                    combinadas[k] = f"{c_cand[k]} {combinadas[k]}"
                                else:
                                    combinadas[k] = f"{combinadas[k]} {c_cand[k]}".strip()
                        j += 1
                        # Si ya completamos una fila con plazo o entregable y la siguiente empieza otro ítem, parar
                        if j < len(sin_sep_redundantes):
                            prox = sin_sep_redundantes[j].strip()
                            if prox.startswith("|"):
                                c_prox = [c.strip() for c in prox.strip("|").split("|")]
                                if c_prox and c_prox[0] and not c_prox[0].islower() and not re.fullmatch(r"\d+", c_prox[0]):
                                    break
                    compactadas.append("| " + " | ".join(combinadas) + " |")
                    i = j
                    continue
        compactadas.append(sin_sep_redundantes[i])
        i += 1

    # 3. Incorporar fragmentos huérfanos sin pipes antes/después de su fila correspondiente
    resultado: list[str] = []
    prefijo_pendiente = ""
    i = 0
    while i < len(compactadas):
        linea = compactadas[i].strip()
        if not linea:
            if resultado and resultado[-1] != "":
                resultado.append("")
            i += 1
            continue

        # Caso: Autor partido en 3 líneas (Autor / Comentario / (Área))
        if (
            i + 2 < len(compactadas)
            and re.match(r"^[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)+$", linea)
            and re.match(r"^\([^)]+\)$", compactadas[i + 2].strip())
        ):
            comentario = compactadas[i + 1].strip()
            area_autor = compactadas[i + 2].strip()
            resultado.append(f"{linea} {area_autor}: {comentario}")
            i += 3
            continue

        # Caso: Comentario antes de "Autor (Área)" y continuación después
        if (
            i + 2 < len(compactadas)
            and re.match(r"^[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)+\s*\([^)]+\)$", compactadas[i + 1].strip())
            and _es_fragmento_huerfano(compactadas[i + 2].strip())
        ):
            autor = compactadas[i + 1].strip()
            comentario = f"{linea} {compactadas[i + 2].strip()}".strip()
            resultado.append(f"{autor}: {comentario}")
            i += 3
            continue

        if ENCABEZADO_SECCION.match(linea):
            if prefijo_pendiente and resultado:
                resultado[-1] = f"{resultado[-1]} {prefijo_pendiente}".strip()
                prefijo_pendiente = ""
            resultado.append(linea)
            i += 1
            continue

        if _es_fragmento_huerfano(linea):
            prefijo_pendiente = f"{prefijo_pendiente} {linea}".strip()
            i += 1
            continue

        if prefijo_pendiente:
            if linea.startswith("|"):
                celdas = [c.strip() for c in linea.strip("|").split("|")]
                if celdas:
                    sufijo = ""
                    if i + 1 < len(compactadas) and _es_fragmento_huerfano(compactadas[i + 1].strip()):
                        sufijo = compactadas[i + 1].strip()
                        i += 1
                    texto_envuelto = f"{prefijo_pendiente} {sufijo}".strip()
                    if re.fullmatch(r"\d+", celdas[0]):
                        celdas[0] = f"{celdas[0]} {texto_envuelto}"
                    elif len(celdas) > 1 and not celdas[1]:
                        celdas[1] = texto_envuelto
                    else:
                        celdas[0] = f"{celdas[0]} ({texto_envuelto})"
                    linea = "| " + " | ".join(celdas) + " |"
            else:
                linea = f"{prefijo_pendiente} {linea}".strip()
            prefijo_pendiente = ""

        resultado.append(linea)
        i += 1

    if prefijo_pendiente:
        resultado.append(prefijo_pendiente)

    return "\n".join(resultado)


def _dividir_por_secciones(texto: str) -> list[tuple[str, str]]:
    """Separa un documento en (nombre_seccion, contenido_seccion) respetando encabezados numerados."""
    lineas = texto.splitlines()
    secciones: list[tuple[str, list[str]]] = [("Encabezado general", [])]
    seccion_actual = "Encabezado general"

    for linea in lineas:
        limpia = linea.strip()
        # Ignorar cabeceras de página repetidas a mitad de documento si ya tenemos secciones
        if len(secciones) > 1 and limpia in (
            "ACTA DE FORMALIZACIÓN DE PROCESO",
            "ACTA DE ENTREGA DE ACTUALIZACIÓN",
        ):
            continue
        m_sec = ENCABEZADO_SECCION.match(limpia)
        # Evitar confundir filas numeradas ("1. Recepción | R | I...") con encabezados de sección
        if m_sec and "|" not in limpia and len(limpia) <= 90:
            palabras_fila = ("completado", "pendiente", "presente", "ausente", "alta", "media", "baja")
            if not any(limpia.lower().endswith(p) for p in palabras_fila):
                seccion_actual = f"{m_sec.group(1)}. {_normalizar_espacios(m_sec.group(2))}"
                secciones.append((seccion_actual, [linea]))
                continue
        secciones[-1][1].append(linea)

    return [
        (nombre, "\n".join(contenido).strip())
        for nombre, contenido in secciones
        if "\n".join(contenido).strip()
    ]


def cortadorDocumento(texto: str) -> list[str]:
    """Divide el documento en chunks coherentes por sección, sin cortar tablas cortas y con prefijo contextual."""
    if not texto or not texto.strip():
        return []

    normalizado = normalizar_texto_documento(texto)
    meta = extraer_metadatos_acta(normalizado)
    secciones = _dividir_por_secciones(normalizado)

    # Si no se detectaron secciones numeradas, usar el splitter clásico
    if len(secciones) <= 1:
        return text_splitter.split_text(normalizado)

    encabezado_base = secciones[0][1]
    chunks: list[str] = []
    max_chars = _config.chunking.max_chars

    bloque_actual = encabezado_base
    secciones_bloque: list[str] = [secciones[0][0]]

    for nombre_sec, contenido_sec in secciones[1:]:
        candidato = f"{bloque_actual}\n\n{contenido_sec}".strip() if bloque_actual else contenido_sec
        if len(candidato) <= max_chars:
            bloque_actual = candidato
            secciones_bloque.append(nombre_sec)
            continue

        if bloque_actual:
            etiqueta = ", ".join(s for s in secciones_bloque if s != "Encabezado general") or "Encabezado general"
            prefijo = _prefijo_contexto(meta, etiqueta)
            chunks.append(f"{prefijo}\n{bloque_actual}".strip() if prefijo else bloque_actual)

        # Si una sola sección supera max_chars, partirla por líneas conservando el prefijo y el título de sección
        if len(contenido_sec) > max_chars:
            sub_chunks = text_splitter.split_text(contenido_sec)
            prefijo = _prefijo_contexto(meta, nombre_sec)
            for sub in sub_chunks:
                cuerpo = sub if sub.startswith(nombre_sec) else f"{nombre_sec}\n{sub}"
                chunks.append(f"{prefijo}\n{cuerpo}".strip() if prefijo else cuerpo)
            bloque_actual = ""
            secciones_bloque = []
        else:
            bloque_actual = contenido_sec
            secciones_bloque = [nombre_sec]

    if bloque_actual:
        etiqueta = ", ".join(s for s in secciones_bloque if s != "Encabezado general") or "Encabezado general"
        prefijo = _prefijo_contexto(meta, etiqueta)
        chunks.append(f"{prefijo}\n{bloque_actual}".strip() if prefijo else bloque_actual)

    return chunks
