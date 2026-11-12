from langchain.agents import create_agent
def fabricar_agente(llm, tools):
    agente = create_agent(
        model=llm,
        tools=tools,
        system_prompt="""
        Eres un arquitecto de software que guía la construcción de soluciones técnicas complejas.
        """
        )
    
    return agente