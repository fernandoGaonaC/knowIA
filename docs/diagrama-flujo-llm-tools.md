# Diagrama de flujo — LLM, agentes y tool calling en knowIA

**Fecha:** 2026-12-07  
**Objetivo:** visualizar el flujo real de una consulta, los dos caminos de generación (LangGraph y SDK de Copilot) y dónde queda el límite de `bind_tools` con el adaptador actual.

> **Actualización (T-02 aplicado):** el diseñador ya no usa `ToolStrategy`. Ahora genera el diagrama con `llm.with_structured_output(DiagramaMermaid)` y el nodo del grafo degrada a “sin diagrama” ante cualquier fallo. Los diagramas de este documento se actualizaron para reflejar ese estado; la sección 5 conserva la referencia histórica del problema.

**Leyenda**

| Color | Significado |
|---|---|
| Verde | Camino que funciona |
| Rojo | Punto de fallo actual |
| Amarillo | Comportamiento parcial o dependiente de condiciones |
| Azul | Componente externo o proveedor |
| Morado | Configuración / estado |

---

## 1. Mapa completo de arquitectura y puntos de fallo

```mermaid
flowchart TB
    classDef ok fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20
    classDef fail fill:#ffebee,stroke:#c62828,color:#b71c1c
    classDef warn fill:#fff8e1,stroke:#f9a825,color:#7f6000
    classDef ext fill:#e3f2fd,stroke:#1565c0,color:#0d47a1
    classDef cfg fill:#f3e5f5,stroke:#6a1b9a,color:#4a148c

    subgraph CLIENTES["Clientes"]
        direction TB
        UI["Frontend Next.js<br/>pagina de chat"]
        WS["WebSocket /chat/ws<br/>ruta usada por la UI"]
        HTTP["POST /chat<br/>ruta no usada por la UI"]
    end

    subgraph WSFLOW["Ruta WebSocket - LangGraph"]
        direction TB
        APIWS["api/chat.py<br/>websocket_endpoint"]
        STREAM["services/consulta.py<br/>consultar_stream"]
        CACHE["obtener_grafo token<br/>lru_cache maxsize 8"]
        GRAPH["StateGraph<br/>OrquestadorEstado"]
        CLAS["clasificador<br/>with_structured_output"]
        COND["condensar<br/>reescribe la consulta"]
        CONS["consultor<br/>recuperar_chunks determinista"]
        ESCR["escritor<br/>create_agent tools vacio"]
        DIS["disenador<br/>with_structured_output"]
        MERMAID["limpieza y validacion<br/>Mermaid"]
    end

    subgraph LAYER["Capa LangChain"]
        direction TB
        MODEL["ChatGitHubCopilot<br/>BaseChatModel"]
        WSO["with_structured_output<br/>JSON en prompt<br/>NO tool calling"]
        AGENT["create_agent<br/>bucle modelo - tools - modelo"]
        BIND["bind_tools<br/>heredado de BaseChatModel"]
        FAILBIND["NotImplementedError<br/>bind_tools no implementado"]
        NOTOOLS["create_session sin tools<br/>config_local.py"]
    end

    subgraph HTTPFLOW["Ruta HTTP - SDK Copilot"]
        direction TB
        APIHTTP["api/chat.py<br/>chat_endpoint"]
        COP["services/chat_copilot.py<br/>consultar_copilot"]
        CLIENT["CopilotClient<br/>create_session"]
        TOOL["copilot_tool.py<br/>define_tool buscar_documentos_rag"]
        SESS["sesion SDK con tools<br/>available_tools"]
    end

    subgraph RAG["RAG compartido"]
        direction TB
        RET["recuperar_chunks"]
        QD["Qdrant"]
        OLL["Ollama embeddings<br/>nomic-embed-text"]
        CHUNKS["ChunkRecuperado"]
    end

    subgraph STATE["Estado y configuracion"]
        direction TB
        MEM["MemorySaver<br/>memoria volatil"]
        MET["metricas_consulta<br/>JSONL"]
        ENV["Backend/.env<br/>COPILOT_MODEL - LLM_TIMEOUT"]
    end

    UI --> WS --> APIWS --> STREAM --> CACHE --> GRAPH
    GRAPH --> CLAS
    CLAS -->|"necesita_rag = true"| COND --> CONS
    CONS -->|"hay chunks"| ESCR
    CONS -->|"sin chunks o FALLBACK"| FIN
    CLAS -->|"necesita_rag = false"| ESCR
    CONS --> RET --> QD
    OLL --> RET
    QD --> CHUNKS
    ESCR -->|"pide_diagrama o es_proceso"| DIS
    ESCR -->|"sin diagrama"| FIN["Respuesta final<br/>texto + fuentes"]
    DIS -->|"proceso con etapas"| MERMAID --> FIN
    DIS -->|"diagrama libre o sin etapas"| WSO

    CLAS --> WSO
    ESCR -->|"create_agent tools vacio"| AGENT
    AGENT -.-> MODEL
    MODEL -.-> BIND
    BIND -.->|"solo si se pasan tools"| FAILBIND
    MODEL -.-> NOTOOLS

    UI --> HTTP --> APIHTTP --> COP --> CLIENT --> SESS
    SESS --> TOOL --> RET
    SESS -->|"respuesta final"| FIN2["Respuesta final<br/>sin memoria de sesion"]
    APIHTTP -.->|"session_id no se usa"| FIN2

    STREAM --> MEM
    STREAM --> MET
    ENV --> MODEL
    ENV --> COP

    class FIN,FIN2,DIS,MERMAID ok
    class BIND,NOTOOLS warn
    class FAILBIND fail
    class QD,OLL,CLIENT,SESS ext
    class MEM,MET,ENV cfg
```

