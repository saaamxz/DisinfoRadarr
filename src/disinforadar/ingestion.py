"""Raw-data ingestion. Precomputed demo probabilities never enter real analysis."""

import csv
import io
import json

from .contracts import PostEvent


def parse_posts(text):
    if len(text.encode("utf-8")) > 2_000_000:
        raise ValueError("Upload limit is two megabytes")
    stripped = text.lstrip("\ufeff \t\r\n")
    if stripped.startswith("["):
        records = json.loads(stripped)
    elif stripped.startswith("{"):
        records = [json.loads(line) for line in stripped.splitlines() if line.strip()]
    else:
        reader = csv.DictReader(io.StringIO(stripped))
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)) or any(not key.strip() for key in headers):
            raise ValueError("CSV headers must be unique and nonempty")
        records = list(reader)
        converted = []
        for row_number, record in enumerate(records, 2):
            if None in record or any(value is None for value in record.values()):
                raise ValueError(
                    f"CSV row {row_number} does not match the header column count"
                )
            # The old scenario CSV is not an independently observed corpus.
            if "scenario_id" in record or "fake_news_score" in record:
                raise ValueError(
                    "Use the original dashboard for precomputed scenario CSVs; raw ingestion requires source, account_id and timezone-aware created_at"
                )
            for key in ("urls", "hashtags", "account_metadata"):
                if record.get(key):
                    record[key] = json.loads(record[key])
                else:
                    record.pop(key, None)
            if "is_demo" in record:
                value = record["is_demo"].strip().lower()
                if value not in {"", "0", "1", "false", "true"}:
                    raise ValueError(
                        f"CSV row {row_number}: is_demo must be true or false"
                    )
                record["is_demo"] = value in ("1", "true")
            for key in ("observed_at", "language", "url"):
                if not record.get(key):
                    record.pop(key, None)
            converted.append(record)
        records = converted
    if not isinstance(records, list) or not 1 <= len(records) <= 500:
        raise ValueError("Import between one and 500 raw observations per request")
    return [PostEvent.model_validate(record) for record in records]
