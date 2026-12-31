"""The local web server that the FileFinder window talks to."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from filefinder import __version__
from filefinder.security import LocalOnlyMiddleware


class Health(BaseModel):
    status: str
    version: str


def create_app(*, token: str, host: str, static_dir: Path) -> FastAPI:
    """Build the server. `host` is the exact address and port it will use."""
    # The built-in docs pages load scripts from the internet, so they are off.
    # FastAPI can export usage data if environment variables ask it to. Never allow that.
    app = FastAPI(
        title="FileFinder",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False},
    )
    app.add_middleware(LocalOnlyMiddleware, token=token, host=host)

    @app.get("/api/health")
    def health() -> Health:
        return Health(status="ok", version=__version__)

    app.mount("/", StaticFiles(directory=static_dir, html=True), name="interface")
    return app
