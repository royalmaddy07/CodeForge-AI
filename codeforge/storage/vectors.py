"""Persistent, explicitly separated offline and Gemini embedding collections."""
import hashlib
import math
import re
from langchain_core.embeddings import Embeddings
from langchain_chroma import Chroma
from chromadb.config import Settings as ChromaSettings
from codeforge.config import Settings

class LocalEmbeddings(Embeddings):
    """Deterministic hashed word counts for an API-free baseline, not a semantic model."""
    def embed_query(self, text):
        vector = [0.0] * 2048
        for token in re.findall(r"[a-z0-9]+", text.lower()):
            if token in {"the", "a", "an", "is", "of", "to", "and", "in", "what", "how", "does", "it", "its", "which"}:
                continue
            index = int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big") % len(vector)
            vector[index] += 1
        norm = math.sqrt(sum(x*x for x in vector)) or 1
        return [x/norm for x in vector]

    def embed_documents(self, texts):
        return [self.embed_query(t) for t in texts]

def get_vector_store(settings=None, namespace="default"):
    settings = settings or Settings.from_env()
    settings.require_key()
    if settings.mode == "gemini":
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        embeddings = GoogleGenerativeAIEmbeddings(model="gemini-embedding-001")
    else:
        embeddings = LocalEmbeddings()
    # Collection identity binds mode and workspace; uploaded documents never cross sessions.
    suffix = hashlib.sha256(namespace.encode()).hexdigest()[:20]
    return Chroma(collection_name=f"tutor_{settings.mode}_{suffix}", embedding_function=embeddings,
                  persist_directory=str(settings.root / "chroma"), client_settings=ChromaSettings(anonymized_telemetry=False), collection_metadata={"hnsw:space": "cosine"})
