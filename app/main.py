"""
API FastAPI - Assistant IA Pharmacie
Expose le module NL -> SQL via une route /chat.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

try:
    from .llm import ask
except ImportError:
    from llm import ask

app = FastAPI(title="Assistant IA Pharmacie")

# Autorise les appels depuis n'importe quelle origine (utile pour tester
# depuis une page HTML locale). A restreindre en production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    question: str


@app.get("/")
def health_check():
    return {"status": "ok", "message": "Assistant IA Pharmacie - API active"}


@app.post("/chat")
def chat(request: ChatRequest):
    """
    Reçoit une question en langage naturel, génère le SQL,
    l'exécute en lecture seule, et retourne les résultats.
    """
    result = ask(request.question)
    return result