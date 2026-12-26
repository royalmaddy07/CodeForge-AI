"""Format extraction, real retrieval, source locations, and provider lifecycle checks."""
import json
import subprocess
from types import SimpleNamespace

from docx import Document as WordDocument
from PIL import Image, ImageDraw
import pytest
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from codeforge.config import Settings, TutorError
from codeforge.ingestion import ingest_file
from codeforge.media import MediaExtractor, normalized_image, video_duration
from codeforge.storage.conversations import ConversationStore
from codeforge.storage.vectors import get_vector_store
from codeforge.workflow import Tutor


@pytest.fixture
def workspace(tmp_path):
    settings = Settings(root=tmp_path, mode="offline")
    return settings, get_vector_store(settings), ConversationStore(tmp_path / "history.sqlite3")


@pytest.fixture
def image_path(tmp_path):
    image = Image.new("RGB", (640, 240), "white")
    ImageDraw.Draw(image).text((24, 30), "Atlas Observatory\nOpening: 09:30\nTickets: 12 credits", fill="black", font_size=28)
    path = tmp_path / "observatory.png"
    image.save(path)
    return path


@pytest.fixture
def scanned_pdf(tmp_path, image_path):
    path = tmp_path / "scan.pdf"
    canvas = Canvas(str(path))
    canvas.drawImage(ImageReader(str(image_path)), 30, 450, width=500, height=200)
    canvas.save()
    return path


@pytest.fixture
def video_path(tmp_path, image_path):
    import imageio_ffmpeg
    path = tmp_path / "observatory.mp4"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-loop", "1",
                    "-i", str(image_path), "-t", "2", "-r", "2", "-pix_fmt", "yuv420p", str(path)],
                   check=True, capture_output=True, timeout=30,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return path


@pytest.mark.parametrize("extension", ["txt", "md"])
def test_text_rag_and_line_citations(workspace, tmp_path, extension):
    settings, store, memory = workspace
    path = tmp_path / f"notes.{extension}"
    path.write_text("Atlas Observatory opens at 09:30. Tickets cost 12 credits.", encoding="utf-8")
    assert ingest_file(path, store, settings)["added"] == 1
    result = Tutor(store, memory, settings).ask("When does Atlas Observatory open?")
    assert "09:30" in result["answer"]
    assert result["sources"][0]["location"] == "Lines 1–1"
    assert result["sources"][0]["source_type"] == "text"
    assert ingest_file(path, store, settings)["added"] == 0


def test_docx_paragraphs_tables_headers_and_rag(workspace, tmp_path):
    settings, store, memory = workspace
    path = tmp_path / "observatory.docx"
    doc = WordDocument()
    doc.add_heading("Visitor information", 1)
    doc.add_paragraph("Atlas Observatory opens at 09:30.")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Tickets"
    table.cell(0, 1).text = "12 credits"
    doc.sections[0].header.paragraphs[0].text = "Atlas Observatory visitor guide"
    doc.save(path)
    ingest_file(path, store, settings)
    result = Tutor(store, memory, settings).ask("How much do observatory tickets cost?")
    assert "12 credits" in result["answer"]
    assert result["sources"][0]["location"] == "Section 1: Visitor information"
    assert any("visitor guide" in text for text in store.get()["documents"])


def test_image_rag_and_repeat_skips_provider(workspace, image_path, monkeypatch):
    settings, store, memory = workspace
    calls = []
    def extract(self, data):
        calls.append(data)
        return "Atlas Observatory opens at 09:30. Tickets cost 12 credits."
    monkeypatch.setattr(MediaExtractor, "image", extract)
    ingest_file(image_path, store, settings)
    assert ingest_file(image_path, store, settings)["added"] == 0
    assert len(calls) == 1
    result = Tutor(store, memory, settings).ask("How much do Atlas Observatory tickets cost?")
    assert "12 credits" in result["answer"]
    assert result["sources"][0]["location"] == "Image"
    assert result["sources"][0]["extraction"] == "vision"


def test_scanned_pdf_keeps_page_citation(workspace, scanned_pdf, monkeypatch):
    settings, store, memory = workspace
    monkeypatch.setattr(MediaExtractor, "pdf_page", lambda self, data: "Atlas Observatory opens at 09:30.")
    gemini = Settings(root=settings.root, mode="gemini")
    ingest_file(scanned_pdf, store, gemini)
    result = Tutor(store, memory, settings).ask("When does Atlas Observatory open?")
    assert "09:30" in result["answer"]
    assert result["sources"][0]["location"] == "Page 1"
    assert result["sources"][0]["extraction"] == "vision"


def test_pdf_vector_diagram_is_not_silently_dropped(workspace, tmp_path, monkeypatch):
    settings, store, _ = workspace
    path = tmp_path / "diagram.pdf"
    canvas = Canvas(str(path))
    canvas.drawString(30, 700, "Atlas Observatory")
    canvas.rect(30, 600, 200, 40, fill=1)
    canvas.save()
    with pytest.raises(TutorError, match="Gemini"):
        ingest_file(path, store, settings)
    monkeypatch.setattr(MediaExtractor, "pdf_page", lambda self, data: "A filled rectangle is shown below the observatory title.")
    ingest_file(path, store, Settings(root=settings.root, mode="gemini"))
    assert any("filled rectangle" in text for text in store.get()["documents"])
    assert store.get()["metadatas"][0]["extraction"] == "text-and-vision"


