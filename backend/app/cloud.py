from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .main import app

frontend = Path("/app/frontend")
app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="frontend-assets")


@app.get("/{route:path}", include_in_schema=False)
def spa(route: str):
    if route == "api" or route.startswith("api/"):
        raise HTTPException(404, "API route not found.")
    return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})
