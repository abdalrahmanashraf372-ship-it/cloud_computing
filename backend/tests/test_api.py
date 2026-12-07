from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from firebase_admin import auth
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.firebase_client import database, firebase_app
from app.main import app
from app.rag_routes import resources


def sample_pdf(text: str | None = None) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    if text:
        page = writer.add_blank_page(width=300, height=300)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({
                NameObject("/F1"): DictionaryObject({
                    NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }),
            }),
        })
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 10 200 Td ({text}) Tj ET".encode())
        page.replace_contents(stream)
    result = BytesIO()
    writer.write(result)
    return result.getvalue()


def test_health_and_missing_session():
    client = TestClient(app)
    assert client.get("/api/health").json() == {"status": "ok"}
    for endpoint in ("/api/me", "/api/courses", "/api/history", "/api/admin/courses/set-472/documents"):
        assert client.get(endpoint).status_code == 401


@pytest.mark.emulators
def test_accounts_courses_admin_and_private_history(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCAL_PDF_DIR", str(tmp_path))
    resources.cache_clear()
    app_config = firebase_app()
    assert app_config.project_id.startswith("demo-")
    auth_url = "http://127.0.0.1:9099/identitytoolkit.googleapis.com/v1"
    db = database()
    suffix = uuid4().hex
    password = uuid4().hex
    created_users = []
    created_documents = []

    def account(label):
        email = f"{label}-{suffix}@example.test"
        response = httpx.post(
            f"{auth_url}/accounts:signUp?key=local-emulator",
            json={"email": email, "password": password, "returnSecureToken": True},
        )
        response.raise_for_status()
        record = response.json()
        created_users.append(record["localId"])
        return email, record["localId"], {"Authorization": f"Bearer {record['idToken']}"}

    try:
        email, uid, student_headers = account("student")
        _, other_uid, other_headers = account("other")
        course = db.collection("courses").document(f"test-{suffix}")
        course.set({"code": "TEST", "title": "Temporary test course", "description": "Integration test fixture"})
        created_documents.append(course)
        another_course = db.collection("courses").document(f"other-{suffix}")
        another_course.set({"code": "OTHER", "title": "Other course", "description": "Isolation fixture"})
        created_documents.append(another_course)
        for owner, question in ((uid, "Private question A"), (other_uid, "Private question B")):
            ref = db.collection("users").document(owner).collection("questions").document("sample")
            ref.set({
                "user_id": owner, "course_id": course.id, "question": question, "answer": "Fixture",
                "timestamp": datetime.now(timezone.utc), "sources": [],
            })
            created_documents.append(ref)
        with TestClient(app) as client:
            assert client.get("/api/me", headers=student_headers).json() == {
                "uid": uid, "email": email, "admin": False,
            }
            assert client.get("/api/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
            assert client.get("/api/courses", headers=student_headers).status_code == 200
            assert client.get(f"/api/courses/{course.id}", headers=student_headers).json()["code"] == "TEST"
            history = client.get(f"/api/history?user_id={other_uid}", headers=student_headers)
            assert [item["question"] for item in history.json()] == ["Private question A"]
            history = client.get("/api/history", headers=other_headers)
            assert [item["question"] for item in history.json()] == ["Private question B"]
            endpoint = f"/api/admin/courses/{course.id}/documents"
            assert client.get(endpoint, headers=student_headers).status_code == 403
            auth.set_custom_user_claims(uid, {"admin": True}, app=app_config)
            response = httpx.post(
                f"{auth_url}/accounts:signInWithPassword?key=local-emulator",
                json={"email": email, "password": password, "returnSecureToken": True},
            )
            response.raise_for_status()
            admin_headers = {"Authorization": f"Bearer {response.json()['idToken']}"}
            result = client.get(endpoint, headers=admin_headers)
            assert result.status_code == 200
            assert result.json() == []
            pdf = sample_pdf("Cloud Run scales containers automatically.")
            upload = f"{endpoint}?filename=lecture.pdf"
            assert client.post(upload, headers={**student_headers, "Content-Type": "application/pdf"},
                               content=pdf).status_code == 403
            pdf_headers = {**admin_headers, "Content-Type": "application/pdf"}
            assert client.post(upload, headers=pdf_headers, content=sample_pdf()).status_code == 422
            assert client.post(upload, headers=pdf_headers, content=b"not a PDF").status_code == 422
            uploaded = client.post(upload, headers=pdf_headers, content=pdf)
            assert uploaded.status_code == 201, uploaded.text
            doc = uploaded.json()
            assert doc["page_count"] == 2
            assert (tmp_path / "courses" / course.id / (doc["id"] + ".pdf")).read_bytes() == pdf
            payload = {"question": "How does Cloud Run scale containers?"}
            ask = f"/api/courses/{course.id}/questions"
            answer = client.post(ask, headers=student_headers, json=payload)
            assert answer.status_code == 201, answer.text
            assert answer.json()["sources"] == [
                {"document_id": doc["id"], "filename": "lecture.pdf", "page": 2, "citation": 1},
            ]
            history = client.get("/api/history", headers=student_headers).json()
            assert answer.json()["id"] == history[0]["id"]
            unrelated = client.post(ask, headers=student_headers, json={"question": "Who painted the Mona Lisa?"})
            assert unrelated.status_code == 201
            assert unrelated.json()["sources"] == []
            other_course_answer = client.post(f"/api/courses/{another_course.id}/questions",
                                              headers=student_headers, json=payload)
            assert other_course_answer.status_code == 201
            assert other_course_answer.json()["sources"] == []
            assert client.get("/api/admin/usage", headers=student_headers).status_code == 403
            assert client.get("/api/admin/usage", headers=admin_headers).json()["questions"] >= 5
            remove = f"{endpoint}/{doc['id']}"
            assert client.delete(remove, headers=student_headers).status_code == 403
            assert client.delete(remove, headers=admin_headers).status_code == 204
            assert client.delete(remove, headers=admin_headers).status_code == 204
            assert not list(tmp_path.rglob("*.pdf"))
            assert client.post(ask, headers=student_headers, json=payload).json()["sources"] == []
    finally:
        resources.cache_clear()
        for course_id in (f"test-{suffix}", f"other-{suffix}"):
            for collection in ("chunks", "documents"):
                for snapshot in db.collection("courses").document(course_id).collection(collection).stream():
                    snapshot.reference.delete()
        for uid in created_users:
            for root, collection in (("users", "questions"), ("rate_limits", "operations")):
                for snapshot in db.collection(root).document(uid).collection(collection).stream():
                    snapshot.reference.delete()
        for ref in reversed(created_documents):
            ref.delete()
        for uid in created_users:
            auth.delete_user(uid, app=app_config)