def test_questions_can_retrieve_across_uploaded_files(workspace, tmp_path):
    settings, store, memory = workspace
    for name, text in [("observatory.txt", "Observatory tickets cost 12 credits."),
                       ("planetarium.md", "Planetarium tickets cost 8 credits.")]:
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        ingest_file(path, store, settings)
    result = Tutor(store, memory, settings).ask("Compare observatory and planetarium ticket costs.")
    assert {s["source"] for s in result["sources"]} == {"observatory.txt", "planetarium.md"}
    assert "12 credits" in result["answer"] and "8 credits" in result["answer"]


def test_video_probe_and_timestamped_rag(workspace, video_path, monkeypatch):
    settings, store, memory = workspace
    assert 1.9 <= video_duration(video_path) <= 2.1
    monkeypatch.setattr(MediaExtractor, "video", lambda self, path, duration:
                        iter([("A sign says Atlas Observatory opens at 09:30. Tickets cost 12 credits.", 0, duration)]))
    ingest_file(video_path, store, settings)
    result = Tutor(store, memory, settings).ask("What does the observatory sign say about tickets?")
    source = result["sources"][0]
    assert "12 credits" in result["answer"]
    assert source["location"] == "00:00–00:02"
    assert source["start_seconds"] == 0
    assert source["end_seconds"] == 2


@pytest.mark.parametrize("extension,contents", [("doc", b"legacy word"), ("docx", b"bad zip"),
    ("png", b"not an image"), ("mp4", b"not a video"), ("txt", b"\xff\xfe"), ("txt", b"binary\0text"), ("txt", b"")])
def test_invalid_files_leave_no_index(workspace, tmp_path, extension, contents):
    settings, store, _ = workspace
    path = tmp_path / f"invalid.{extension}"
    path.write_bytes(contents)
    with pytest.raises(TutorError):
        ingest_file(path, store, settings)
    assert store.get()["ids"] == []


def test_offline_media_errors_are_actionable(workspace, image_path, scanned_pdf):
    settings, store, _ = workspace
    for path in (image_path, scanned_pdf):
        with pytest.raises(TutorError, match="Gemini"):
            ingest_file(path, store, settings)
    assert store.get()["ids"] == []


def test_docx_embedded_image_is_indexed(workspace, image_path, tmp_path, monkeypatch):
    settings, store, _ = workspace
    doc = WordDocument()
    doc.add_picture(str(image_path))
    path = tmp_path / "illustrated.docx"
    doc.save(path)
    monkeypatch.setattr(MediaExtractor, "image", lambda self, data: "Atlas Observatory ticket price: 12 credits.")
    ingest_file(path, store, settings)
    assert store.get()["metadatas"][0]["location"] == "Embedded image 1"


def test_failed_extraction_leaves_no_partial_index(workspace, scanned_pdf, monkeypatch):
    settings, store, _ = workspace
    def fail(self, data):
        raise RuntimeError("provider unavailable")
    monkeypatch.setattr(MediaExtractor, "pdf_page", fail)
    with pytest.raises(TutorError, match="Could not index"):
        ingest_file(scanned_pdf, store, Settings(root=settings.root, mode="gemini"))
    assert store.get()["ids"] == []


def test_mismatched_image_extension(image_path):
    with pytest.raises(TutorError, match="extension"):
        normalized_image(image_path.read_bytes(), ".jpg")


def test_video_duration_limit_before_provider(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(
        stderr="Duration: 00:03:01.00\n Stream #0:0: Video: h264"))
    with pytest.raises(TutorError, match="three minutes"):
        video_duration(tmp_path / "long.mp4")


@pytest.mark.parametrize("fail", [False, True])
def test_provider_video_cleanup_and_clip_offsets(tmp_path, fail, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-only-placeholder")
    from google.genai import types
    deleted, calls = [], []
    uploaded = SimpleNamespace(name="files/test", uri="https://example.test/video", mime_type="video/mp4",
                               state=SimpleNamespace(name="ACTIVE"))
    def generate(**kwargs):
        calls.append(kwargs)
        if fail:
            raise RuntimeError("provider unavailable")
        return SimpleNamespace(text=json.dumps({"text": "Observatory sign."}),
                               candidates=[SimpleNamespace(finish_reason=types.FinishReason.STOP)])
    extractor = MediaExtractor(Settings(mode="gemini"))
    extractor._client = SimpleNamespace(files=SimpleNamespace(upload=lambda **k: uploaded,
        delete=lambda **k: deleted.append(k)), models=SimpleNamespace(generate_content=generate))
    if fail:
        with pytest.raises(RuntimeError):
            list(extractor.video(tmp_path / "clip.mp4", 35))
    else:
        units = list(extractor.video(tmp_path / "clip.mp4", 35))
        assert [unit[1:] for unit in units] == [(0, 30), (30, 35)]
        assert calls[1]["contents"][0].video_metadata.start_offset == "30s"
        assert calls[1]["contents"][0].video_metadata.end_offset == "35.000s"
    assert deleted == [{"name": "files/test"}]


def test_truncated_provider_output_is_rejected(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-only-placeholder")
    from google.genai import types
    extractor = MediaExtractor(Settings(mode="gemini"))
    extractor._client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **k:
        SimpleNamespace(candidates=[SimpleNamespace(finish_reason=types.FinishReason.MAX_TOKENS)])))
    with pytest.raises(TutorError, match="incomplete"):
        extractor.extract(types.Part.from_bytes(data=b"image", mime_type="image/png"), "Extract")
