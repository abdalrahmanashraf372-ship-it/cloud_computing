from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth

from .firebase_client import firebase_app

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Student:
    uid: str
    email: str | None
    admin: bool


def current_student(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Student:
    if credentials:
        try:
            claims = auth.verify_id_token(credentials.credentials, app=firebase_app())
        except auth.CertificateFetchError as exc:
            raise HTTPException(503, "Sign-in verification is temporarily unavailable.") from exc
        except (ValueError, auth.InvalidIdTokenError):
            pass
        else:
            return Student(claims["uid"], claims.get("email"), claims.get("admin") is True)
    raise HTTPException(401, "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"})


def require_admin(student: Annotated[Student, Depends(current_student)]) -> Student:
    if not student.admin:
        raise HTTPException(403, "Administrator access is required.")
    return student
