import json
import runpy

import pytest

audit = runpy.run_path("scripts/audit_pilot.py")["audit"]


def test_audit_extracts_only_existing_matrix_and_hashes_source(tmp_path):
    path = tmp_path / "pilot.ipynb"
    notebook = {
        "cells": [
            {
                "cell_type": "code",
                "source": ["# FAKE = 0\n# TRUE = 1"],
                "execution_count": None,
                "outputs": [
                    {
                        "output_type": "stream",
                        "text": [
                            "FAKE NEWS MODEL - FULL TEST EVALUATION\n[[3708 74]\n [90 4245]]"
                        ],
                    }
                ],
            }
        ]
    }
    path.write_text(json.dumps(notebook))
    result = audit(path)
    assert result["fake_news_metrics"]["sample_count"] == 8117
    assert result["fake_news_metrics"]["per_class"][0]["f1"] == pytest.approx(
        0.9783641161
    )
    original_hash = result["notebook_sha256"]
    notebook["cells"][0]["outputs"] = []
    path.write_text(json.dumps(notebook))
    result = audit(path)
    assert result["fake_news_metrics"] is None
    assert result["notebook_sha256"] != original_hash
