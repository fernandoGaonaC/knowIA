from langchain.agents import create_agent

def fabricar_agente(llm, tools):
    # create_agent requiere los parámetros alineados a su firma exacta
    agent = create_agent(
        model=llm,             
        tools=tools,           
        system_prompt="""      
Eres un agente escritor especializado en generar contenido de alta calidad.

Tu responsabilidad es analizar solicitudes, consultar información y generar respuestas fundamentadas.
        """
    )

    return agent
