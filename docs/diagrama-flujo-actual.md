# Diagrama de flujo actual del proyecto knowIA

**Fecha:** 2026-12-07  
**Alcance:** estado actual del código tras la limpieza de agentes y el arreglo del diseñador (T-02).  
**Incluye:** rutas de API, agentes activos, grafo LangGraph, RAG, ingesta documental, modelo de lenguaje, estado y persistencia.

**Leyenda**

| Color | Significado |
|---|---|
| Azul | Cliente (Next.js) |
| Morado | API / servicios FastAPI |
| Verde | Agente o nodo del grafo |
| Amarillo | Modelo de lenguaje y SDK |
| Rosa | Componentes RAG |
| Gris | Estado, checkpointer y métricas |
| Cian | Componentes externos o de autenticación |

---

## 1. Diagrama general

```mermaid
flowchart TB
    classDef ui fill:#e3f2fd,stroke:#1565c0,color:#0d47a1
    classDef api fill:#ede7f6,stroke:#4527a0,color:#311b92
    classDef agent fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20
    classDef llm fill:#fff8e1,stroke:#f9a825,color:#7f6000
    classDef rag fill:#fce4ec,stroke:#ad1457,color:#880e4f
    classDef state fill:#eceff1,stroke:#455a64,color:#263238
    classDef ext fill:#e0f7fa,stroke:#00838f,color:#006064

    subgraph CLIENTES["Cliente"]
        direction TB
        UI["Next.js<br/>página de chat"]
        UIDOC["Next.js<br/>carga de documentos"]
    end

    subgraph AUTH["Autenticación GitHub"]
        direction TB
        OAUTH["/auth/github/login<br/>/auth/github/callback"]
        COOKIE["Cookie gh_session_token"]
    end

    subgraph INGESTA["Ingesta documental"]
        direction TB
        DOCAPI["POST /documentos"]
        MARKIT["MarkItDown<br/>PDF · DOCX · TXT · MD"]
        CHUNKER["chunker.py<br/>RecursiveCharacterTextSplitter"]
        EMBED["OllamaEmbeddings<br/>nomic-embed-text · 768d"]
        QDWRITE["Qdrant<br/>colección por área"]
        BOOT["startup_bootstrap<br/>ingesta automática si Qdrant está vacío"]
    end

    subgraph API["FastAPI"]
        direction TB
        WS["WebSocket /chat/ws<br/>ruta usada por la UI"]
        HTTP["POST /chat<br/>ruta no usada por la UI"]
    end

    subgraph RUTAWS["Ruta WebSocket · LangGraph"]
        direction TB
        STREAM["consultar_stream<br/>lock por thread_id"]
        CACHE["obtener_grafo<br/>lru_cache maxsize 8"]
        GRAPH["A0 · Orquestador<br/>StateGraph"]
        CLAS["A1 · Clasificador<br/>with_structured_output TipoRespuesta"]
        COND["A2 · Condensador<br/>reescribe la consulta con historial"]
        CONS["A3 · Consultor<br/>recuperación determinista"]
        ESCR["A4 · Escritor<br/>create_agent tools=[]"]
        DIS["A5 · Diseñador<br/>with_structured_output DiagramaMermaid"]
        MERMAID["_mermaid_desde_etapas<br/>ruta determinista"]
        VALID["_limpiar_mermaid<br/>_mermaid_valido"]
        FIN["END<br/>estado final del grafo"]
        OUT["_construir_salida<br/>texto + diagrama + fuentes"]
    end

    subgraph RUTAHTTP["Ruta HTTP · SDK Copilot"]
        direction TB
        COP["consultar_copilot<br/>sesión aislada por token"]
        SESS["CopilotClient.create_session<br/>tools + available_tools"]
        AGCOP["A6 · Agente Copilot SDK<br/>define_tool buscar_documentos_rag"]
    end

    subgraph RAG["RAG compartido"]
        direction TB
        RET["recuperar_chunks"]
        QD["Qdrant"]
        OLL["Ollama embeddings"]
        CHUNKS["ChunkRecuperado[]"]
    end

    subgraph MODELO["Modelo de lenguaje"]
        direction TB
        LLM["ChatGitHubCopilot<br/>BaseChatModel"]
        SDK["GitHub Copilot SDK<br/>claude-sonnet-4.5"]
    end

    subgraph ESTADO["Estado y observabilidad"]
        direction TB
        STATE["OrquestadorEstado<br/>messages · chunks · flags · resultados"]
        CKPT["MemorySaver<br/>JsonPlusSerializer"]
        MET["metricas_consulta<br/>JSONL"]
    end

    OAUTH --> COOKIE
    COOKIE -.->|"token"| WS
    COOKIE -.->|"token"| HTTP

    UI --> WS
    UI --> UIDOC
    UIDOC --> DOCAPI
    DOCAPI --> MARKIT
    MARKIT --> CHUNKER
    CHUNKER --> EMBED
    EMBED --> QDWRITE
    QDWRITE -.-> QD
    BOOT --> CHUNKER

    WS --> STREAM
    STREAM --> CACHE
    CACHE --> GRAPH
    GRAPH --> CLAS
    CLAS -->|"necesita_rag = true"| COND
    CLAS -->|"necesita_rag = false"| ESCR
    COND --> CONS
    CONS -->|"con chunks"| ESCR
    CONS -->|"sin chunks o FALLBACK"| FIN
    ESCR -->|"pide_diagrama o es_proceso"| DIS
    ESCR -->|"sin diagrama"| FIN
    DIS -->|"es_proceso con etapas"| MERMAID
    DIS -->|"resto de casos"| LLM
    MERMAID --> FIN
    LLM -->|"respuesta del diseñador"| VALID
    VALID --> FIN
    FIN --> OUT
    OUT -->|"answer + sources"| WS

    CLAS --> LLM
    COND --> LLM
    ESCR --> LLM
    LLM --> SDK

    CONS --> RET
    RET --> QD
    OLL --> RET
    QD --> CHUNKS
    CHUNKS --> CONS

    UI --> HTTP
    HTTP --> COP
    COP --> SESS
    SESS --> AGCOP
    AGCOP --> RET
    SESS -->|"respuesta final"| COP
    COP -->|"RespuestaRAG"| HTTP
    HTTP -->|"answer + sources"| UI

    GRAPH -.-> STATE
    STATE -.-> CKPT
    STREAM -.-> MET

    class UI,UIDOC ui
    class WS,HTTP,STREAM,CACHE,OUT api
    class GRAPH,CLAS,COND,CONS,ESCR,DIS,MERMAID,VALID,AGCOP agent
    class LLM,SDK llm
    class RET,QD,OLL,CHUNKS,CHUNKER,EMBED rag
    class STATE,CKPT,MET state
    class OAUTH,COOKIE,COP,SESS,MARKIT,QDWRITE,BOOT ext
```