### Lectura del mapa

1. **La UI usa WebSocket**, no `POST /chat`. La ruta LangGraph es la que realmente atiende al usuario.
2. El grafo clasifica, recupera chunks de Qdrant, redacta con el escritor y, si corresponde, genera un diagrama.
3. El **escritor** se construye con `create_agent` y `tools=[]`: funciona porque nunca llama a `bind_tools`.
4. El **diseñador** usa `with_structured_output(DiagramaMermaid)`: recibe el esquema JSON en el prompt y la respuesta se valida con Pydantic. No hay tool calling.
5. La ruta **HTTP/SDK** sí pasa `tools` y `available_tools` a `create_session`; por eso el tool calling funciona ahí, aunque esa ruta no la use el frontend.
6. `bind_tools` sigue sin implementarse en `ChatGitHubCopilot`. Solo afectaría a futuros agentes que reciban herramientas; el diseñador ya no depende de esa ruta.

---

## 2. Secuencia de generación del diagrama

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuario
    participant FE as Frontend
    participant API as API WebSocket
    participant CS as consultar_stream
    participant G as Grafo LangGraph
    participant CL as Clasificador
    participant CO as Consultor
    participant ES as Escritor
    participant DI as Disenador
    participant M as ChatGitHubCopilot
    participant R as Qdrant y Ollama

    U->>FE: Haz un diagrama del proceso de compras
    FE->>API: WebSocket question
    API->>CS: consultar_stream pregunta area session token
    CS->>G: astream estado inicial
    G->>CL: clasificar
    CL->>M: with_structured_output TipoRespuesta
    M-->>CL: tipo pide_diagrama es_proceso necesita_rag
    CL-->>G: actualiza estado
    alt necesita_rag
        G->>CO: consultar
        CO->>R: recuperar_chunks
        R-->>CO: chunks
        CO-->>G: chunks y resultado_consultor
    end
    G->>ES: redactar respuesta
    ES->>M: create_agent tools vacio invoke
    M-->>ES: texto redactado
    ES-->>G: resultado_escritor

    alt es_proceso con etapas extraibles
        G->>DI: generar diagrama
        Note over DI: _mermaid_desde_etapas<br/>genera el diagrama sin LLM
        DI-->>G: resultado_disenador
        G-->>CS: respuesta final
        CS-->>API: answer
        API-->>FE: answer + sources
        FE-->>U: texto + diagrama
    else pide_diagrama o no hay etapas
        G->>DI: generar diagrama
        DI->>M: with_structured_output DiagramaMermaid
        M-->>DI: JSON con tipo y codigo_mermaid
        DI-->>G: DiagramaMermaid validado
        Note over G: _limpiar_mermaid + _mermaid_valido
        alt diagrama valido
            G-->>CS: respuesta final con diagrama
            CS-->>API: answer
            API-->>FE: answer + sources
            FE-->>U: texto + diagrama
        else error o Mermaid invalido
            Note over G: se conserva el texto del escritor
            G-->>CS: respuesta final sin diagrama
            CS-->>API: answer
            API-->>FE: answer + sources
            FE-->>U: texto sin diagrama
        end
    end
