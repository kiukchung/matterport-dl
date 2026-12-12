"""Parsing of Matterport model references.

Accepts anything a user might paste:

- ``https://my.matterport.com/show/?m=roWLLMMmPL8``
- ``https://my.matterport.com/show/?m=roWLLMMmPL8&brand=0&play=1``
- ``https://matterport.com/discover/space/roWLLMMmPL8``
- ``https://my.matterportvr.cn/show/?m=...`` (China host)
- embed URLs / iframe snippets containing ``m=...``
- a bare model id: ``roWLLMMmPL8``
- a 25-character defurnished-model id
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
# Path-style ids, e.g. /discover/space/<id> or /show/<id>
_PATH_ID_RE = re.compile(r"/(?:space|show|models?)/([A-Za-z0-9]{5,25})(?:[/?#]|$)")
_EMBED_ID_RE = re.compile(r"[?&]m=([A-Za-z0-9]{5,25})")


@dataclass(frozen=True)
class ModelRef:
    model_id: str
    is_defurnished: bool = False
    source: str = ""

    @property
    def canonical_url(self) -> str:
        return f"https://my.matterport.com/show/?m={self.model_id}"


def _validate(model_id: str, source: str) -> ModelRef:
    is_defurnished = len(model_id) == 25
    if not _MODEL_ID_RE.match(model_id) or (not 5 <= len(model_id) <= 15 and not is_defurnished):
        raise ValueError(
            f"Likely invalid Matterport model id {model_id!r} extracted from {source!r}. "
            "Pass the id itself (e.g. EGxFGTFyC9N) or a URL like "
            "https://my.matterport.com/show/?m=EGxFGTFyC9N"
        )
    return ModelRef(model_id=model_id, is_defurnished=is_defurnished, source=source)


def parse_model_ref(value: str) -> ModelRef:
    """Extract a :class:`ModelRef` from a URL, embed snippet, or bare id."""
    text = value.strip().strip("\"'<>")
    if not text:
        raise ValueError("Empty Matterport model reference")

    # Bare id.
    if _MODEL_ID_RE.match(text):
        return _validate(text, value)

    if any(c in text for c in " \t<>\"'"):
        match = _EMBED_ID_RE.search(text)
        if match:
            return _validate(match.group(1), value)

    parsed = urlparse(text if "://" in text else f"https://{text}")
    query = parse_qs(parsed.query)
    if query.get("m"):
        return _validate(query["m"][0], value)

    match = _PATH_ID_RE.search(parsed.path)
    if match:
        return _validate(match.group(1), value)

    # Embed iframe / arbitrary snippet containing m=<id>.
    match = _EMBED_ID_RE.search(text)
    if match:
        return _validate(match.group(1), value)

    raise ValueError(
        f"Could not find a Matterport model id in {value!r}. "
        "Pass the id itself (e.g. EGxFGTFyC9N) or a URL like "
        "https://my.matterport.com/show/?m=EGxFGTFyC9N"
    )


def parse_model_id(value: str) -> str:
    return parse_model_ref(value).model_id
