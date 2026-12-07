# Plan de acción — corrección de agentes knowIA

**Fecha:** 2026-12-07  
**Origen:** `docs/auditoria-agentes-langchain-langgraph.md`  
**Objetivo:** llevar los agentes activos de un cumplimiento actual de 42–69 % a **≥ 80 %** del estándar LangChain 1.x/LangGraph 1.x, eliminando los bloqueos P0 y dejando una base verificable con pruebas, persistencia durable y una sola arquitectura de chat.

**Duración estimada:** 5–6 semanas (1 desarrollador backend).  
**Plan mínimo viable (MVP):** 2,5–3 semanas, cerrando P0 y los P1 de mayor impacto.  
**Esfuerzo total:** ~26 días ideales (≈ 34–38 % de holgura para revisiones, bloqueos y despliegue).

---

## 1. Metas y criterios de éxito

| Meta | Indicador | Objetivo |
|---|---|---|
| Cumplimiento del estándar | Re-auditoría con la misma matriz | ≥ 80 % en A1, A2, A4, A5 y A6 (A8 fuera de alcance si se retira la ruta HTTP) |
| Bloqueos críticos | Hallazgos P0 abiertos | 0 |
| Herramientas | `create_agent` con tools invoca sin `NotImplementedError` **o** herramientas retiradas y decisión documentada | 100 % |
| Diseñador | Petición de diagrama no determinista responde sin error 500/502 | 100 % |
| Pruebas | Suite de agentes en CI | ≥ 70 % de cobertura en `app/agents` |
| Persistencia | Historial sobrevive a reinicio y a cambio de worker | Verificado |
| Arquitectura | Una sola ruta de chat activa y documentada | 1 |
| Seguridad | Sin `approve_all`; permisos de herramientas denegados por defecto | Verificado |
| Observabilidad | Traza LangSmith por consulta con nombre de agente | Verificado |

**Definición de “terminado” global (DoD):**

1. `pytest -q` y `python -m unittest discover -s tests` en verde.
2. `python -m compileall app` sin errores.
3. Re-auditoría ≥ 80 % en A1, A2, A4, A5 y A6.
4. Sin agentes, herramientas o cadenas muertas detectadas por `grep`/`vulture`.
5. Documentación (`.env.example`, `copilot-instructions.md`, README) alineada con la ruta real.
6. Sin secretos en logs, trazas ni estado del grafo.

---

## 2. Decisiones que hay que tomar antes de codificar

| ID | Decisión | Opciones | Recomendación | Responsable | Fecha límite |
|---|---|---|---|---|---|
| D1 | ¿Cómo se habilita tool calling? | A) Implementar `bind_tools` en `ChatGitHubCopilot`; B) usar proveedor con tool calling nativo (OpenAI/Google) para agentes con herramientas; C) no usar agentes con herramientas en la ruta crítica | **C ahora + B si el negocio lo exige** | Tech lead + Producto | Día 1 |
| D2 | ¿Qué ruta de chat queda? | A) WebSocket/LangGraph; B) HTTP/SDK Copilot | **A** (es la que usa el frontend) | Tech lead | Día 2 |
| D3 | Persistencia del grafo | A) SQLite; B) Postgres; C) mantener `MemorySaver` | **A** para single-node; **B** si hay varios workers | Tech lead + DevOps | Día 3 |
| D4 | Agentes declarados no usados (consultor, arquitecto) | A) Eliminar; B) Completar e integrar | **A** en el MVP; **B** solo si hay caso de uso | Producto | Día 2 |
| D5 | Modelo de los agentes | Copilot SDK vs OpenAI/Google | Copilot para texto; proveedor con tool calling solo si D1=B | Tech lead | Día 3 |

**Regla:** ninguna tarea de implementación de D1 empieza sin ADR aprobado. El ADR se guarda en `docs/adr/0001-tool-calling.md`.

### 2.1 Recomendación técnica para D1

El producto real no necesita un bucle agéntico con herramientas para escribir o dibujar:

- **Escritor:** es generación de texto sobre contexto; no requiere herramientas.
- **Diseñador:** requiere salida estructurada, no tool calling.
- **Consultor:** ya es recuperación determinista; funciona bien como nodo.
- **Herramientas:** `generar_documento`, `diseñador_tool` y `arquitecto_tool` son *stubs* sin valor.

Por tanto, la ruta recomendada es **C**:

1. Sustituir `ToolStrategy` por `with_structured_output(DiagramaMermaid)`.
2. Simplificar el escritor a una cadena LCEL (`prompt | llm`) o mantener `create_agent` sin herramientas, documentando que no las usa.
3. Retirar `TOOL_REGISTRY`, los *stubs* y los agentes A3/A7.
4. Si más adelante se necesita un agente con herramientas reales, ejecutar la opción B con un proveedor compatible (añadir `langchain-openai`/`langchain-google-genai` a `requirements.txt`) y una *feature flag*.

