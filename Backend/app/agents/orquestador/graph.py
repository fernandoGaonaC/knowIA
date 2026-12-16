import re
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import StateGraph, START, END
from app.agents.escritor.agent import (
    MENSAJE_ERROR as MENSAJE_ERROR_ESCRITOR,
    fabricar_escritor as agente_escritor,
)
from app.agents.Diseñador.agent import fabricar_agente_disenador as agente_disenador
from loguru import logger
from app.agents.orquestador.router import (
    clasificador,
    decidir_ruta_post_clasificador,
    decidir_ruta_post_consultor,
    decidir_ruta_post_escritor,
    historial_reciente,
)
from app.agents.orquestador.state import OrquestadorEstado
from app.rag.llm.llm_client import (
    FALLBACK,
    anotar_citas,
    es_fallback,
    extraer_etapas,
    quitar_referencias,
)
from app.rag.prompts.prompt_templates import construir_prompt, formatear_contexto
from app.rag.retrieval.retriever import recuperar_chunks
from app.services.metricas_consulta import medir_nodo

TIPOS_MERMAID = (
    "flowchart",
    "graph",
    "sequenceDiagram",
    "erDiagram",
    "classDiagram",
    "stateDiagram",
)

NOMBRES_INTERNOS = re.compile(
    r"\b(orquestador|clasificador|consultor|arquitecto|escritor|diseñador)\b",
    re.IGNORECASE,
)


def _mermaid_valido(codigo: str) -> bool:
    """Validación mínima de sintaxis Mermaid y de nombres internos.

    No sustituye a un parser completo, pero bloquea los errores observados en
    producción (aristas sin origen/destino, comillas o corchetes sin cerrar y
    nodos con nombres de agentes internos).
    """
    lineas = [linea.strip() for linea in codigo.splitlines() if linea.strip()]
    if not lineas or not lineas[0].startswith(TIPOS_MERMAID):
        return False
    if NOMBRES_INTERNOS.search(codigo):
        return False
    for linea in lineas[1:]:
        if re.match(r"^[-*]?\s*\[\d+\]", linea):
            return False
        if re.match(r"^(referencias|fuentes)\b", linea, re.IGNORECASE):
            return False
        if re.fullmatch(r"[-=]{3,}", linea):
            return False
        if linea.count('"') % 2:
            return False
        if linea.count("[") != linea.count("]"):
            return False
        if linea.count("(") != linea.count(")"):
            return False
        # Etiquetas con paréntesis deben ir entre comillas para que Mermaid parsee.
        if re.search(r'\[[^"\]]*[()][^"\]]*\]', linea):
            return False
        # Una arista no puede empezar la línea ni terminar en la flecha o en la etiqueta.
        if linea.startswith("-->") or linea.startswith("->"):
            return False
        if re.search(r"(-->|->)\s*$", linea):
            return False
        if re.search(r'-->\|[^|]*\|\s*$', linea):
            return False
    return True


def _limpiar_mermaid(codigo: str) -> str:
    """Quita cercas y referencias, y cita etiquetas que lo necesiten."""
    lineas = []
    for linea in codigo.splitlines():
        limpia = linea.strip()
        if limpia.startswith("```"):
            continue
        if re.match(r"^[-*]?\s*\[\d+\]", limpia):
            continue
        if re.match(r"^(referencias|fuentes)\b", limpia, re.IGNORECASE):
            continue
        if re.fullmatch(r"[-=]{3,}", limpia):
            continue
        lineas.append(linea)
    codigo = "\n".join(lineas).strip()
    # A[Pruebas (QA)] -> A["Pruebas (QA)"] y C{¿Cumple?} -> C{"¿Cumple?"}
    codigo = re.sub(
        r'(\b[A-Za-z_][\w]*)\[(?![\[(])([^\]"\n]+)\]',
        lambda m: f'{m.group(1)}["{m.group(2).strip()}"]',
        codigo,
    )
    codigo = re.sub(
        r'(\b[A-Za-z_][\w]*)\{(?![\[(])([^}"\n]+)\}',
        lambda m: f'{m.group(1)}{{"{m.group(2).strip()}"}}',
        codigo,
    )
    return codigo


