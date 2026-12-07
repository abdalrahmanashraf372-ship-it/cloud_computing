import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse
from google.api_core.exceptions import GoogleAPIError

from .auth import Student, current_student, require_admin
from .db import Course, Document, Question, Repository
from .firebase_client import database, firebase_app
from .rag_routes import router as rag_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    firebase_app()
    yield


app = FastAPI(title="ECU Course Assistant", version="0.3.0", lifespan=lifespan)


def repository() -> Repository:
    return Repository(database())


Store = Annotated[Repository, Depends(repository)]
Identity = Annotated[Student, Depends(current_student)]
Admin = Annotated[Student, Depends(require_admin)]
CourseId = Annotated[str, Path(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]


@app.exception_handler(GoogleAPIError)
async def database_error(_: Request, exc: GoogleAPIError):
    logger.error("firestore_request_failed", extra={"error_type": type(exc).__name__})
    return JSONResponse(status_code=503, content={"detail": "Data is temporarily unavailable."})


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/me")
def me(student: Identity) -> Student:
    return student


@app.get("/api/courses")
def courses(_: Identity, store: Store) -> list[Course]:
    return store.courses()


@app.get("/api/courses/{course_id}")
def course(course_id: CourseId, _: Identity, store: Store) -> Course:
    result = store.course(course_id)
    if result is None:
        raise HTTPException(404, "Course not found.")
    return result


@app.get("/api/history")
def history(student: Identity, store: Store, limit: Annotated[int, Query(ge=1, le=100)] = 30) -> list[Question]:
    return store.history(student.uid, limit)


@app.get("/api/admin/courses/{course_id}/documents")
def documents(course_id: CourseId, _: Admin, store: Store) -> list[Document]:
    if store.course(course_id) is None:
        raise HTTPException(404, "Course not found.")
    return store.documents(course_id)


@app.get("/api/admin/usage")
def usage(_: Admin, store: Store):
    return {"questions": store.db.collection_group("questions").count().get()[0][0].value}


app.include_router(rag_router)
