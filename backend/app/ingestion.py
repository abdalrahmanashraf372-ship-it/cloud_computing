import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import os

from google.cloud import storage
from google.api_core.exceptions import NotFound
from pypdf import PdfReader

MAX_BYTES = 8 * 1024 * 1024
MAX_PAGES = 40
MAX_CHUNKS = 100


class InvalidPDF(ValueError):
    pass


@dataclass(frozen=True)
class Passage:
    page: int
    text: str


def extract_pdf(data: bytes) -> tuple[int, list[Passage]]:
    if not data.startswith(b"%PDF-"):
        raise InvalidPDF("Choose a valid PDF file.")
    passages = []
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise InvalidPDF("Password-protected PDFs are unsupported.")
        page_count = len(reader.pages)
        if page_count > MAX_PAGES:
            raise InvalidPDF(f"Use a PDF with at most {MAX_PAGES} pages.")
        for page_number, page in enumerate(reader.pages, start=1):
            text = re.sub(r"\s+", " ", page.extract_text()).strip()
            start = 0
            while start < len(text):
                end = min(start + 1200, len(text))
                if end < len(text):
                    boundary = text.rfind(" ", start + 900, end)
                    if boundary != -1:
                        end = boundary
                passages.append(Passage(page_number, text[start:end].strip()))
                if len(passages) > MAX_CHUNKS:
                    raise InvalidPDF("This PDF contains too much text. Split it into smaller PDFs.")
                if end == len(text):
                    break
                start = end - 150
    except InvalidPDF:
        raise
    except Exception as exc:
        raise InvalidPDF("This PDF could not be read. Re-export it as a text-based PDF.") from exc
    if not any(any(char.isalnum() for char in part.text) for part in passages):
        raise InvalidPDF("No readable text was found. Upload a searchable PDF.")
    return page_count, passages


class Originals:
    def __init__(self, project: str):
        self.local = project.startswith("demo-")
        if self.local:
            self.root = Path(os.getenv("LOCAL_PDF_DIR", "../.local/pdfs"))
        else:
            self.bucket = storage.Client(project=project).bucket(os.environ["PDF_BUCKET"])

    def save(self, key: str, data: bytes) -> None:
        if self.local:
            path = self.root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as file:
                file.write(data)
        else:
            self.bucket.blob(key).upload_from_string(
                data, content_type="application/pdf", if_generation_match=0, timeout=30,
            )

    def remove(self, key: str) -> None:
        if self.local:
            (self.root / key).unlink(missing_ok=True)
        else:
            try:
                self.bucket.blob(key).delete(timeout=20)
            except NotFound:
                pass
