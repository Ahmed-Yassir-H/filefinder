"""Turns text into numbers that capture its meaning, using a model on this computer."""

import os
import threading
from collections.abc import Sequence
from typing import Protocol

import numpy as np
import numpy.typing as npt

from filefinder.models import Model

Vectors = npt.NDArray[np.float32]


class Embedder(Protocol):
    """Anything that can turn text into meaning vectors of length 1."""

    @property
    def id(self) -> str: ...

    def embed_passages(self, texts: Sequence[str]) -> Vectors: ...

    def embed_query(self, text: str) -> Vectors: ...


class OnnxEmbedder:
    def __init__(self, model: Model) -> None:
        # Imported here because loading these takes a moment.
        import onnxruntime
        from tokenizers import Padding, Tokenizer, Truncation

        # The Windows version can report usage to Microsoft. Never allow that.
        onnxruntime.disable_telemetry_events()

        self.id = model.id
        self._model = model
        folder = model.folder()
        tokenizer = Tokenizer.from_file(str(folder / model.tokenizer.name))
        tokenizer.truncation = Truncation(max_length=model.max_tokens)
        # Shorter texts are filled up to the longest one in their group.
        tokenizer.padding = Padding(pad_id=1, pad_token="<pad>")  # noqa: S106
        self._tokenizer = tokenizer.compile()
        options = onnxruntime.SessionOptions()
        # Half the processor threads, so the computer stays usable while indexing.
        options.intra_op_num_threads = max(1, (os.cpu_count() or 2) // 2)
        self._session = onnxruntime.InferenceSession(
            str(folder / model.network.name), options, providers=["CPUExecutionProvider"]
        )
        self._inputs = {item.name for item in self._session.get_inputs()}

    def embed_passages(self, texts: Sequence[str]) -> Vectors:
        return self._embed([self._model.passage_prefix + text for text in texts])

    def embed_query(self, text: str) -> Vectors:
        vector: Vectors = self._embed([self._model.query_prefix + text])[0]
        return vector

    def _embed(self, texts: list[str]) -> Vectors:
        encoded = self._tokenizer.encode_batch(texts)
        ids = np.array([item.ids for item in encoded], dtype=np.int64)
        mask = np.array([item.attention_mask for item in encoded], dtype=np.int64)
        values = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        words = self._session.run(
            None, {name: value for name, value in values.items() if name in self._inputs}
        )[0]
        # Average the words, ignoring padding, then scale every vector to length 1.
        weights = mask[:, :, None].astype(np.float32)
        average = (words * weights).sum(axis=1) / weights.sum(axis=1)
        scaled = average / np.linalg.norm(average, axis=1, keepdims=True)
        return np.asarray(scaled, dtype=np.float32)


class LazyEmbedder:
    """Loads the model when it is first needed, so the window opens quickly."""

    def __init__(self, model: Model) -> None:
        self.id = model.id
        self._model = model
        self._lock = threading.Lock()
        self._loaded: OnnxEmbedder | None = None

    def _get(self) -> OnnxEmbedder:
        with self._lock:
            if self._loaded is None:
                self._loaded = OnnxEmbedder(self._model)
            return self._loaded

    def embed_passages(self, texts: Sequence[str]) -> Vectors:
        return self._get().embed_passages(texts)

    def embed_query(self, text: str) -> Vectors:
        return self._get().embed_query(text)
