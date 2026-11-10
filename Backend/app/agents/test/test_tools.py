from tools.registro import obtener_herramientas

def test_obtener_herramientas():
    consultor_tools = obtener_herramientas("consultor")
    assert len(consultor_tools) > 0

    escritor_tools = obtener_herramientas("escritor")
    assert len(escritor_tools) > 0


