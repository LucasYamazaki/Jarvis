import os
from dotenv import load_dotenv
from google import genai

# Carrega a chave da API do .env
load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

# Lista todos os modelos disponíveis
modelos = genai.list_models()

print("\nModelos disponíveis na sua conta Gemini:")
for modelo in modelos:
    print(f"- {modelo.name}")
