from pathlib import Path

import pytest

from docflow_agent.api import extract_document_text
from docflow_agent.config import PROJECT_ROOT
from docflow_agent.policy import load_policy_chunks


def test_text_document_extraction_and_unsupported_type():
    text = extract_document_text("invoice.txt", "Supplier: Example".encode("utf-8"))
    assert text == "Supplier: Example"
    with pytest.raises(ValueError, match="unsupported"):
        extract_document_text("invoice.exe", b"not a document")


def test_policy_chunks_are_loaded_from_all_three_policy_files():
    chunks = load_policy_chunks(PROJECT_ROOT / "data")
    ids = {chunk["policy_id"] for chunk in chunks}
    assert ids == {"PROC-01", "FIN-02", "FIN-03"}
    assert len(chunks) == 10
    assert all(chunk["section"] and chunk["content"] for chunk in chunks)
