from datetime import datetime, timezone
from typing import Literal

from google.cloud.firestore import Query, transactional
from pydantic import BaseModel


class Course(BaseModel):
    id: str
    code: str
    title: str
    description: str


class Document(BaseModel):
    id: str
    filename: str
    status: Literal["pending", "ready", "failed", "removing"]
    page_count: int | None = None


class Source(BaseModel):
    document_id: str
    filename: str
    page: int
    citation: int | None = None


class Question(BaseModel):
    id: str
    user_id: str
    course_id: str
    question: str
    answer: str
    timestamp: datetime
    sources: list[Source]


class Repository:
    def __init__(self, db):
        self.db = db

    def courses(self) -> list[Course]:
        return [
            Course(**snapshot.to_dict(), id=snapshot.id)
            for snapshot in self.db.collection("courses").order_by("code").stream()
        ]

    def course(self, course_id: str) -> Course | None:
        snapshot = self.db.collection("courses").document(course_id).get()
        if snapshot.exists:
            return Course(**snapshot.to_dict(), id=snapshot.id)
        return None

    def documents(self, course_id: str) -> list[Document]:
        collection = self.db.collection("courses").document(course_id).collection("documents")
        return [
            Document.model_validate({**snapshot.to_dict(), "id": snapshot.id})
            for snapshot in collection.order_by("filename").stream()
        ]

    def history(self, uid: str, limit: int) -> list[Question]:
        collection = self.db.collection("users").document(uid).collection("questions")
        query = collection.order_by("timestamp", direction=Query.DESCENDING).limit(limit)
        return [
            Question(**snapshot.to_dict(), id=snapshot.id)
            for snapshot in query.stream()
        ]

    def save_question(self, uid: str, course_id: str, text: str, answer: str, sources: list[Source]) -> Question:
        ref = self.db.collection("users").document(uid).collection("questions").document()
        entry = Question(id=ref.id, user_id=uid, course_id=course_id, question=text, answer=answer,
                         timestamp=datetime.now(timezone.utc), sources=sources)
        ref.create(entry.model_dump(exclude={"id"}))
        return entry

    def allow(self, uid: str, operation: str, limit: int, seconds: int) -> bool:
        ref = self.db.collection("rate_limits").document(uid).collection("operations").document(operation)
        window = int(datetime.now(timezone.utc).timestamp()) // seconds

        @transactional
        def increment(transaction):
            record = ref.get(transaction=transaction).to_dict() or {}
            count = record["count"] if record.get("window") == window else 0
            if count >= limit:
                return False
            transaction.set(ref, {"window": window, "count": count + 1})
            return True

        return increment(self.db.transaction())

    def course_collection(self, course_id: str, name: str):
        return self.db.collection("courses").document(course_id).collection(name)
