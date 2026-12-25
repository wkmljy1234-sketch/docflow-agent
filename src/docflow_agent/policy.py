from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np

from .config import Settings
from .db import Database


def load_policy_chunks(data_dir: Path) -> list[dict[str, str]]:
    chunks: list[dict[str, str]] = []
    for path in sorted((data_dir / "policies").glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        title_match = re.search(r"^#\s+(.+)$", text, flags=re.MULTILINE)
        policy_match = re.search(r"^Policy ID:\s*(.+)$", text, flags=re.MULTILINE)
        title = title_match.group(1).strip() if title_match else path.stem
        policy_id = policy_match.group(1).strip() if policy_match else path.stem
        sections = re.split(r"^##\s+", text, flags=re.MULTILINE)[1:]
        for section in sections:
            lines = section.strip().splitlines()
            if not lines:
                continue
            heading = lines[0].strip()
            body = "\n".join(lines[1:]).strip()
            if body:
                chunks.append({"policy_id": policy_id, "title": title, "section": heading, "content": body})
    return chunks


class LocalPolicyEmbedder:
    def __init__(self, settings: Settings) -> None:
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(
            settings.embedding_model,
            device="cpu",
            cache_folder=str(settings.hf_home / "sentence-transformers"),
        )

    def documents(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False), dtype=np.float32)

    def query(self, text: str) -> np.ndarray:
        instructed = f"Represent this sentence for searching relevant passages: {text}"
        return np.asarray(self.model.encode(instructed, normalize_embeddings=True, show_progress_bar=False), dtype=np.float32)


def seed_database(db: Database, settings: Settings, *, reset: bool = False) -> dict[str, Any]:
    db.initialize_schema()
    if reset:
        db.reset_demo_data()
    orders = json.loads((settings.data_dir / "purchase_orders.json").read_text(encoding="utf-8"))
    db.seed_purchase_orders(orders)
    chunks = load_policy_chunks(settings.data_dir)
    embedder = LocalPolicyEmbedder(settings)
    texts = [f"{chunk['title']}. {chunk['section']}. {chunk['content']}" for chunk in chunks]
    embeddings = embedder.documents(texts)
    count = db.replace_policy_chunks([{**chunk, "embedding": embeddings[i]} for i, chunk in enumerate(chunks)])
    return {"purchase_orders": len(orders), "policy_chunks": count}