Con C, el sistema cumple el estándar usando la abstracción correcta en cada caso. Forzar `create_agent` con un modelo que no hace tool calling es la causa raíz del incumplimiento actual.

---

## 3. Backlog priorizado

### Fase 0 — Contención (días 1–2)

| ID | Tarea | Archivos | Est. | Depende de | Criterio de aceptación |
|---|---|---|---:|---|---|
| T-01 | Aprobar D1–D5 y crear ADR | `docs/adr/0001-tool-calling.md` | 0,5 d | — | ADR firmado con opción, riesgos y rollback |
| T-02 | Hotfix del diseñador: reemplazar `ToolStrategy` por `with_structured_output` y capturar excepciones | `Diseñador/agent.py`, `orquestador/graph.py:326-351` | 1 d | T-01 | “Haz un diagrama de la arquitectura” responde o devuelve vacío, nunca 500/502 |
| T-03 | Endurecer acceso al estado: `.get()` y valores por defecto | `orquestador/state.py`, `graph.py:227`, `router.py:89` | 0,5 d | — | Nodo invocable con estado parcial sin `KeyError`/`IndexError` |
| T-04 | Suite de humo de agentes y grafo | `Backend/tests/test_agentes.py`, `test_grafo.py` | 2 d | T-02 | Construcción + invocación con `StubLLM`; cubre escritor, diseñador, clasificador y grafo |
| T-05 | Manejo de errores por nodo y fallback | `graph.py` (nodos escritor/diseñador), `consulta.py` | 0,5 d | T-02 | Un fallo del LLM no rompe el WebSocket; se registra y se devuelve `FALLBACK` |

**Salida de Fase 0:** el diseñador deja de fallar y hay una red de seguridad de pruebas.

### Fase 1 — Cumplimiento crítico (semana 1)

| ID | Tarea | Archivos | Est. | Depende de | Criterio de aceptación |
|---|---|---|---:|---|---|
| T-06 | Implementar la opción D1=C: retirar registro y *stubs*; simplificar escritor | `agents/tools/registro.py`, `escritor_tools.py`, `diseñador_tools.py`, `arquitecto_tools.py`, `graph.py:184-185` | 1 d | T-01 | No quedan referencias a `TOOL_REGISTRY` ni herramientas *stub*; escritor funciona sin tools |
| T-07 | Eliminar o integrar agentes A3/A7 | `consultor/agent.py`, `Arquitecto/agent.py`, `graph.py` | 0,5 d | T-06 | `grep` sin imports huérfanos; inventario actualizado |
| T-08 | Unificar ruta de chat (D2=A: WebSocket) | `api/chat.py`, `services/chat_copilot.py`, `services/consulta.py` | 2 d | T-01 | `POST /chat` retirado, marcado `410` o *feature flag* apagada; WS es la única ruta documentada |
| T-09 | Checkpointer durable (D3) | `graph.py:385-388`, `consulta.py:42-48`, `requirements.txt` | 2 d | T-01 | Historial sobrevive a reinicio; `thread_id` por sesión; prueba con 2 workers o sticky sessions |
| T-10 | Trazabilidad LangSmith | `.env.example`, `graph.py`, `consulta.py` | 1 d | T-09 | Traza visible con `name` de agente y nodo; token redactado |
| T-11 | Endurecer permisos de herramientas | `chat_copilot.py:166`, `config_local.py:104-110` | 0,5 d | T-08 | Sin `approve_all`; hook de denegación activo; test de permiso |
| T-12 | CI mínimo | `.github/workflows/backend.yml` | 1 d | T-04 | Tests + compilación en cada PR |

**Salida de Fase 1:** MVP conforme en lo crítico; una sola ruta; memoria durable; trazas y CI.

### Fase 2 — Calidad y robustez (semana 2–3)

| ID | Tarea | Archivos | Est. | Depende de | Criterio de aceptación |
|---|---|---|---:|---|---|
| T-13 | Nodos `async` y `ainvoke`/`astream` | `graph.py:234-351`, `metricas_consulta.py:116-132` | 2 d | T-09 | Sin hilos ni `asyncio.run` por llamada; métricas de corrutinas correctas |
| T-14 | Refactor de prompts y versionado | `escritor/agent.py`, `Diseñador/agent.py`, `prompt_templates.py` | 2 d | T-04 | System/user separados; prompts versionados; sin reglas mezcladas |
| T-15 | Citas basadas en índices estables | `llm_client.py:174-283`, `copilot_tool.py` | 1,5 d | T-14 | `anotar_citas` solo valida; no reasigna; test de cita inválida |
| T-16 | Validación Mermaid más estricta | `graph.py:44-108` | 1 d | T-02 | Parser o validación con casos válidos/inválidos; sin falsos positivos |
| T-17 | Limpieza de estructura y documentación | carpetas `Arquitecto`/`Diseñador`, `.env.example`, `copilot-instructions.md` | 1 d | T-06 | Nombres consistentes; docs reflejan la ruta real |
| T-18 | Suite de regresión con *golden set* | `Backend/tests/`, `data/eval/` | 2 d | T-04 | 20–30 preguntas con respuesta/citas esperadas; umbral de acierto |

