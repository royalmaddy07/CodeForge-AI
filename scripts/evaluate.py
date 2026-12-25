"""Run a reproducible offline retrieval/excerpt evaluation (no Gemini calls)."""
import json
import platform
import statistics
import tempfile
from datetime import datetime, timezone
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from codeforge.config import Settings
from codeforge.storage.vectors import get_vector_store
from codeforge.ingestion import ingest_pdf
from codeforge.storage.conversations import ConversationStore
from codeforge.workflow import Tutor, validate_citations

def main():
    root = Path(__file__).resolve().parents[1]
    questions = json.loads((root / "evaluation/questions.json").read_text())
    results = []
    with tempfile.TemporaryDirectory() as temp:
        settings = Settings(root=Path(temp),mode="offline")
        store = get_vector_store(settings,"evaluation")
        ingest_pdf(root / "samples/programming_notes.pdf",store,settings)
        tutor = Tutor(store,ConversationStore(Path(temp)/"history.sqlite3"),settings)
        for row in questions:
            response = tutor.ask(row["question"],session=str(row["id"]),principal=f"eval-{row['id']}")
            expected = row["expected_page"]
            hit = any(s["page"] == expected and row["expected_passage"].lower() in s["excerpt"].lower() for s in response["sources"]) if expected else not response["sources"]
            results.append({**row,"hit":hit,"retrieved_pages":[s["page"] for s in response["sources"]],"latency_ms":response["latency_ms"],"citation_valid":validate_citations(response["answer"],len(response["sources"])) if response["sources"] else True})
        store._client.close()  # Release native file handles before Windows temp cleanup.
    answerable = [r for r in results if r["expected_page"]]
    negatives = [r for r in results if not r["expected_page"]]
    latencies = sorted(r["latency_ms"] for r in results)
    report = {"mode":"offline hashed-word retrieval + verbatim excerpts; NOT Gemini answer quality", "python":platform.python_version(), "generated_at":datetime.now(timezone.utc).isoformat(), "questions":len(results), "retrieval_hit_at_3":sum(r["hit"] for r in answerable)/len(answerable), "unanswerable_abstention_rate":sum(r["hit"] for r in negatives)/len(negatives), "citation_format_valid_rate":sum(r["citation_valid"] for r in results)/len(results), "median_response_ms":statistics.median(latencies), "p95_response_ms":latencies[int(.95*(len(latencies)-1))], "notes":"Warm local query timing includes graph, retrieval and SQLite write; excludes indexing and startup. Synthetic same-author dataset; no semantic citation correctness or live API latency measurement.", "results":results}
    (root / "evaluation/results.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k != "results"},indent=2))

if __name__ == "__main__":
    main()
