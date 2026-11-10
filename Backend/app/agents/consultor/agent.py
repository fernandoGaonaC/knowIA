from langchain.agents import create_agent

def fabricar_agente(llm, tools):
    agent = create_agent(
        model=llm,            
        tools=tools,          
        system_prompt="""      
Eres un agente consultor especializado en brindar asesoramiento experto.

Tu responsabilidad es analizar solicitudes, consultar información y generar respuestas fundamentadas.
        """
    )

    return agent
