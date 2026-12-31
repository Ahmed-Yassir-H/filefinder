"""The local web server that the FileFinder window talks to."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from filefinder import __version__
from filefinder.embedder import Embedder
from filefinder.indexer import Indexer, Progress
from filefinder.scanner import FolderRefused, check_new_folder
from filefinder.search import Mode, Searcher, SearchResults
from filefinder.security import LocalOnlyMiddleware
from filefinder.store import Store

FolderPicker = Callable[[], str | None]


class Health(BaseModel):
    status: str
    version: str
    can_browse: bool


class NewFolder(BaseModel):
    path: Annotated[str, Field(max_length=4096)]


class PickedFolder(BaseModel):
    path: str | None


class FolderInfo(BaseModel):
    id: int
    path: str
    problem: str
    file_count: int


class FileProblem(BaseModel):
    path: str
    message: str


class Query(BaseModel):
    text: Annotated[str, Field(max_length=500)]
    mode: Mode = Mode.COMBINED


def create_app(
    *,
    token: str,
    host: str,
    static_dir: Path,
    data_dir: Path,
    pick_folder: FolderPicker | None,
    embedder: Embedder | None,
) -> FastAPI:
    """Build the server. `host` is the exact address and port it will use."""
    store = Store(data_dir / "index.db")
    indexer = Indexer(store, data_dir, embedder)
    searcher = Searcher(store, embedder)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        indexer.start()
        yield
        indexer.stop()

    # The built-in docs pages load scripts from the internet, so they are off.
    # FastAPI can export usage data if environment variables ask it to. Never allow that.
    app = FastAPI(
        title="FileFinder",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False},
        lifespan=lifespan,
    )
    app.add_middleware(LocalOnlyMiddleware, token=token, host=host)

    @app.get("/api/health")
    def health() -> Health:
        return Health(status="ok", version=__version__, can_browse=pick_folder is not None)

    @app.get("/api/folders")
    def folders() -> list[FolderInfo]:
        return [
            FolderInfo(id=f.id, path=str(f.path), problem=f.problem, file_count=f.file_count)
            for f in store.folders()
        ]

    @app.post("/api/folders", status_code=201)
    def add_folder(folder: NewFolder) -> None:
        try:
            path = check_new_folder(folder.path, [f.path for f in store.folders()], data_dir)
        except FolderRefused as error:
            raise HTTPException(400, str(error)) from error
        indexer.request(store.add_folder(path))

    @app.post("/api/folders/pick")
    def pick() -> PickedFolder:
        if pick_folder is None:
            raise HTTPException(409, "Browsing for a folder only works in the app window.")
        return PickedFolder(path=pick_folder())

    @app.delete("/api/folders/{folder_id}", status_code=204)
    def remove_folder(folder_id: int) -> None:
        if not store.remove_folder(folder_id):
            raise HTTPException(404, "That folder has already been removed.")

    @app.post("/api/scan", status_code=202)
    def scan() -> None:
        for folder in store.folders():
            indexer.request(folder.id)

    @app.get("/api/progress")
    def progress() -> Progress:
        return indexer.progress()

    @app.get("/api/problems")
    def problems() -> list[FileProblem]:
        return [FileProblem(path=f.path, message=f.message) for f in store.problems()]

    # POST, so that questions never end up in addresses, history or logs.
    @app.post("/api/search")
    def search(query: Query) -> SearchResults:
        return searcher.search(query.text, query.mode)

    app.mount("/", StaticFiles(directory=static_dir, html=True), name="interface")
    return app
