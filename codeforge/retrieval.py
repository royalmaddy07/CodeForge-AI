"""Conversational query resolution and scored retrieval."""
import re
from codeforge.storage.vectors import get_vector_store

FOLLOWUP = re.compile(r"\b(it|its|that|those|they|them|this)\b|^(and|why|what about|explain more)\b", re.I)

def resolve_query(question, history):
    # Deterministic baseline; Gemini additionally rewrites this query in the graph.
    if history and (FOLLOWUP.search(question) or len(question.split()) < 4):
        previous = " ".join(t["question"] for t in history[-2:])
        return f"{previous} {question}"
    return question

def retrieve_documents(query, k=3, store=None):
    store = store if store is not None else get_vector_store()
    if not store.get(limit=1)["ids"]:
        return []
    hits = store.similarity_search_with_score(query, k=k)
    return [doc for doc, distance in hits if distance < 0.90]
