"""Explicitly invoked, independent component evaluations. Requires the models extra."""

import argparse
import hashlib
import importlib.metadata
import json
import os
import sys
from pathlib import Path

from .contracts import utc_now
from .models import (
    EMOTION_MODEL,
    EMOTION_REVISION,
    FAKE_MODEL,
    FAKE_REVISION,
    format_news_input,
)
from .scoring import fake_probability

DATASET_REVISIONS = {
    "news": "d653ddbf8eecee268bf6bc6e2fb2d0433704fedf",
    "emotion": "add492243ff905527e67aeb8b80c082af02207c3",
    "instagram": "6656d62e93f145ec40efc5d697bb528b2708699c",
}


def evaluate(component, output, limit=50, model_revision=None, dataset_revision=None):
    model_revision = model_revision or (
        FAKE_REVISION if component == "news" else EMOTION_REVISION
    )
    dataset_revision = dataset_revision or DATASET_REVISIONS[component]
    # Reserve the experiment directory atomically before importing optional model
    # dependencies. Reusing even an empty/failed run could replace its evidence.
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    # Heavy imports and downloads occur only when this function is explicitly invoked.
    import numpy as np
    from datasets import load_dataset
    from sklearn.metrics import (
        accuracy_score,
        classification_report,
        confusion_matrix,
        f1_score,
    )
    from transformers import pipeline

    manifest = {
        "started_at": utc_now().isoformat(),
        "component": component,
        "limit": limit,
        "requested_model_revision": model_revision,
        "requested_dataset_revision": dataset_revision,
        "versions": {
            name: importlib.metadata.version(name)
            for name in ("transformers", "torch", "datasets", "scikit-learn")
        },
        "scope": "Independent component experiment; no campaign or early-warning evaluation",
        "training_corpus_overlap": "not_audited",
    }
    manifest["python"] = sys.version
    manifest["runner_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    device = int(os.environ.get("DISINFORADAR_MODEL_DEVICE", "-1"))
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2))
    rows = []
    if component == "news":
        dataset = load_dataset("GonzaloA/fake_news", revision=dataset_revision)["test"]
        dataset = dataset.select(range(min(limit, len(dataset)))) if limit else dataset
        classifier = pipeline(
            "text-classification",
            model=FAKE_MODEL,
            revision=model_revision,
            top_k=None,
            device=device,
        )
        inputs = [format_news_input(str(r["title"]), str(r["text"])) for r in dataset]
        outputs = classifier(inputs, batch_size=8, truncation=True, max_length=512)
        for i, (record, prediction) in enumerate(zip(dataset, outputs, strict=True)):
            score = fake_probability(prediction)
            rows.append(
                {
                    "id": f"GonzaloA/fake_news:test:{i}",
                    "input_sha256": hashlib.sha256(inputs[i].encode()).hexdigest(),
                    "actual_fake": 1 - int(record["label"]),
                    "predicted_fake": int(score >= 0.5),
                    "p_fake": score,
                }
            )
        actual, predicted = (
            [r["actual_fake"] for r in rows],
            [r["predicted_fake"] for r in rows],
        )
        metrics = {
            "accuracy": accuracy_score(actual, predicted),
            "positive_class": "FAKE",
            "report": classification_report(
                actual,
                predicted,
                labels=[0, 1],
                target_names=["TRUE", "FAKE"],
                output_dict=True,
                zero_division=0,
            ),
            "confusion_matrix": confusion_matrix(
                actual, predicted, labels=[0, 1]
            ).tolist(),
        }
        manifest.update(
            model=FAKE_MODEL,
            resolved_model_revision=getattr(
                classifier.model.config, "_commit_hash", None
            ),
            dataset="GonzaloA/fake_news",
            dataset_fingerprint=dataset._fingerprint,
            input_template="<title>{title}<content>{text}<end>",
            label_mapping=classifier.model.config.id2label,
        )
    elif component == "emotion":
        dataset = load_dataset(
            "google-research-datasets/go_emotions",
            "simplified",
            revision=dataset_revision,
        )
        names = dataset["train"].features["labels"].feature.names
        validation, test = dataset["validation"], dataset["test"]
        if limit:
            validation = validation.select(range(min(limit, len(validation))))
            test = test.select(range(min(limit, len(test))))
        if set(validation["id"]) & set(test["id"]):
            raise ValueError("Validation and test comment IDs overlap")
        classifier = pipeline(
            "text-classification",
            model=EMOTION_MODEL,
            revision=model_revision,
            top_k=None,
            device=device,
        )

        def predict(split):
            predictions = classifier(
                list(split["text"]), batch_size=8, truncation=True, max_length=256
            )
            scores = np.array(
                [
                    [
                        next(p["score"] for p in prediction if p["label"] == name)
                        for name in names
                    ]
                    for prediction in predictions
                ]
            )
            truth = np.array(
                [
                    [int(i in record["labels"]) for i in range(len(names))]
                    for record in split
                ]
            )
            return truth, scores

        val_true, val_scores = predict(validation)
        candidates = [0.15, 0.25, 0.35, 0.5]
        threshold = max(
            candidates,
            key=lambda t: f1_score(
                val_true, val_scores >= t, average="micro", zero_division=0
            ),
        )
        truth, scores = predict(test)
        metrics = {
            "threshold": threshold,
            "threshold_selected_on": "validation_only",
            "micro_f1": f1_score(
                truth, scores >= threshold, average="micro", zero_division=0
            ),
            "macro_f1": f1_score(
                truth, scores >= threshold, average="macro", zero_division=0
            ),
            "report": classification_report(
                truth,
                scores >= threshold,
                target_names=names,
                output_dict=True,
                zero_division=0,
            ),
        }
        rows = [
            {
                "id": r["id"],
                "actual_labels": r["labels"],
                "scores": dict(zip(names, values.tolist(), strict=True)),
                "input_sha256": hashlib.sha256(r["text"].encode()).hexdigest(),
            }
            for r, values in zip(test, scores, strict=True)
        ]
        manifest.update(
            model=EMOTION_MODEL,
            resolved_model_revision=getattr(
                classifier.model.config, "_commit_hash", None
            ),
            dataset="google-research-datasets/go_emotions:simplified",
            validation_ids=list(validation["id"]),
            test_fingerprint=test._fingerprint,
        )
    else:
        import joblib
        from sklearn.ensemble import RandomForestClassifier
        from sklearn.model_selection import train_test_split

        dataset = load_dataset(
            "safhana2026/instagram_bot_detection", revision=dataset_revision
        )["train"]
        frame = dataset.to_pandas().drop_duplicates()
        features = frame.drop(columns=["fake"])
        train, test = train_test_split(
            frame.index, test_size=0.2, random_state=42, stratify=frame["fake"]
        )
        model = RandomForestClassifier(
            n_estimators=300, random_state=42, class_weight="balanced", n_jobs=2
        )
        model.fit(features.loc[train], frame.loc[train, "fake"])
        evaluated = test[:limit] if limit else test
        probabilities = model.predict_proba(features.loc[evaluated])[
            :, list(model.classes_).index(1)
        ]
        actual = frame.loc[evaluated, "fake"].tolist()
        predicted = (probabilities >= 0.5).astype(int)
        metrics = {
            "accuracy": accuracy_score(actual, predicted),
            "report": classification_report(
                actual, predicted, output_dict=True, zero_division=0
            ),
            "feature_count": len(features.columns),
            "target": "Instagram fake profile; not proven automation or maliciousness",
        }
        rows = [
            {"id": int(i), "actual_fake_profile": int(a), "p_fake_profile": float(s)}
            for i, a, s in zip(evaluated, actual, probabilities, strict=True)
        ]
        manifest.update(
            dataset="safhana2026/instagram_bot_detection",
            dataset_fingerprint=dataset._fingerprint,
            features=list(features.columns),
            train_ids=[int(i) for i in train],
            test_ids=[int(i) for i in test],
            seed=42,
        )
        joblib.dump(model, output / "instagram_pilot.joblib")
    manifest.update(
        completed_at=utc_now().isoformat(),
        evaluated_count=len(rows),
        status="executed_this_run",
    )
    for filename, value in (("manifest.json", manifest), ("metrics.json", metrics)):
        (output / filename).write_text(
            json.dumps(value, indent=2, ensure_ascii=False) + "\n"
        )
    (output / "predictions.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    )
    return {"manifest": manifest, "metrics": metrics}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=["news", "emotion", "instagram"])
    parser.add_argument(
        "--output",
        required=True,
        help="New experiment directory; must not already exist",
    )
    parser.add_argument(
        "--limit", type=int, default=50, help="0 runs the entire evaluation split"
    )
    parser.add_argument("--model-revision", default=None)
    parser.add_argument("--dataset-revision", default=None)
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("limit must be nonnegative")
    try:
        result = evaluate(
            args.component,
            args.output,
            args.limit,
            args.model_revision,
            args.dataset_revision,
        )
    except FileExistsError:
        parser.exit(
            2, "Pilot output already exists; choose a new experiment directory.\n"
        )
    print(
        json.dumps(
            {"count": result["manifest"]["evaluated_count"], "output": args.output}
        )
    )


if __name__ == "__main__":
    main()
