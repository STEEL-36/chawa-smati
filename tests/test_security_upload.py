"""Upload validation security tests."""

from __future__ import annotations

import os
import tempfile

import pytest

from utils.file_magic import validate_file_magic
from utils.security import validate_upload_extension


def test_rejects_executable_extension():
    with pytest.raises(ValueError):
        validate_upload_extension("malware.exe")


def test_rejects_png_with_wrong_bytes():
    with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as fh:
        fh.write(b"NOTPNG")
        path = fh.name
    try:
        with pytest.raises(ValueError, match="content"):
            validate_file_magic(path, expected_ext="png")
    finally:
        os.unlink(path)
