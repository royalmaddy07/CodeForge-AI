"""Live Gemini check using only original synthetic files; makes billable API calls."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from docx import Document
import imageio_ffmpeg
from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from codeforge.config import Settings
from codeforge.ingestion import ingest_file
from codeforge.storage.conversations import ConversationStore
from codeforge.storage.vectors import get_vector_store
from codeforge.workflow import Tutor


def create_fixtures(root):
    text = "Atlas Observatory opens at 09:30. Tickets cost 12 credits."
    (root / "observatory.txt").write_text(text, encoding="utf-8")
    doc = Document()
    doc.add_heading("Atlas Observatory", 1)
    doc.add_paragraph(text)
    doc.save(root / "observatory.docx")
    image = Image.new("RGB", (640, 240), "white")
    ImageDraw.Draw(image).text((24, 30), "Atlas Observatory\nOpening: 09:30\nTickets: 12 credits", fill="black", font_size=28)
    image.save(root / "observatory.png")
    pdf = Canvas(str(root / "observatory.pdf"))
    pdf.drawImage(ImageReader(image), 30, 450, width=500, height=200)
    pdf.save()
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-loop", "1",
                    "-i", str(root / "observatory.png"), "-t", "2", "-r", "2",
                    "-pix_fmt", "yuv420p", str(root / "observatory.mp4")],
                   check=True, capture_output=True, timeout=30,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def main():
    results = []
    # Chroma may hold Windows database handles until process exit.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        root = Path(directory)
        create_fixtures(root)
        settings = Settings(root=root / "runtime", mode="gemini")
        memory = ConversationStore(settings.root / "history.sqlite3")
        for extension in ("txt", "docx", "png", "pdf", "mp4"):
            start = time.perf_counter()
            store = get_vector_store(settings, extension)
            stats = ingest_file(root / f"observatory.{extension}", store, settings)
            result = Tutor(store, memory, settings).ask("How much do Atlas Observatory tickets cost?", extension)
            passed = "12" in result["answer"] and bool(result["sources"])
            if not passed:
                raise RuntimeError(f"Live {extension} retrieval/citation check failed.")
            assert ingest_file(root / f"observatory.{extension}", store, settings)["added"] == 0
            row = {"format": extension, "passed": passed, "chunks": stats["chunks"],
                   "answer": result["answer"], "locations": [s["location"] for s in result["sources"]],
                   "elapsed_seconds": round(time.perf_counter() - start, 2)}
            results.append(row)
            print(json.dumps(row), flush=True)
    report = {"fixture": "Original synthetic observatory information; video is silent.",
              "model": settings.model, "results": results}
    Path("evaluation/multimodal-smoke.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
