import os
from functools import lru_cache

import firebase_admin
from firebase_admin import firestore
from google.auth.credentials import AnonymousCredentials
from google.cloud.firestore import Client


@lru_cache
def firebase_app():
    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "")
    emulator_hosts = [
        os.environ.get("FIREBASE_AUTH_EMULATOR_HOST"),
        os.environ.get("FIRESTORE_EMULATOR_HOST"),
    ]
    if not project:
        raise RuntimeError("GOOGLE_CLOUD_PROJECT is required.")
    if project.startswith("demo-"):
        if not all(host and host.startswith("127.0.0.1:") for host in emulator_hosts):
            raise RuntimeError("Demo projects require both loopback emulators.")
    elif any(emulator_hosts):
        raise RuntimeError("Emulator variables require a demo project.")
    return firebase_admin.initialize_app(options={"projectId": project})


@lru_cache
def database():
    app = firebase_app()
    if os.environ.get("FIRESTORE_EMULATOR_HOST"):
        return Client(project=app.project_id, credentials=AnonymousCredentials())
    return firestore.client(app=app)
