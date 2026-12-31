"""The language models FileFinder can use, pinned to exact versions.

This module only describes files. Downloading is done by scripts/get_model.py,
so the app itself contains no code that goes online.
"""

from dataclasses import dataclass
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parents[2] / "models"


@dataclass(frozen=True)
class ModelFile:
    name: str
    source: str
    size: int  # roughly, in megabytes
    sha256: str


@dataclass(frozen=True)
class Model:
    id: str
    repository: str
    revision: str
    licence: str
    network: ModelFile
    tokenizer: ModelFile
    max_tokens: int
    query_prefix: str = ""
    passage_prefix: str = ""

    @property
    def files(self) -> tuple[ModelFile, ModelFile]:
        return self.network, self.tokenizer

    def folder(self, models_dir: Path = MODELS_DIR) -> Path:
        return models_dir / self.id

    def is_installed(self, models_dir: Path = MODELS_DIR) -> bool:
        return all((self.folder(models_dir) / file.name).is_file() for file in self.files)


_E5_REPOSITORY = "intfloat/multilingual-e5-small"
_E5_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
_E5_TOKENIZER = ModelFile(
    "tokenizer.json",
    "tokenizer.json",
    16,
    "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
)

E5_SMALL = Model(
    id="multilingual-e5-small-int8",
    repository=_E5_REPOSITORY,
    revision=_E5_REVISION,
    licence="MIT",
    network=ModelFile(
        "model.onnx",
        "onnx/model_qint8_avx512_vnni.onnx",
        113,
        "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
    ),
    tokenizer=_E5_TOKENIZER,
    max_tokens=512,
    # The model was trained with these labels and works worse without them.
    query_prefix="query: ",
    passage_prefix="passage: ",
)

E5_SMALL_FULL = Model(
    id="multilingual-e5-small-full",
    repository=_E5_REPOSITORY,
    revision=_E5_REVISION,
    licence="MIT",
    network=ModelFile(
        "model.onnx",
        "onnx/model.onnx",
        449,
        "ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665",
    ),
    tokenizer=_E5_TOKENIZER,
    max_tokens=512,
    query_prefix="query: ",
    passage_prefix="passage: ",
)

MINILM = Model(
    id="multilingual-minilm-l12-int8",
    repository="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    revision="e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
    licence="Apache-2.0",
    network=ModelFile(
        "model.onnx",
        "onnx/model_qint8_avx512_vnni.onnx",
        113,
        "783fea82d71a58179b830a4dbd2d58447e640609e98eedf9ffa12622d375a672",
    ),
    tokenizer=ModelFile(
        "tokenizer.json",
        "tokenizer.json",
        9,
        "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
    ),
    max_tokens=128,
)

CANDIDATES = (E5_SMALL, E5_SMALL_FULL, MINILM)
# Chosen by comparing the candidates. See docs/decisions.md.
DEFAULT_MODEL = MINILM

# For reading scans and photos. The licence is Apache-2.0.
_TESSDATA = (
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/"
    "88169441a5a6de8aa40939d709b3db1ab4270774/"
)
OCR_DIR = MODELS_DIR / "tessdata"
OCR_LANGUAGES = (
    ModelFile(
        "eng.traineddata",
        _TESSDATA + "eng.traineddata",
        4,
        "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    ),
    ModelFile(
        "msa.traineddata",
        _TESSDATA + "msa.traineddata",
        2,
        "e41a3e5febfec50c90371eb1cbb17a48b10cad387900e3420b1f134c1b766cba",
    ),
)


def ocr_is_installed() -> bool:
    return all((OCR_DIR / file.name).is_file() for file in OCR_LANGUAGES)