```

---

## 3. Secuencia de la ruta que sí usa herramientas (SDK)

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuario o cliente HTTP
    participant API as POST /chat
    participant CC as consultar_copilot
    participant SDK as CopilotClient
    participant T as buscar_documentos_rag
    participant RAG as Qdrant y Ollama

    U->>API: pregunta
    API->>CC: consultar_copilot pregunta area token
    CC->>SDK: create_session tools y available_tools
    SDK->>T: tool call buscar_documentos_rag
    T->>RAG: recuperar_chunks
    RAG-->>T: chunks
    T-->>SDK: fragmentos numerados con n
    SDK-->>CC: respuesta final con citas
    CC-->>API: RespuestaRAG
    API-->>U: answer + sources
    Note over API,CC: session_id se ignora:<br/>cada request crea una sesion nueva
```

---

## 4. Árbol de decisión para habilitar tool calling

```mermaid
flowchart LR
    Q{"Se necesitan herramientas<br/>en agentes LangChain?"}
    Q -->|"No"| C["Opcion C<br/>with_structured_output + LCEL<br/>sin bind_tools<br/>0.5 a 1 dia"]
    Q -->|"Si"| Q2{"Se puede cambiar<br/>de proveedor?"}
    Q2 -->|"Si"| B["Opcion B<br/>ChatOpenAI o ChatGoogleGenerativeAI<br/>tool calling nativo<br/>1 a 2 dias + evaluacion"]
    Q2 -->|"No"| A["Opcion A<br/>Implementar bind_tools<br/>en ChatGitHubCopilot<br/>3 a 5 dias"]

    class C ok
    class B warn
    class A fail
```

---

## 5. Puntos de fallo y referencias

| Punto | Archivo | Estado |
|---|---|---|
| `ChatGitHubCopilot` no implementa `bind_tools` | `app/core/config_local.py:308-314` | Vigente. Es una limitación conocida del adaptador. |
| `bind_tools` heredado lanza excepción | `BaseChatModel.bind_tools` | Vigente. Solo se activa si un agente recibe herramientas. |
| `create_agent` con tools no vacías falla en invocación | `app/agents/escritor/agent.py` | Vigente si se pasan tools. El escritor usa `tools=[]`, así que no lo dispara. |
| `ToolStrategy` exigía tool calling | `app/agents/Diseñador/agent.py` | **Resuelto en T-02**: se sustituyó por `with_structured_output(DiagramaMermaid)`. |
| La sesión LangChain no recibe tools | `app/core/config_local.py:217-226` | Vigente. No afecta al diseñador actual. |
| La sesión SDK sí recibe tools | `app/services/chat_copilot.py:161-162` | Vigente. Es la ruta que usa herramientas reales. |
| `session_id` no se usa en HTTP | `app/api/chat.py:26` | Vigente. Deuda pendiente (T-08). |

---

## 6. Conclusión visual

- **Verde:** el escritor sin herramientas, el clasificador con salida estructurada, el consultor determinista, el diseñador con `with_structured_output` y la ruta SDK.
- **Rojo (latente):** cualquier intento futuro de tool calling a través de `ChatGitHubCopilot` (el diseñador ya no lo usa).
- **Amarillo:** `bind_tools` sigue sin implementarse y la sesión LangChain no recibe tools.
- **Azul:** el SDK de Copilot sí sabe usar herramientas; el límite está en el adaptador LangChain.
