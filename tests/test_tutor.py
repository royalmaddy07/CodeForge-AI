import json
from pathlib import Path
import pytest
from langchain_core.messages import AIMessage
from codeforge.config import Settings, TutorError
from codeforge.storage.vectors import get_vector_store
from codeforge.ingestion import ingest_pdf
from codeforge.storage.conversations import ConversationStore, bounded_history
from codeforge.workflow import Tutor, ABSTENTION, validate_citations
from codeforge.retrieval import resolve_query, retrieve_documents

SAMPLE = Path(__file__).resolve().parents[1] / "samples/programming_notes.pdf"

@pytest.fixture
def workspace(tmp_path):
    settings = Settings(root=tmp_path, mode="offline")
    store = get_vector_store(settings)
    memory = ConversationStore(tmp_path / "history.sqlite3")
    return settings, store, memory

@pytest.fixture
def indexed(workspace):
    settings, store, memory = workspace
    ingest_pdf(SAMPLE, store, settings)
    return settings, store, memory

def test_ingestion_pages_and_repeat_safe(indexed):
    settings, store, _ = indexed
    before = len(store.get()["ids"])
    assert before == 12
    assert ingest_pdf(SAMPLE,store,settings)["added"] == 0
    assert len(store.get()["ids"]) == before
    assert {m["page"] for m in store.get()["metadatas"]} == set(range(1,13))

def test_invalid_and_missing_pdf(workspace, tmp_path):
    settings,store,_ = workspace
    invalid = tmp_path / "bad.pdf"
    invalid.write_text("not a pdf")
    for path in [invalid,tmp_path / "missing.pdf"]:
        with pytest.raises(TutorError):
            ingest_pdf(path,store,settings)

def test_empty_index_abstains(workspace):
    settings,store,memory = workspace
    result = Tutor(store,memory,settings).ask("What is binary search?")
    assert result["answer"] == ABSTENTION
    assert result["sources"] == []

def test_retrieval_and_citations(indexed):
    settings,store,memory = indexed
    result = Tutor(store,memory,settings).ask("What is binary search?")
    assert result["sources"][0]["page"] == 1
    assert result["sources"][0]["source"] == SAMPLE.name
    assert "sorted array" in result["answer"]
    assert validate_citations(result["answer"],len(result["sources"]))

def test_followup_and_persistent_session_isolation(indexed):
    settings,store,memory = indexed
    tutor = Tutor(store,memory,settings)
    tutor.ask("Explain binary search", "alice")
    result = tutor.ask("What is its time complexity?", "alice")
    assert any(s["page"] == 1 for s in result["sources"])
    reopened = ConversationStore(memory.path)
    assert len(reopened.history("alice")) == 2
    assert reopened.history("bob") == []
    reopened.clear("bob")
    assert len(reopened.history("alice")) == 2
    reopened.clear("alice")
    assert reopened.history("alice") == []

def test_document_workspace_isolation(indexed):
    settings,_,_ = indexed
    other = get_vector_store(settings,"other-person")
    assert retrieve_documents("binary search",store=other) == []

def test_history_budget():
    turns = [{"question":"x"*20,"answer":"y"*20} for _ in range(20)]
    assert len(bounded_history(turns,100)) <= 100
    assert bounded_history(turns,1) == ""

def test_missing_api_key(monkeypatch,tmp_path):
    monkeypatch.delenv("GOOGLE_API_KEY",raising=False)
    with pytest.raises(TutorError,match="GOOGLE_API_KEY"):
        get_vector_store(Settings(root=tmp_path,mode="gemini"))

@pytest.mark.parametrize("answer,count,expected",[("Fact [1]",1,True),("Fact [2]",1,False),("Fact [0]",2,False),("Fact",1,False),("Fact [1] [999]",2,False)])
def test_citation_validation(answer,count,expected):
    assert validate_citations(answer,count) == expected

class FakeModel:
    def __init__(self,text):
        self.text = text
        self.calls = []
    def invoke(self,messages):
        self.calls.append(messages)
        return AIMessage(content=self.text)

def test_generated_answer_uses_context_and_rejects_invalid_citation(indexed):
    settings,store,memory = indexed
    model = FakeModel("Binary search needs sorted input [99]")
    result = Tutor(store,memory,settings,model).ask("What is binary search?")
    assert result["answer"] == ABSTENTION
    assert "SOURCE [1]" in model.calls[0][1].content
    assert "sorted array" in model.calls[0][1].content

def test_valid_generated_answer(indexed):
    settings,store,memory = indexed
    model = FakeModel("Binary search requires a sorted array [1].")
    result = Tutor(store,memory,settings,model).ask("What is binary search?")
    assert len(result["sources"]) == 1
    assert result["sources"][0]["page"] == 1

def test_api_failure_does_not_save_partial_turn(indexed):
    settings,store,memory = indexed
    class BrokenModel:
        def invoke(self,_):
            raise RuntimeError("network unavailable")
    with pytest.raises(TutorError,match="Unable to answer"):
        Tutor(store,memory,settings,BrokenModel()).ask("binary search")
    assert memory.history("default") == []

def test_blank_and_long_questions(workspace):
    settings,store,memory = workspace
    tutor = Tutor(store,memory,settings)
    for question in ["  ","x"*4001]:
        with pytest.raises(TutorError):
            tutor.ask(question)

def test_unrelated_question_abstains(indexed):
    settings,store,memory = indexed
    result = Tutor(store,memory,settings).ask("How do I bake a chocolate cake?")
    assert result["answer"] == ABSTENTION

def test_pdf_size_limit(workspace):
    settings,store,_ = workspace
    with pytest.raises(TutorError,match="10 MB"):
        ingest_pdf(SAMPLE,store,Settings(root=settings.root,max_upload_bytes=1))


def test_blank_and_encrypted_pdfs(workspace,tmp_path):
    from pypdf import PdfWriter
    settings,store,_ = workspace
    for encrypted in [False,True]:
        writer = PdfWriter()
        writer.add_blank_page(width=600,height=800)
        if encrypted:
            writer.encrypt("password")
        path = tmp_path / f"blank-{encrypted}.pdf"
        writer.write(path)
        with pytest.raises(TutorError,match="Encrypted|No readable"):
            ingest_pdf(path,store,settings)

def test_followup_rewrite_is_used(indexed):
    settings,store,memory = indexed
    memory.append("default","Explain binary search","Sorted input [1]",[])
    class RewriteModel:
        def __init__(self):
            self.calls = 0
        def invoke(self,messages):
            self.calls += 1
            if self.calls == 1:
                return AIMessage(content="binary search time complexity")
            return AIMessage(content="Binary search takes O(log n) [1].")
    model = RewriteModel()
    result = Tutor(store,memory,settings,model).ask("What is its complexity?")
    assert model.calls == 2
    assert result["sources"][0]["page"] == 1


def test_cli_handles_eof(tmp_path):
    import os
    import subprocess
    import sys
    result = subprocess.run([sys.executable,"app.py","--session","test-cli"],input="",text=True,capture_output=True,timeout=40,env=dict(os.environ,TUTOR_MODE="offline",TUTOR_DATA_DIR=str(tmp_path)))
    assert result.returncode == 0
    assert "Goodbye" in result.stdout
