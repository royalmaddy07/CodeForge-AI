"""Validated multimodal ingestion with repeat-safe, source-addressed chunks."""
import argparse
import hashlib
import io
from pathlib import Path
import zipfile
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader, PdfWriter
from codeforge.config import Settings, TutorError
from codeforge.media import IMAGE_TYPES, VIDEO_TYPES, MAX_VISUAL_UNITS, MediaExtractor, normalized_image, timestamp, video_duration
from codeforge.storage.vectors import get_vector_store

SUPPORTED_EXTENSIONS = ("pdf", "docx", "txt", "md", "png", "jpg", "jpeg", "webp", "mp4", "mpeg4", "mov", "m4v", "webm", "avi", "mpeg", "mpg")
EXTRACTOR_VERSION = "multimodal-v1"
MAX_VIDEO_BYTES = 50 * 1024 * 1024
MAX_EXTRACTED_CHARS = 2_000_000
PDF_DRAWING_OPERATORS = {b"S", b"s", b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*", b"sh", b"INLINE IMAGE"}


def upload_limit(suffix, settings):
    return MAX_VIDEO_BYTES if suffix.lower() in VIDEO_TYPES else settings.max_upload_bytes


def validate_upload(path, settings):
    if path.suffix.lower().lstrip(".") not in SUPPORTED_EXTENSIONS:
        raise TutorError("Unsupported file type. Use PDF, DOCX, TXT, Markdown, PNG, JPEG, WebP, or a supported video. Convert legacy .doc files to .docx first.")
    if path.stat().st_size > upload_limit(path.suffix, settings):
        limit = "50 MB" if path.suffix.lower() in VIDEO_TYPES else "10 MB"
        raise TutorError(f"File exceeds the {limit} upload limit.")
    if not path.stat().st_size:
        raise TutorError("The file is empty. Upload a file with readable content.")


def _unit(text, source_type, page, location, **extra):
    return Document(page_content=text, metadata={"source_type": source_type, "page": page, "location": location, **extra})


def _pdf_documents(path, extractor):
    if not path.read_bytes().startswith(b"%PDF-"):
        raise TutorError("Please provide a valid PDF file.")
    reader = PdfReader(path)
    if reader.is_encrypted:
        raise TutorError("Encrypted PDFs are not supported. Upload an unlocked copy.")
    if len(reader.pages) > 200:
        raise TutorError("PDF exceeds the 200 page limit.")
    visual_pages = []
    texts = []
    for i, page in enumerate(reader.pages):
        texts.append(page.extract_text() or "")
        resources = page.get("/Resources", {})
        if hasattr(resources, "get_object"):
            resources = resources.get_object()
        content = page.get_contents()
        has_drawings = content is not None and any(operator in PDF_DRAWING_OPERATORS for _, operator in content.operations)
        if resources.get("/XObject") or has_drawings:
            visual_pages.append(i)
    if len(visual_pages) > MAX_VISUAL_UNITS:
        raise TutorError("PDFs can contain at most 20 visual/scanned pages per upload. Split this PDF into smaller files.")
    if visual_pages and extractor.settings.mode == "offline":
        raise TutorError("This PDF contains images, diagrams, or scans. Select Gemini mode to include their content.")
    documents = []
    for i, page in enumerate(reader.pages):
        text = texts[i]
        extraction = "text"
        if i in visual_pages:
            writer = PdfWriter()
            writer.add_page(page)
            data = io.BytesIO()
            writer.write(data)
            visual_text = extractor.pdf_page(data.getvalue())
            text = "\n\n".join(part for part in [text, visual_text] if part.strip())
            extraction = "text-and-vision" if texts[i].strip() else "vision"
        documents.append(_unit(text, "pdf", i + 1, f"Page {i + 1}", extraction=extraction))
    return documents


def _docx_documents(path, extractor):
    from docx import Document as WordDocument
    from docx.table import Table
    # Bound expanded ZIP size before opening the Word parser.
    with zipfile.ZipFile(path) as archive:
        if len(archive.infolist()) > 2000 or sum(info.file_size for info in archive.infolist()) > 50 * 1024 * 1024:
            raise TutorError("Word document is too large when expanded. Split it into smaller files.")
        if "word/document.xml" not in archive.namelist():
            raise TutorError("Please provide a valid DOCX document.")
    document = WordDocument(path)
    documents = []
    blocks = []
    heading = "Document"

    def flush():
        if blocks:
            index = len(documents) + 1
            documents.append(_unit("\n".join(blocks), "docx", index, f"Section {index}: {heading}", extraction="text"))
            blocks.clear()

    for block in document.iter_inner_content():
        if isinstance(block, Table):
            blocks.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
        else:
            if block.style and block.style.name.startswith("Heading"):
                flush()
                heading = block.text
            if block.text.strip():
                blocks.append(block.text)
        if sum(map(len, blocks)) > 10_000:
            flush()
    flush()
    for section in document.sections:
        for part in (section.header, section.footer):
            text = "\n".join(p.text for p in part.paragraphs if p.text.strip())
            if text and not any(d.page_content == text for d in documents):
                documents.append(_unit(text, "docx", len(documents) + 1, "Header / footer", extraction="text"))
    images = [rel.target_part for rel in document.part.rels.values()
              if rel.reltype.endswith("/image") and not rel.is_external]
    if len(images) > MAX_VISUAL_UNITS:
        raise TutorError("Word documents can contain at most 20 embedded images per upload.")
    for i, image in enumerate(images, 1):
        data = normalized_image(image.blob)
        documents.append(_unit(extractor.image(data), "docx", len(documents) + 1,
                               f"Embedded image {i}", extraction="vision"))
    return documents


def _text_documents(path):
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise TutorError("Text files must use UTF-8 encoding. Save the file as UTF-8 and retry.") from exc
    if "\x00" in text:
        raise TutorError("This file contains binary data. Upload a UTF-8 text file.")
    documents = []
    lines = text.splitlines()
    for start in range(0, len(lines), 40):
        end = min(start + 40, len(lines))
        documents.append(_unit("\n".join(lines[start:end]), "text", len(documents) + 1,
                               f"Lines {start + 1}–{end}", extraction="text",
                               line_start=start + 1, line_end=end))
    return documents


def ingest_file(file_path, store=None, settings=None, source_name=None):
    settings = settings or Settings.from_env()
    path = Path(file_path)
    extractor = MediaExtractor(settings)
    try:
        validate_upload(path, settings)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        source = str(source_name or path.name).replace("\\", "/").rsplit("/", 1)[-1]
        store = store if store is not None else get_vector_store(settings)
        existing = store.get(where={"$and": [{"document_id": digest}, {"source": source},
                                            {"extractor_version": EXTRACTOR_VERSION}]})
        if existing["ids"]:
            return {"pages": len({m["page"] for m in existing["metadatas"]}), "chunks": len(existing["ids"]), "added": 0}
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            documents = _pdf_documents(path, extractor)
        elif suffix == ".docx":
            documents = _docx_documents(path, extractor)
        elif suffix in {".txt", ".md"}:
            documents = _text_documents(path)
        elif suffix in IMAGE_TYPES:
            data = normalized_image(path.read_bytes(), suffix)
            documents = [_unit(extractor.image(data), "image", 1, "Image", extraction="vision")]
        else:
            duration = video_duration(path)
            documents = [_unit(text, "video", i, f"{timestamp(start)}–{timestamp(end)}",
                               extraction="transcript-and-vision", start_seconds=start, end_seconds=end)
                         for i, (text, start, end) in enumerate(extractor.video(path, duration), 1)]
        if sum(len(d.page_content) for d in documents) > MAX_EXTRACTED_CHARS:
            raise TutorError("Extracted content is too large. Split the file into smaller uploads.")
        for document in documents:
            document.metadata.update(source=source, document_id=digest, extractor_version=EXTRACTOR_VERSION)
        chunks = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=120).split_documents(documents)
        chunks = [c for c in chunks if c.page_content.strip()]
        if not chunks:
            raise TutorError("No readable text or recognizable content found in the file.")
        ids = [hashlib.sha256(f"{EXTRACTOR_VERSION}:{digest}:{source}:{c.metadata['page']}:{i}:{c.page_content}".encode()).hexdigest()
               for i, c in enumerate(chunks)]
        store.add_documents(chunks, ids=ids)
        return {"pages": len(documents), "chunks": len(chunks), "added": len(chunks)}
    except TutorError:
        raise
    except Exception as exc:
        raise TutorError("Could not index this file. Check the format, API credentials, quota, and connection.") from exc
    finally:
        extractor.close()


def ingest_pdf(file_path, store=None, settings=None, source_name=None):
    """Compatibility entry point for existing PDF callers."""
    if Path(file_path).suffix.lower() != ".pdf":
        raise TutorError("Please provide a valid PDF file.")
    return ingest_file(file_path, store, settings, source_name)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--session", default="default")
    args = parser.parse_args()
    try:
        print(ingest_file(args.file, store=get_vector_store(namespace=args.session)))
    except TutorError as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
