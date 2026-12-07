import argparse
import os

from firebase_admin import auth

from .firebase_client import database, firebase_app


def main():
    parser = argparse.ArgumentParser(description="Seed local demo courses and optionally grant admin.")
    parser.add_argument("--admin-email")
    options = parser.parse_args()
    if not os.getenv("GOOGLE_CLOUD_PROJECT", "").startswith("demo-"):
        parser.error("This command requires an emulator demo project.")
    db = database()
    db.collection("courses").document("set-472").set({
        "code": "SET 472", "title": "Cloud Computing",
        "description": "Cloud services, deployment models, scalability and operations.",
    })
    if options.admin_email:
        app = firebase_app()
        user = auth.get_user_by_email(options.admin_email, app=app)
        auth.set_custom_user_claims(user.uid, {**(user.custom_claims or {}), "admin": True}, app=app)
        print("Local admin claim set. Sign out and back in to refresh the session.")
    else:
        print("Local course catalog seeded.")


if __name__ == "__main__":
    main()
