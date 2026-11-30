#!/usr/bin/env python3
"""Audit historical notebook source and saved outputs without executing any cells."""

import argparse
import hashlib
import json
import re
from pathlib import Path

MATRIX = re.compile(
    r"\[\s*\[\s*(\d+)[,\s]+(\d+)\s*\]\s*,?\s*\[\s*(\d+)[,\s]+(\d+)\s*\]\s*\]"
)


def text(value):
    return "".join(value) if isinstance(value, list) else str(value or "")


def audit(path):
    path = Path(path)
    raw = path.read_bytes()
    notebook = json.loads(raw)
    sources = [
        (i, text(cell.get("source")))
        for i, cell in enumerate(notebook["cells"], 1)
        if cell["cell_type"] == "code"
    ]
    errors, full_matrix, matrix_cell = [], None, None
    for i, cell in enumerate(notebook["cells"], 1):
        for output in cell.get("outputs", []):
            if output.get("output_type") == "error":
                errors.append(
                    {
                        "cell": i,
                        "type": output.get("ename"),
                        "message": text(output.get("evalue"))[:200],
                    }
                )
            content = text(output.get("text")) + text(
                output.get("data", {}).get("text/plain")
            )
            if "FAKE NEWS MODEL - FULL TEST EVALUATION" in content:
                matches = list(MATRIX.finditer(content))
                if matches:
                    values = [int(n) for n in matches[-1].groups()]
                    full_matrix, matrix_cell = [values[:2], values[2:]], i
    combined = "\n".join(s for _, s in sources)
    mapping = bool(
        re.search(r"FAKE\s*=\s*0", combined) and re.search(r"TRUE\s*=\s*1", combined)
    )
    metrics = None
    if full_matrix:
        rows = []
        total = sum(map(sum, full_matrix))
        for label in (0, 1):
            tp = full_matrix[label][label]
            fp, fn = full_matrix[1 - label][label], full_matrix[label][1 - label]
            rows.append(
                {
                    "class": ("FAKE", "TRUE")[label] if mapping else str(label),
                    "precision": tp / (tp + fp) if tp + fp else 0,
                    "recall": tp / (tp + fn) if tp + fn else 0,
                    "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0,
                    "support": sum(full_matrix[label]),
                }
            )
        metrics = {
            "sample_count": total,
            "accuracy": sum(full_matrix[i][i] for i in (0, 1)) / total,
            "per_class": rows,
            "macro_f1": sum(r["f1"] for r in rows) / 2,
            "status": "reported_only_not_reexecuted",
            "basis": "saved_confusion_matrix",
            "cell": matrix_cell,
            "label_mapping_verified_in_source_comments": mapping,
        }
    positional = [
        i
        for i, s in sources
        if all(
            v in re.sub(r"\s+", "", s)
            for v in (
                "predictions_full[i]",
                "emotion_predictions_full[i]",
                "X_test.iloc[[i]]",
            )
        )
    ]
    confidence = [
        i
        for i, s in sources
        if re.search(
            r"(?:fake_prob|fake_news_prob)\s*=\s*float\(\s*predictions_full\[", s
        )
    ]
    findings = [
        {
            "code": "top_label_confidence_as_fake",
            "cells": confidence,
            "severity": "critical",
        },
        {
            "code": "unrelated_inputs_joined_by_index",
            "cells": positional,
            "severity": "critical",
        },
    ]
    if "range(n_cases)" in combined and not re.search(r"\bn_cases\s*=", combined):
        findings.append(
            {
                "code": "undefined_n_cases",
                "severity": "high",
                "cells": [i for i, s in sources if "n_cases" in s],
            }
        )
    return {
        "schema_version": 1,
        "audit_kind": "static_saved_output_review",
        "notebook": path.name,
        "notebook_sha256": hashlib.sha256(raw).hexdigest(),
        "code_cell_count": len(sources),
        "null_execution_counts": sum(
            c.get("execution_count") is None
            for c in notebook["cells"]
            if c["cell_type"] == "code"
        ),
        "saved_errors": errors,
        "fake_news_metrics": metrics,
        "findings": findings,
        "evidence_limits": {
            "fresh_model_execution": False,
            "training_overlap_audited": False,
            "cresci_50000_verified": False,
            "early_warning_verified": False,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "notebook", nargs="?", default="DisinfoRadar_Pilot_Experiment_01.ipynb"
    )
    parser.add_argument("--output", default="artifacts/pilot_audit.json")
    args = parser.parse_args()
    result = audit(args.notebook)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(
        f"Static audit saved to {output}; historical model outputs were not reexecuted"
    )


if __name__ == "__main__":
    main()