### Fase 3 — Validación y cierre (semana 4)

| ID | Tarea | Archivos | Est. | Depende de | Criterio de aceptación |
|---|---|---|---:|---|---|
| T-19 | Prueba de carga y concurrencia | `Backend/tests/load/` | 1,5 d | T-09, T-13 | 10 sesiones concurrentes sin pérdida de hilo ni errores |
| T-20 | Re-auditoría con la matriz original | `docs/auditoria-agentes-langchain-langgraph.md` | 1 d | T-01…T-19 | A1/A2/A4/A5/A6 ≥ 80 %; 0 P0 |
| T-21 | Runbook operativo | `docs/runbook-agentes.md` | 1 d | T-10, T-19 | Variables, checkpointer, rollback y diagnóstico documentados |
| T-22 | Cierre y retrospectiva | `docs/plan-accion-agentes.md` | 0,5 d | T-20 | Lecciones y deuda residual registradas |

---

## 4. Cronograma propuesto

| Semana | Foco | Entregables |
|---|---|---|
| **1** | Contención + inicio crítico | T-01…T-06; diseñador estable; tests de humo; decisión de herramientas |
| **2** | Consolidación | T-07, T-08, T-11, T-12; una ruta; CI; permisos |
| **3** | Persistencia y rendimiento | T-09, T-10, T-13; checkpointer durable; trazas; nodos async |
| **4** | Calidad | T-14, T-15, T-16; prompts; citas; Mermaid |
| **5** | Robustez y evaluación | T-17, T-18, inicio T-19; limpieza; golden set |
| **6** | Validación y cierre | T-19…T-22; carga; re-auditoría; runbook |

**Ruta rápida (si solo hay 3 semanas):** T-01…T-12 + T-18 (≈ 14,5 días ideales). Se posponen T-13, T-16 y T-19, aceptando deuda documentada.

**Si D1=B (agentes con herramientas reales):** añadir 5–8 días después de T-09 para:

1. Añadir `langchain-openai` o `langchain-google-genai` a `requirements.txt` y crear `obtener_llm_agente()` con `ChatOpenAI` o `ChatGoogleGenerativeAI`.
2. Migrar escritor/diseñador a ese proveedor detrás de `AGENT_TOOLS_PROVIDER`.
3. Reconnectar herramientas reales y probar el bucle tool-call.
4. Evaluar calidad/coste contra Copilot antes de activar por defecto.

---

## 5. Plan de pruebas y verificación

### 5.1 Casos mínimos por agente

| Caso | Entrada | Resultado esperado |
|---|---|---|
| Construcción escritor | `fabricar_agente(llm, [])` | `CompiledStateGraph` sin excepción |
| Construcción diseñador | `fabricar_agente_disenador(llm, [])` | `CompiledStateGraph` sin excepción |
| Invocación diseñador feliz | “Diagrama del flujo de compras” | `DiagramaMermaid` válido o `""`, nunca excepción |
| Invocación diseñador inválida | Texto sin pasos | `""` y log, sin 500 |
| Clasificador JSON válido | Consulta técnica | `tipo_respuesta` correcto |
| Clasificador JSON inválido | `StubLLM` devuelve basura | `LLMError` controlado o fallback |
| Grafo sin RAG | “Resume lo anterior” | Ruta `clasificador → escritor → END` |
| Grafo con RAG | Pregunta documental | `clasificador → condensar → consultor → escritor` |
| Grafo con diagrama | “Haz un diagrama del proceso” | Ruta hasta `disenador` sin `NotImplementedError` |
| Checkpointer | Consulta, reinicio, nueva consulta | Historial conservado con el mismo `thread_id` |
| Seguridad | Intento de herramienta no permitida | Denegada y registrada |

### 5.2 Comandos de verificación

```bash
cd Backend
./venv/bin/python -m compileall -q app
./venv/bin/python -m pytest -q
./venv/bin/python -m unittest discover -s tests
```

*Smoke test* de contrato (debe fallar hoy y pasar tras T-02/T-06 según la opción elegida):

