import os
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import MessagesState
load_dotenv()

api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
if not api_key:
    raise ValueError("Configura GOOGLE_API_KEY o GEMINI_API_KEY para usar Gemini.")

response_model = ChatGoogleGenerativeAI(
    model="gemini-3.8-flash",
    temperature=0,
    api_key=api_key,
)

def generate_query_or_respond(state: MessagesState):
    """Generate a response from the conversation without document retrieval."""
    response = response_model.invoke(state["messages"])
    return {"messages": [response]}

input = {
    "messages": [
        {
            "role": "user",
            "content": "que ciudades hay?",
        }
    ]
}
generate_query_or_respond(input)["messages"][-1].pretty_print()