def _quitar_duplicados_etapas(texto: str) -> str:
    """Elimina una segunda lista de etapas copiada literalmente del prompt.

    El redactor recibe una lista auxiliar limpia para no omitir etapas. Si
    además la copia tal cual después de su propia explicación, se conserva la
    primera aparición de cada número y se descarta la copia con formato
    "N. Nombre — X días — Entregable".
    """
    vistos: set[int] = set()
    salida: list[str] = []
    for linea in texto.splitlines():
        coincidencia = re.match(r"^\s*(?:#+\s*)?(?:\*\*)?(\d+)\.", linea)
        if coincidencia:
            numero = int(coincidencia.group(1))
            if numero in vistos and ("—" in linea or "días" in linea.lower()):
                continue
            vistos.add(numero)
        salida.append(linea)
    return "\n".join(salida)


COMPARACION = re.compile(
    r"\b(compara|comparaci[oó]n|diferencia|versus|vs\.?|frente a)\b",
    re.IGNORECASE,
)


def _pide_comparacion(estado: OrquestadorEstado) -> bool:
    pregunta = next(
        (
            mensaje.content
            for mensaje in reversed(estado["messages"])
            if mensaje.type == "human"
        ),
        "",
    )
    return bool(COMPARACION.search(str(pregunta)))


def _mermaid_desde_etapas(etapas: str) -> str:
    """Construye un flowchart determinista a partir de las etapas extraídas.

    Para procesos con tabla de etapas no hace falta otra llamada al modelo: el
    orden ya está en el contexto y así se evita que el diseñador divague o
    invente nodos.
    """
    nombres: list[str] = []
    for linea in etapas.splitlines():
        coincidencia = re.match(r"^\d+\.\s+(.+?)(?:\s+—\s+.*)?$", linea.strip())
        if not coincidencia:
            continue
        nombre = coincidencia.group(1).strip().replace('"', "'")
        nombre = nombre.replace("[", "(").replace("]", ")")
        if nombre.count("(") != nombre.count(")"):
            nombre = nombre.replace("(", "").replace(")", "")
        if nombre:
            nombres.append(nombre)
    if len(nombres) < 2:
        return ""
    lineas = ["flowchart TD"]
    for indice, nombre in enumerate(nombres, start=1):
        lineas.append(f'  E{indice}["{nombre}"]')
    for indice in range(1, len(nombres)):
        lineas.append(f"  E{indice} --> E{indice + 1}")
    return "\n".join(lineas)


def _generar_codigo_diagrama(disenador, contenido: str) -> str:
    """Invoca al diseñador y devuelve un diagrama válido o cadena vacía.

    Cualquier fallo del modelo (respuesta no estructurada, timeout, error del
    proveedor) se degrada a "sin diagrama" para no romper la respuesta de
    texto que ya se generó en el nodo escritor.
    """
    try:
        resultado = disenador.invoke(
            {"messages": [{"role": "user", "content": contenido}]}
        )
    except Exception as exc:  # noqa: BLE001 - el diagrama es opcional
        logger.bind(agente="disenador").warning(
            "No se pudo generar el diagrama: {}", exc
        )
        return ""

    codigo = getattr(resultado, "codigo_mermaid", None)
    if codigo is None and isinstance(resultado, dict):
        codigo = resultado.get("codigo_mermaid")
    codigo = _limpiar_mermaid(codigo or "")
    if not _mermaid_valido(codigo):
        logger.bind(agente="disenador").warning(
            "Diagrama descartado: Mermaid inválido o con nodos internos"
        )
        return ""
    return codigo


