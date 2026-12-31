"""The local web server that the FileFinder window talks to."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from filefinder import __version__
from filefinder.answers import (
    MAX_PASSAGES,
    Answer,
    Answerer,
    AnswerFailed,
    Cancelled,
    ChatModel,
    ModelState,
)
from filefinder.embedder import Embedder
from filefinder.indexer import Indexer, Progress
from filefinder.opener import CannotOpen, Launcher, open_document
from filefinder.reader_process import Reader
from filefinder.readers import SUPPORTED_EXTENSIONS
from filefinder.scanner import FolderRefused, check_new_folder
from filefinder.search import Mode, Searcher, SearchResults
from filefinder.security import LocalOnlyMiddleware
from filefinder.store import Filters, open_store
from filefinder.watcher import Watcher

FolderPicker = Callable[[], str | None]

# Dates outside this range are treated as its ends, so no date can cause an error.
EARLIEST_DATE = date(1980, 1, 1)
LATEST_DATE = date(2100, 1, 1)


class Theme(StrEnum):
    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


class ThemeChoice(BaseModel):
    theme: Theme


class Health(BaseModel):
    status: str
    version: str
    can_browse: bool
    theme: Theme
    index_was_reset: bool


class NewFolder(BaseModel):
    path: Annotated[str, Field(max_length=4096)]


class PickedFolder(BaseModel):
    path: str | None


class AnswerSettings(BaseModel):
    enabled: bool
    state: ModelState | None  # not checked while answers are off


class AnswerChoice(BaseModel):
    enabled: bool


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
    extensions: Annotated[list[str], Field(max_length=len(SUPPORTED_EXTENSIONS))] = []
    folder_id: int | None = None
    modified_from: date | None = None
    modified_to: date | None = None

    def filters(self) -> Filters:
        return Filters(
            frozenset(self.extensions),
            self.folder_id,
            _midnight_ns(self.modified_from) if self.modified_from else None,
            # The last day counts too, so stop at the midnight after it.
            _midnight_ns(self.modified_to, days_later=1) if self.modified_to else None,
        )


def _midnight_ns(day: date, days_later: int = 0) -> int:
    """The start of a day in this computer's own time zone."""
    day = min(max(day, EARLIEST_DATE), LATEST_DATE) + timedelta(days=days_later)
    return int(datetime.combine(day, time.min).timestamp()) * 1_000_000_000


def create_app(
    *,
    token: str,
    host: str,
    static_dir: Path,
    data_dir: Path,
    pick_folder: FolderPicker | None,
    embedder: Embedder | None,
    launch: Launcher,
    reader: Reader,
    chat_model: ChatModel,
) -> FastAPI:
    """Build the server. `host` is the exact address and port it will use."""
    store, index_was_reset = open_store(data_dir / "index.db")
    indexer = Indexer(store, data_dir, embedder, reader)
    searcher = Searcher(store, embedder)
    answerer = Answerer(chat_model)
    watcher = Watcher(store, data_dir, indexer.request)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        watcher.start()
        indexer.start()
        yield
        answerer.cancel()
        watcher.stop()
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
        return Health(
            status="ok",
            version=__version__,
            can_browse=pick_folder is not None,
            theme=Theme(store.setting("theme", Theme.SYSTEM)),
            index_was_reset=index_was_reset,
        )

    @app.put("/api/theme", status_code=204)
    def set_theme(choice: ThemeChoice) -> None:
        store.save_setting("theme", choice.theme)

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
        folder_id = store.add_folder(path)
        # Watch first, so nothing that changes during the scan is missed.
        watcher.sync()
        indexer.request(folder_id)

    @app.post("/api/folders/pick")
    def pick() -> PickedFolder:
        if pick_folder is None:
            raise HTTPException(409, "Browsing for a folder only works in the app window.")
        return PickedFolder(path=pick_folder())

    @app.delete("/api/folders/{folder_id}", status_code=204)
    def remove_folder(folder_id: int) -> None:
        if not store.remove_folder(folder_id):
            raise HTTPException(404, "That folder has already been removed.")
        watcher.sync()

    @app.post("/api/scan", status_code=202)
    def scan() -> None:
        for folder in store.folders():
            indexer.request(folder.id)

    @app.post("/api/pause", status_code=204)
    def pause() -> None:
        indexer.pause()

    @app.post("/api/resume", status_code=204)
    def resume() -> None:
        indexer.resume()

    @app.get("/api/progress")
    def progress() -> Progress:
        return indexer.progress()

    @app.get("/api/problems")
    def problems() -> list[FileProblem]:
        return [FileProblem(path=f.path, message=f.message) for f in store.problems()]

    # POST, so that questions never end up in addresses, history or logs.
    @app.post("/api/search")
    def search(query: Query) -> SearchResults:
        return searcher.search(query.text, query.mode, filters=query.filters())

    def answers_enabled() -> bool:
        return store.setting("answers", "off") == "on"

    @app.get("/api/answers")
    def answer_settings() -> AnswerSettings:
        enabled = answers_enabled()
        return AnswerSettings(enabled=enabled, state=chat_model.state() if enabled else None)

    @app.put("/api/answers", status_code=204)
    def set_answers(choice: AnswerChoice) -> None:
        store.save_setting("answers", "on" if choice.enabled else "off")
        if not choice.enabled:
            answerer.cancel()

    @app.post("/api/answer")
    def answer(query: Query) -> Answer:
        if not answers_enabled():
            raise HTTPException(409, "AI answers are turned off.")
        evidence = searcher.evidence(query.text, query.mode, query.filters(), MAX_PASSAGES)
        try:
            return answerer.answer(query.text, evidence)
        except Cancelled as error:
            raise HTTPException(409, "The answer was stopped.") from error
        except AnswerFailed as error:
            raise HTTPException(503, str(error)) from error

    @app.delete("/api/answer", status_code=204)
    def cancel_answer() -> None:
        answerer.cancel()

    # The page sends a number, never a path, so it can only name an indexed file.
    @app.post("/api/files/{file_id}/open", status_code=204)
    def open_file(file_id: int) -> None:
        location = store.location(file_id)
        if location is None:
            raise HTTPException(404, "This file was moved or deleted. Search again to update.")
        try:
            open_document(*location, launch)
        except CannotOpen as error:
            raise HTTPException(409, str(error)) from error

    @app.delete("/api/data", status_code=204)
    def delete_all_data() -> None:
        answerer.cancel()
        store.erase_all()
        watcher.sync()
        indexer.resume()

    app.mount("/", StaticFiles(directory=static_dir, html=True), name="interface")
    return app