```python
from app.core.config_local import ChatGitHubCopilot
from app.agents.escritor.agent import fabricar_agente
from app.agents.tools.consultor_tools import buscar_documentos_rag

llm = ChatGitHubCopilot(github_token="dummy")
agente = fabricar_agente(llm, [buscar_documentos_rag])
agente.invoke({"messages": [{"role": "user", "content": "hola"}]})
```

Con D1=C, el test equivalente debe verificar que el escritor **no** recibe herramientas y que el diseñador usa `with_structured_output`.

### 5.3 Métricas de calidad

| Métrica | Cómo se mide | Umbral inicial |
|---|---|---|
| Tasa de `FALLBACK` | `metricas_consulta` / logs | < 15 % |
| Citas válidas | Golden set | ≥ 95 % |
| Latencia p95 | `metricas_consulta` | ≤ 8 s (sin contar LLM externo) |
| Errores 5xx del chat | Logs/APM | < 1 % |
| Cobertura `app/agents` | `pytest --cov` | ≥ 70 % |

---

## 6. Riesgos y mitigaciones

| ID | Riesgo | Prob. | Impacto | Mitigación |
|---|---|---|---|---|
| R-01 | El SDK de Copilot no puede integrarse limpiamente con `create_agent` | Alta | Alto | D1=C en el MVP; D1=B con proveedor compatible si se necesita |
| R-02 | Cambiar de proveedor altera calidad/coste | Media | Alto | Feature flag + golden set + comparación antes de activar |
| R-03 | Migrar el checkpointer rompe sesiones activas | Media | Medio | Ventana de mantenimiento; doble escritura temporal; rollback a `MemorySaver` |
| R-04 | Varios workers con WebSocket pierden estado | Alta | Alto | Checkpointer compartido + sticky sessions; prueba T-19 |
| R-05 | Regresiones de prompt | Media | Medio | Golden set y revisión por pares |
| R-06 | Tokens o documentos en trazas | Baja | Alto | Redacción de secretos; revisión de LangSmith antes de producción |
| R-07 | La limpieza de agentes elimina algo que Producto esperaba | Media | Medio | Confirmar D4 con Producto; dejar ADR y changelog |

---

## 7. Gobierno y roles

| Rol | Responsabilidad |
|---|---|
| Tech lead (A) | Aprueba ADR, prioriza, firma re-auditoría |
| Backend dev (R) | Implementa tareas, tests y documentación |
| QA (C) | Valida casos, golden set y carga |
| Producto (C/I) | Decide D4 y prioridad de herramientas reales |
| Seguridad (C) | Revisa permisos, secretos y trazas |

**Cadencia:** daily de 15 min; demo al final de cada semana; revisión de riesgos los viernes.

---

## 8. Primeras 48 horas (checklist ejecutable)

- [ ] Aprobar D1–D5 y escribir `docs/adr/0001-tool-calling.md`.
- [ ] Reproducir el fallo del diseñador con el smoke test y registrar la salida.
- [ ] Implementar T-02 (`with_structured_output` + `try/except`).
- [ ] Implementar T-03 (acceso defensivo al estado).
- [ ] Crear `Backend/tests/test_agentes.py` con construcción e invocación de escritor y diseñador.
- [ ] Crear `Backend/tests/test_grafo.py` con rutas sin RAG, con RAG y con diagrama.
- [ ] Ejecutar `pytest -q` y dejar la suite en verde.
- [ ] Abrir PR con T-02…T-05 y enlazar la auditoría.

**Criterio de salida de las primeras 48 h:** una petición de diagrama no determinista ya no produce error y existe una prueba que lo demuestra.

---

## 9. Qué NO hacer en este plan

- No añadir agentes nuevos hasta cerrar P0.
- No cambiar prompts sin el golden set (T-18).
- No intentar `bind_tools` sobre el SDK de Copilot sin ADR y sin presupuesto de 3–5 días.
- No mantener dos rutas de chat “por si acaso”; una queda activa y la otra se retira o se marca experimental.
- No tocar el frontend salvo el ajuste mínimo de la ruta de chat (T-08).
- No commitear `.env` ni tokens en logs/trazas.

---

## 10. Resumen ejecutivo del plan

| Semana | Resultado |
|---|---|
| 1 | P0 iniciales: diseñador estable y tests de humo |
| 2 | Una sola ruta de chat, CI y permisos endurecidos |
| 3 | Checkpointer durable, trazas y nodos async |
| 4 | Prompts refactorizados, citas confiables y Mermaid validado |
| 5 | Limpieza estructural y golden set |
| 6 | Carga, re-auditoría ≥ 80 % y runbook |

**Resultado esperado:** un pipeline LangGraph con una sola ruta, agentes que usan la abstracción correcta de LangChain, herramientas reales o explícitamente fuera de alcance, memoria durable, trazabilidad y una suite que impide que los fallos actuales vuelvan a pasar.