def construir_grafo(
    llm,
    checkpointer=None,
    llm_disenador=None,
    token: str | None = None,
):
    escritor = agente_escritor(llm)
    disenador = agente_disenador(llm_disenador or llm)

    clasificar_nodo = clasificador(llm)

    def entrada_agente(
        estado: OrquestadorEstado, contenido: str, *, pedir_citas: bool = True
    ) -> str:
        instruccion = ""
        if estado.get("es_proceso"):
            instruccion = (
                "Enumera todas las etapas del proceso que aparezcan en el "
                "Contenido, en orden y sin omitir ninguna. Si se incluye la "
                "lista ETAPAS DETECTADAS, úsala como fuente de verdad, sin "
                "dividir ni renumerar sus etapas, pero NO la copies "
                "literalmente en la respuesta. "
            )
        if pedir_citas:
            instruccion += (
                "Cada viñeta o párrafo factual debe terminar con su referencia [n]."
            )
        else:
            instruccion += (
                "Construye el diagrama solo con los pasos del Contenido y no "
                "incluyas citas [n] ni listas de referencias."
            )
        if pedir_citas and estado.get("es_proceso"):
            etapas = extraer_etapas(estado.get("chunks", []))
            if etapas:
                contenido = (
                    "ETAPAS DETECTADAS (fuente de verdad; no dividir ni "
                    f"renumerar):\n{etapas}\n\n{contenido}"
                )
        pregunta_original = next(
            (
                mensaje.content
                for mensaje in reversed(estado["messages"])
                if mensaje.type == "human"
            ),
            estado["messages"][-1].content,
        )
        return (
            f"Pregunta original: {pregunta_original}\n"
            f"Directriz: {estado['directriz_estilo']}\n"
            "Trabaja únicamente con el contenido proporcionado, sin inventar datos.\n\n"
            f"Historial reciente:\n{historial_reciente(estado)}\n\n"
            f"Contenido:\n{contenido}\n\n"
            f"{instruccion}"
        )

    @medir_nodo("condensar")
    def condensar_nodo(estado: OrquestadorEstado):
        """Convierte un seguimiento conversacional en una consulta autónoma."""
        pregunta = estado["messages"][-1].content
        historial = historial_reciente(estado)
        if not historial.strip():
            return {"consulta_busqueda": pregunta}
        try:
            respuesta = llm.invoke(
                [
                    SystemMessage(
                        content=(
                            "Reescribe únicamente la pregunta de seguimiento "
                            "como una consulta de búsqueda autónoma en español, "
                            "usando el historial. No respondas la pregunta. "
                            "Devuelve solo la consulta, sin comillas ni "
                            "explicación, con un máximo de 200 caracteres. Si "
                            "la pregunta ya es autónoma, devuélvela igual."
                        )
                    ),
                    HumanMessage(
                        content=(
                            f"HISTORIAL:\n{historial}\n\n"
                            f"PREGUNTA:\n{pregunta}"
                        )
                    ),
                ]
            )
            texto = str(getattr(respuesta, "content", respuesta) or "").strip()
        except Exception:  # noqa: BLE001 - la consulta original es un fallback válido
            texto = ""
        return {"consulta_busqueda": texto[:500] or pregunta}

    @medir_nodo("consultor")
    def consultor_nodo(estado: OrquestadorEstado):
        logger.bind(agente="consultor").log("AGENTE","Ejecutándose")

        pregunta = estado.get("consulta_busqueda") or estado["messages"][-1].content
        argumentos_busqueda = {"area": estado.get("area")}
        if token:
            argumentos_busqueda["token"] = token
        chunks = recuperar_chunks(pregunta, **argumentos_busqueda)
        if estado.get("es_proceso") and not _pide_comparacion(estado):
            # En preguntas de proceso, el documento de proceso es la fuente
            # autorizada. Evita que un chunk genérico de otra área se cuele
            # como cita en la respuesta.
            del_proceso = [
                chunk for chunk in chunks
                if chunk.area_id == "proceso"
                or chunk.coleccion.startswith("proceso__")
            ]
            if del_proceso:
                chunks = del_proceso
        if not chunks:
            return {
                "chunks": [],
                "resultado_consultor": FALLBACK,
                "messages": [AIMessage(content=FALLBACK)],
            }
        return {
            "chunks": chunks,
            "resultado_consultor": construir_prompt(pregunta, chunks),
        }

    @medir_nodo("escritor")
    def escritor_nodo(estado: OrquestadorEstado):
        logger.bind(agente="escritor").log("AGENTE", "Ejecutándose")
        contenido = formatear_contexto(estado.get("chunks", []))
        if not contenido:
            contenido = estado.get("resultado_consultor") or ""
        try:
            resultado = escritor.invoke(
                {"messages": [{"role": "user", "content": entrada_agente(estado, contenido)}]}
            )
        except Exception as exc:  # noqa: BLE001 - error controlado para el usuario
            logger.bind(agente="escritor").warning(
                "No se pudo invocar al escritor: {}", exc
            )
            return {
                "resultado_escritor": MENSAJE_ERROR_ESCRITOR,
                "messages": [AIMessage(content=MENSAJE_ERROR_ESCRITOR)],
            }
        salida = getattr(resultado, "content", resultado)
        texto_bruto = salida if isinstance(salida, str) else str(salida)
        texto = re.sub(
            r"```mermaid\b.*?```",
            "",
            texto_bruto,
            flags=re.DOTALL | re.IGNORECASE,
        ).strip()
        # No exponer etiquetas internas del prompt ni meta-comentarios.
        texto = re.sub(
            r"[^\n]*(?:ETAPAS DETECTADAS|ambas listas|listas coinciden|"
            r"lista auxiliar)[^\n]*\n?",
            "",
            texto,
            flags=re.IGNORECASE,
        ).strip()
        texto = _quitar_duplicados_etapas(texto).strip()
        if not texto or es_fallback(texto):
            texto = FALLBACK
        elif estado.get("chunks"):
            texto = anotar_citas(texto, estado["chunks"])
        return {
            "resultado_escritor": texto,
            "messages": [AIMessage(content=texto)],
        }

    @medir_nodo("disenador")
    def disenador_nodo(estado: OrquestadorEstado):
        logger.bind(agente="disenador").log("AGENTE", "Ejecutándose")
        texto = quitar_referencias(estado.get("resultado_escritor", ""))
        texto = re.sub(r"\s*\[\d+\]", "", texto)
        if not texto or es_fallback(texto):
            return {"resultado_diseñador": ""}
        if estado.get("es_proceso"):
            codigo = _mermaid_desde_etapas(
                extraer_etapas(estado.get("chunks", []))
            )
            if codigo:
                logger.bind(agente="disenador").log("AGENTE", "[AGENTE] Diagrama de proceso generado sin LLM")
                return {"resultado_diseñador": f"```mermaid\n{codigo}\n```"}
        resultado = _generar_codigo_diagrama(
            disenador,
            entrada_agente(estado, texto, pedir_citas=False),
        )
        if not resultado:
            return {"resultado_diseñador": ""}
        return {"resultado_diseñador": f"```mermaid\n{resultado}\n```"}

    grafo = StateGraph(OrquestadorEstado)

    grafo.add_node("clasificador", clasificar_nodo)
    grafo.add_node("condensar", condensar_nodo)
    grafo.add_node("consultor", consultor_nodo)
    grafo.add_node("disenador", disenador_nodo)
    grafo.add_node("escritor", escritor_nodo)

    grafo.add_edge(START, "clasificador")

    grafo.add_conditional_edges(
        "clasificador",
        decidir_ruta_post_clasificador,
        {"condensar": "condensar", "escritor": "escritor"},
    )

    grafo.add_edge("condensar", "consultor")

    grafo.add_conditional_edges(
        "consultor",
        decidir_ruta_post_consultor,
        {"escritor": "escritor", "end": END},
    )

    grafo.add_conditional_edges(
        "escritor",
        decidir_ruta_post_escritor,
        {"disenador": "disenador", "end": END},
    )

    grafo.add_edge("disenador", END)

    if checkpointer is None:
        checkpointer = MemorySaver(serde=JsonPlusSerializer(
            allowed_msgpack_modules=[("app.rag.retrieval.retriever", "ChunkRecuperado")]
        ))
    return grafo.compile(checkpointer=checkpointer)
