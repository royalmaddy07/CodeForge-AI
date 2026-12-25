"""Optional billable Gemini smoke test using only the original sample PDF."""
import json
import sys
import tempfile
from pathlib import Path
root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from codeforge.config import Settings, TutorError
from codeforge.storage.vectors import get_vector_store
from codeforge.storage.conversations import ConversationStore
from codeforge.ingestion import ingest_pdf
from codeforge.workflow import Tutor

def main():
    report = {"mode":"gemini", "scope":"Sample PDF ingestion, grounded answer and follow-up. Not a quality benchmark."}
    store = None
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            settings = Settings(root=Path(temp),mode="gemini")
            try:
                store = get_vector_store(settings,"smoke")
                report["ingestion"] = ingest_pdf(root/"samples/programming_notes.pdf",store,settings)
                tutor = Tutor(store,ConversationStore(Path(temp)/"history.sqlite3"),settings)
                report["responses"] = [tutor.ask(q,"smoke") for q in ["What is binary search?","What is its time complexity?"]]
                report["status"] = "passed" if all(r["sources"] for r in report["responses"]) else "failed: expected cited answers"
            finally:
                if store is not None:
                    store._client.close()
    except Exception as exc:
        report["status"] = "blocked"
        report["error"] = str(exc) if isinstance(exc,TutorError) else type(exc).__name__
        report["cause_type"] = type(exc.__cause__).__name__ if exc.__cause__ else None
    (root/"evaluation/live-smoke.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    return 0 if report["status"] == "passed" else 1

if __name__ == "__main__":
    raise SystemExit(main())
