"""Sprint cost optimisation: digital PDFs skip Textract; scanned PDFs still use it."""
from __future__ import annotations

import importlib.util
import io
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

spec = importlib.util.spec_from_file_location("golden_gen", ROOT / "scripts" / "generate_golden_documents.py")
golden_gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(golden_gen)

RESUME = "\n".join([
    "Priya Sharma - Platform Engineer", "priya@example.com",
    "Skills: aws, docker, kubernetes, terraform, linux, python, git",
    "Experience: 5 years building CI/CD pipelines and AWS infrastructure.",
    "Projects: migrated 40 services to EKS; Terraform modules for VPC, IAM and RDS.",
])


def _s3_with(data: bytes) -> MagicMock:
    s3 = MagicMock()
    s3.head_object.return_value = {"ContentLength": len(data)}
    s3.get_object.return_value = {"Body": io.BytesIO(data)}
    return s3


def test_text_pdf_is_read_locally_without_textract(tmp_path):
    path = tmp_path / "resume.pdf"
    golden_gen._write_text_pdf(RESUME, path)
    textract = MagicMock()
    text = common.extract_document_text("b", "resumes/job/resume.pdf", _s3_with(path.read_bytes()), textract, "job")
    assert "kubernetes" in text and "Priya Sharma" in text
    textract.start_document_text_detection.assert_not_called()


def test_scanned_pdf_falls_back_to_textract(tmp_path):
    path = tmp_path / "scan.pdf"
    golden_gen._write_scanned_pdf(RESUME, path)
    textract = MagicMock()
    textract.start_document_text_detection.return_value = {"JobId": "j1"}
    textract.get_document_text_detection.side_effect = [
        {"JobStatus": "SUCCEEDED"},
        {"JobStatus": "SUCCEEDED", "Blocks": [{"BlockType": "LINE", "Text": "Priya Sharma"}]},
    ]
    text = common.extract_document_text("b", "resumes/job/scan.pdf", _s3_with(path.read_bytes()), textract, "job")
    assert text == "Priya Sharma"
    textract.start_document_text_detection.assert_called_once()


@pytest.mark.parametrize("data", [b"%PDF-1.4 not really a pdf", b""])
def test_unreadable_pdf_returns_empty_native_text(data):
    assert common._native_pdf_text(data) == ""
