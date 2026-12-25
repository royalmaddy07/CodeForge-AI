"""PDF ingestion with content-addressed IDs and repeat-safe insertion."""
import argparse
import hashlib
from pathlib import Path
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from codeforge.config import Settings, TutorError
from codeforge.storage.vectors import get_vector_store

def ingest_pdf(file_path, store=None, settings=None, source_name=None):
    settings = settings or Settings.from_env()
    path = Path(file_path)
    try:
        if path.stat().st_size > settings.max_upload_bytes:
            raise TutorError("PDF exceeds the 10 MB upload limit.")
        if path.suffix.lower() != ".pdf" or not path.read_bytes().startswith(b"%PDF-"):
            raise TutorError("Please provide a valid PDF file.")
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise TutorError("Encrypted PDFs are not supported. Upload an unlocked copy.")
        if len(reader.pages) > 200:
            raise TutorError("PDF exceeds the 200 page limit.")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        source = Path(source_name or path.name).name
        documents = [Document(page_content=page.extract_text() or "", metadata={"source": source, "page": i+1, "document_id": digest})
                     for i, page in enumerate(reader.pages)]
        chunks = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=120).split_documents(documents)
        chunks = [c for c in chunks if c.page_content.strip()]
        if not chunks:
            raise TutorError("No readable text found. Scanned PDFs require OCR before upload.")
        store = store if store is not None else get_vector_store(settings)
        ids = [hashlib.sha256(f"{digest}:{source}:{c.metadata['page']}:{i}:{c.page_content}".encode()).hexdigest() for i,c in enumerate(chunks)]
        existing = set(store.get(ids=ids)["ids"])
        pending = [(c, id_) for c,id_ in zip(chunks,ids) if id_ not in existing]
        if pending:
            store.add_documents([c for c,_ in pending], ids=[id_ for _,id_ in pending])
        return {"pages": len(documents), "chunks": len(chunks), "added": len(pending)}
    except TutorError:
        raise
    except Exception as exc:
        raise TutorError("Could not index PDF. Check the file, API credentials, quota, and connection.") from exc

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--session", default="default")
    args = parser.parse_args()
    try:
        print(ingest_pdf(args.pdf, store=get_vector_store(namespace=args.session)))
    except TutorError as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