---

## 2. Inventario de agentes activos

| ID | Agente | Archivo | Construcción | ¿Usa herramientas? | Dónde se ejecuta |
|---|---|---|---|---|---|
| **A0** | Orquestador | `app/agents/orquestador/graph.py` | `StateGraph(OrquestadorEstado)` + `MemorySaver` | No | Ruta WebSocket |
| **A1** | Clasificador | `app/agents/orquestador/router.py` | `llm.with_structured_output(TipoRespuesta)` | No | Nodo `clasificador` |
| **A2** | Condensador | `app/agents/orquestador/graph.py` | `llm.invoke(...)` con historial | No | Nodo `condensar` |
| **A3** | Consultor | `app/agents/orquestador/graph.py` | `recuperar_chunks()` determinista | No | Nodo `consultor` |
| **A4** | Escritor | `app/agents/escritor/agent.py` | `create_agent(model, tools=[])` | No | Nodo `escritor` |
| **A5** | Diseñador | `app/agents/Diseñador/agent.py` | `llm.with_structured_output(DiagramaMermaid)` | No | Nodo `disenador` |
| **A6** | Agente Copilot SDK | `app/services/chat_copilot.py` + `app/agents/copilot_tool.py` | `CopilotClient.create_session(tools=...)` | **Sí** (`buscar_documentos_rag`) | Ruta HTTP `POST /chat` |

> A2 y A3 son nodos del grafo más que agentes autónomos. Se incluyen porque participan en la toma de decisiones y en la recuperación de contexto.

---

## 3. Recorrido de una consulta por WebSocket

```text
UI → /chat/ws → consultar_stream → obtener_grafo → StateGraph
  → A1 Clasificador
      ├─ necesita_rag = true  → A2 Condensador → A3 Consultor → A4 Escritor
      └─ necesita_rag = false → A4 Escritor
  → A4 Escritor
      ├─ pide_diagrama o es_proceso → A5 Diseñador
      └─ sin diagrama               → END
  → A5 Diseñador
      ├─ es_proceso con etapas → _mermaid_desde_etapas (sin LLM)
      ├─ resto de casos        → with_structured_output(DiagramaMermaid)
      └─ error o Mermaid inválido → se conserva solo el texto
  → END → _construir_salida → answer + sources → UI
```

## 4. Hechos clave del estado actual

1. **Una sola ruta para la UI:** el frontend usa `WebSocket /chat/ws`; `POST /chat` sigue disponible pero no lo consume la interfaz.
2. **Un grafo por token:** `obtener_grafo` está cacheado con `lru_cache(maxsize=8)`.
3. **Persistencia volátil:** el checkpointer es `MemorySaver`; el historial se pierde al reiniciar o al cambiar de worker (deuda T-09).
4. **Sin agentes muertos:** `Arquitecto`, `consultor/agent.py` y `tools/` fueron retirados.
5. **Herramientas reales solo en la ruta HTTP/SDK:** A6 usa `define_tool` y `available_tools`; los agentes LangGraph no usan `bind_tools`.
6. **Diseñador estable:** A5 ya no usa `ToolStrategy`; cualquier fallo del modelo se degrada a «sin diagrama» sin romper la respuesta de texto.
7. **RAG compartido:** ambas rutas recuperan de Qdrant usando embeddings locales de Ollama.
8. **Ingesta:** `POST /documentos` convierte con MarkItDown, divide con `RecursiveCharacterTextSplitter`, embebe con Ollama y escribe en Qdrant; `startup_bootstrap` puede reingestar `.md` locales al arrancar.

---

## 5. Validación

El bloque Mermaid de este documento se validó con **Mermaid 12.3.0** (la versión del frontend) y usa únicamente sintaxis soportada: `flowchart TB`, `subgraph`, etiquetas entre comillas y `classDef`.
