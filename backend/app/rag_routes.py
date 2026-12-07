import logging
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from google.api_core.exceptions import GoogleAPIError
from google.cloud.firestore_v1.base_query import FieldFilter
from google.cloud.firestore_v1.vector import Vector
from pydantic import BaseModel, StringConstraints
from starlette.concurrency import run_in_threadpool

from .ai import AIUnavailable, Gemini
from .auth import Student, current_student, require_admin
from .db import Document, Question, Repository
from .firebase_client import database, firebase_app
from .ingestion import MAX_BYTES, InvalidPDF, Originals, extract_pdf
from .retrieval import answer_question

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")
CourseId = Annotated[str, Path(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]
DocumentId = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]
Identity = Annotated[Student, Depends(current_student)]
Admin = Annotated[Student, Depends(require_admin)]


class QuestionInput(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1500)]


@lru_cache
def resources() -> tuple[Originals, Gemini | None]:
    project = firebase_app().project_id
    return Originals(project), None if project.startswith("demo-") else Gemini(project)


def course_store(course_id: str) -> Repository:
    store = Repository(database())
    if store.course(course_id) is None:
        raise HTTPException(404, "Course not found.")
    return store


def check_rate(store: Repository, uid: str, operation: str, limit: int, seconds: int):
    if not store.allow(uid, operation, limit, seconds):
        raise HTTPException(429, "Request limit reached. Please wait and try again.",
                            headers={"Retry-After": str(seconds)})


@router.post("/courses/{course_id}/questions", status_code=201)
def ask(course_id: CourseId, payload: QuestionInput, student: Identity) -> Question:
    store = course_store(course_id)
    check_rate(store, student.uid, "ask", 8, 60)
    _, ai = resources()
    try:
        answer, sources = answer_question(store.course_collection(course_id, "chunks"), payload.question, ai)
    except AIUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return store.save_question(student.uid, course_id, payload.question, answer, sources)


def index_pdf(course_id: str, filename: str, data: bytes) -> Document:
    try:
        page_count, pages = extract_pdf(data)
    except InvalidPDF as exc:
        raise HTTPException(422, str(exc)) from exc
    originals, ai = resources()
    document_id = uuid4().hex
    document = Document(id=document_id, filename=filename, status="ready", page_count=page_count)
    key = f"courses/{course_id}/{document_id}.pdf"
    store = Repository(database())
    documents = store.course_collection(course_id, "documents")
    chunks = store.course_collection(course_id, "chunks")
    batch = store.db.batch()
    try:
        if ai:
            # The embedding model accepts one input per request.
            with ThreadPoolExecutor(max_workers=4) as pool:
                vectors = list(pool.map(lambda part: ai.embed(part.text, query=False), pages))
        else:
            vectors = [None] * len(pages)
        for i, (part, vector) in enumerate(zip(pages, vectors, strict=True)):
            fields = {"document_id": document_id, "filename": filename, "page": part.page, "text": part.text}
            if vector is not None:
                fields["embedding"] = Vector(vector)
            batch.create(chunks.document(f"{document_id}-{i}"), fields)
        originals.save(key, data)
        batch.create(documents.document(document_id), document.model_dump(exclude={"id"}))
        batch.commit()
    except (AIUnavailable, OSError, GoogleAPIError) as exc:
        # A lost Firestore response can leave the batch committed. Keep the original
        # when commit was attempted so a successfully indexed document stays intact.
        logger.warning("pdf_index_failed", extra={"document_id": document_id, "error_type": type(exc).__name__})
        raise HTTPException(503, "PDF indexing failed. Refresh the inventory before retrying.") from exc
    return document


@router.post("/admin/courses/{course_id}/documents", status_code=201)
async def upload(
    course_id: CourseId,
    request: Request,
    student: Admin,
    filename: Annotated[str, Query(min_length=5, max_length=160)],
) -> Document:
    if request.headers.get("content-type", "").partition(";")[0].lower() != "application/pdf":
        raise HTTPException(415, "Upload a PDF file.")
    if (not filename.casefold().endswith(".pdf")
            or any(ord(char) < 32 or char in "/\\" for char in filename)):
        raise HTTPException(422, "Choose a valid PDF filename.")
    store = await run_in_threadpool(course_store, course_id)
    await run_in_threadpool(check_rate, store, student.uid, "upload", 4, 600)
    data = bytearray()
    async for block in request.stream():
        if len(data) + len(block) > MAX_BYTES:
            raise HTTPException(413, "Use a PDF of 8 MB or less.")
        data.extend(block)
    return await run_in_threadpool(index_pdf, course_id, filename, bytes(data))


@router.delete("/admin/courses/{course_id}/documents/{document_id}", status_code=204)
def remove(course_id: CourseId, document_id: DocumentId, _: Admin) -> Response:
    store = course_store(course_id)
    ref = store.course_collection(course_id, "documents").document(document_id)
    if not ref.get().exists:
        return Response(status_code=204)
    chunks = store.course_collection(course_id, "chunks").where(filter=FieldFilter("document_id", "==", document_id))
    batch = store.db.batch()
    for snapshot in chunks.stream():
        batch.delete(snapshot.reference)
    batch.update(ref, {"status": "removing"})
    batch.commit()
    originals, _ = resources()
    try:
        originals.remove(f"courses/{course_id}/{document_id}.pdf")
    except (OSError, GoogleAPIError) as exc:
        raise HTTPException(503, "Could not remove the stored PDF. Retry removal.") from exc
    ref.delete()
    return Response(status_code=204)
