"""Optional local Transformer binary classifier backend (lazy-imports torch/transformers)."""

from __future__ import annotations

import json
import logging
import re
import threading
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.constants import ZERO_WIDTH_CHARS
from app.ml.preprocessing import ML_HOMOGLYPH_MAP

logger = logging.getLogger(__name__)

_HOMOGLYPH_TRANS = str.maketrans(ML_HOMOGLYPH_MAP)
_WHITESPACE_RE = re.compile(r"\s+")

DEFAULT_MAX_LEN = 256
DEFAULT_HEAD_BUDGET = 192
DEFAULT_TAIL_BUDGET = 64


def normalize_preserve_case(text: str) -> str:
    """Minimal normalization mirroring train_transformer.py WITHOUT lowercasing."""
    if not text or not isinstance(text, str):
        return ""
    nfkc = unicodedata.normalize("NFKC", text)
    cleaned = [
        ch
        for ch in nfkc
        if not (
            ch in ZERO_WIDTH_CHARS
            or (unicodedata.category(ch) in ("Cf", "Cc") and ch not in ("\n", "\r", "\t"))
        )
    ]
    de_homoglyph = "".join(cleaned).translate(_HOMOGLYPH_TRANS)
    return _WHITESPACE_RE.sub(" ", de_homoglyph).strip()


def encode_head_tail(
    tokenizer: Any,
    text: str,
    max_len: int = DEFAULT_MAX_LEN,
    head_budget: int = DEFAULT_HEAD_BUDGET,
    tail_budget: int = DEFAULT_TAIL_BUDGET,
) -> Dict[str, List[int]]:
    """Tokenize text keeping head (~192) and tail (~64) tokens when exceeding max_len."""
    raw_ids = tokenizer.encode(text, add_special_tokens=False)
    special = tokenizer.num_special_tokens_to_add(pair=False)
    content_max = max(2, int(max_len) - int(special))

    if len(raw_ids) > content_max:
        if head_budget + tail_budget == content_max:
            h_len, t_len = head_budget, tail_budget
        else:
            # Preserve exact 192:64 ratio within available content slots (e.g. 190 + 64 when 2 special tokens used).
            t_len = min(tail_budget, max(1, content_max - 1))
            h_len = content_max - t_len
            if h_len > head_budget:
                h_len = head_budget
                t_len = content_max - h_len
        raw_ids = raw_ids[:h_len] + raw_ids[-t_len:]

    input_ids = tokenizer.build_inputs_with_special_tokens(raw_ids)
    attention_mask = [1] * len(input_ids)
    return {"input_ids": input_ids, "attention_mask": attention_mask}


class TransformerBinaryClassifier:
    """Thread-safe, local-only CPU wrapper around a HuggingFace binary sequence classifier.

    ``torch`` and ``transformers`` are imported lazily inside :meth:`load`, so the default
    ``tfidf`` backend never requires those packages.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._torch: Any = None
        self._tokenizer: Any = None
        self._model: Any = None
        self._loaded_dir: Optional[Path] = None
        self.metadata: Dict[str, Any] = {}

    @property
    def is_loaded(self) -> bool:
        with self._lock:
            return self._model is not None and self._tokenizer is not None

    @property
    def loaded_dir(self) -> Optional[Path]:
        with self._lock:
            return self._loaded_dir

    def unload(self) -> None:
        with self._lock:
            self._model = None
            self._tokenizer = None
            self._torch = None
            self._loaded_dir = None
            self.metadata = {}

    def load(self, model_dir: Path, force_reload: bool = False) -> None:
        """Load tokenizer and model once from local disk (never downloads from HuggingFace)."""
        resolved_dir = Path(model_dir).resolve()
        with self._lock:
            if not force_reload and self._loaded_dir == resolved_dir and self._model is not None:
                return

            if not resolved_dir.is_dir():
                raise FileNotFoundError(f"Transformer model directory not found: {resolved_dir}")
            for req in ("config.json", "model.safetensors"):
                if not (resolved_dir / req).is_file():
                    raise FileNotFoundError(f"Missing required transformer artifact '{req}' in {resolved_dir}")

            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            tokenizer = AutoTokenizer.from_pretrained(str(resolved_dir), local_files_only=True)
            model = AutoModelForSequenceClassification.from_pretrained(str(resolved_dir), local_files_only=True)
            model.to("cpu")
            model.eval()

            meta_path = resolved_dir / "metadata.json"
            metadata: Dict[str, Any] = {}
            if meta_path.is_file():
                metadata = json.loads(meta_path.read_text(encoding="utf-8"))

            self._torch = torch
            self._tokenizer = tokenizer
            self._model = model
            self._loaded_dir = resolved_dir
            self.metadata = metadata
            logger.info("Loaded local transformer binary model from %s", resolved_dir)

    def predict_proba(
        self,
        text: str,
        max_len: int = DEFAULT_MAX_LEN,
        head_budget: int = DEFAULT_HEAD_BUDGET,
        tail_budget: int = DEFAULT_TAIL_BUDGET,
    ) -> float:
        """Return P(attack) in [0.0, 1.0] using case-preserving normalization + head/tail truncation."""
        normalized = normalize_preserve_case(text)
        with self._lock:
            if self._model is None or self._tokenizer is None or self._torch is None:
                raise RuntimeError("Transformer binary model is not loaded.")
            enc = encode_head_tail(
                self._tokenizer,
                normalized,
                max_len=max_len,
                head_budget=head_budget,
                tail_budget=tail_budget,
            )
            torch_mod = self._torch
            with torch_mod.no_grad():
                logits = self._model(
                    input_ids=torch_mod.tensor([enc["input_ids"]], dtype=torch_mod.long),
                    attention_mask=torch_mod.tensor([enc["attention_mask"]], dtype=torch_mod.long),
                ).logits
                prob = float(torch_mod.softmax(logits.float(), dim=-1)[0, 1].item())
        return min(1.0, max(0.0, prob))
