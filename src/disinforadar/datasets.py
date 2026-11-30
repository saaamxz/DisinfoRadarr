"""Explicit, bounded adapters for historical observations, never benchmark labels.

Usage: python -m disinforadar.datasets ira INPUT.csv OUTPUT.jsonl
       --source-timezone Etc/UTC

The IRA archive README documents both date columns but does not specify their
timezone. The required timezone is therefore a recorded caller assumption, not a
claim that the archive establishes UTC. Collection time remains collection time;
the adapter never backdates availability to publication time.
"""

import argparse
import csv
import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import ValidationError

from .contracts import PostEvent

ARCHIVE_URL = "https://github.com/fivethirtyeight/russian-troll-tweets"
ADAPTER_VERSION = "ira-observations-v1"
MAX_INPUT_BYTES = 512 * 1024 * 1024
MAX_OUTPUT_BYTES = 2_000_000
DATE_FORMAT = "%m/%d/%Y %H:%M"
URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
HASHTAG_PATTERN = re.compile(r"(?<!\w)#(\w+)", re.UNICODE)


def _digest_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_bytes(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _http_url(value):
    if not value or len(value) > 2000:
        return None
    try:
        parts = urlsplit(value)
        if (
            parts.scheme.lower() not in {"http", "https"}
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or any(
                character.isspace() or ord(character) < 32 or ord(character) == 127
                for character in value
            )
        ):
            return None
        # Accessing port also rejects malformed ports/brackets.
        parts.port
    except ValueError:
        return None
    return value


def _timestamp(value, zone, ambiguous_time, date_format):
    try:
        naive = datetime.strptime(value.strip(), date_format)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid_timestamp_format") from exc
    if naive.tzinfo is not None:
        # An explicit %z format can preserve the row's own recorded offset.
        return naive.astimezone(timezone.utc)
    candidates = {}
    for fold in (0, 1):
        instant = naive.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if instant.astimezone(zone).replace(tzinfo=None) == naive:
            candidates[instant] = instant
    if not candidates:
        raise ValueError("nonexistent_local_timestamp")
    if len(candidates) > 1:
        if ambiguous_time == "reject":
            raise ValueError("ambiguous_local_timestamp")
        return (min if ambiguous_time == "earlier" else max)(candidates)
    return next(iter(candidates))


def _row_event(row, row_number, *, zone, ambiguous_time, date_format, account_id_field):
    post_id = row["tweet_id"].strip()
    account_id = row[account_id_field].strip()
    if not post_id.isascii() or not post_id.isdigit():
        raise ValueError("invalid_or_missing_original_tweet_id")
    if not account_id.isascii() or not account_id.isdigit():
        raise ValueError("invalid_or_missing_selected_account_id")
    text = row["content"]
    if not text.strip():
        raise ValueError("empty_content")
    created = _timestamp(row["publish_date"], zone, ambiguous_time, date_format)
    observed = _timestamp(row["harvested_date"], zone, ambiguous_time, date_format)
    if observed < created:
        raise ValueError("collection_precedes_publication")
    urls = []
    for match in URL_PATTERN.finditer(text):
        url = _http_url(match.group().rstrip(".,;:!?)]}>"))
        if url and url not in urls:
            urls.append(url)
    hashtags = list(dict.fromkeys(HASHTAG_PATTERN.findall(text)))
    raw_language = row.get("language", "").strip()
    # The observed English language name has an explicit mapping; other archive
    # values remain raw metadata until a reviewed mapping is supplied.
    language = "en" if raw_language.casefold() == "english" else None
    return PostEvent(
        post_id=post_id,
        account_id=account_id,
        source="twitter-ira-archive",
        text=text,
        created_at=created,
        observed_at=observed,
        language=language,
        url=_http_url(row.get("article_url", "").strip()),
        urls=urls,
        hashtags=hashtags,
        account_metadata={
            "archive_provenance": {
                "adapter_version": ADAPTER_VERSION,
                "source_documentation": ARCHIVE_URL,
                "csv_record_number": row_number,
                "original_row_sha256": hashlib.sha256(_json_bytes(row)).hexdigest(),
                "account_id_field": account_id_field,
                "source_timezone_assumption": zone.key,
                "ambiguous_time_policy": ambiguous_time,
                "original_publish_date": row["publish_date"],
                "original_harvested_date": row["harvested_date"],
                "original_language": raw_language,
                "original_external_author_id": row.get("external_author_id"),
                "original_alt_external_id": row.get("alt_external_id"),
                "original_author_handle": row.get("author"),
                "original_post_type": row.get("post_type"),
                "original_retweet": row.get("retweet"),
                "original_redirects": {
                    field: row[field]
                    for field in ("tco1_step1", "tco2_step1", "tco3_step1")
                    if row.get(field)
                },
            }
        },
        is_demo=False,
    )


def convert_ira_csv(
    input_path,
    output_path,
    *,
    source_timezone,
    max_rows=500,
    ambiguous_time="reject",
    account_id_field="alt_external_id",
    date_format=DATE_FORMAT,
):
    """Convert at most max_rows CSV records and atomically create a new JSONL.

    A structured report is returned for printing/saving by the caller. Input
    hashing covers the complete local file (at most 512 MiB); row conversion is
    bounded to 5,000 records and output to the application's 2 MB import ceiling.
    No files are downloaded. Existing output paths, including symlinks, are never
    replaced. Invalid records are counted with bounded, content-free reasons.
    """
    if not source_timezone:
        raise ValueError(
            "The archive does not document a timezone. Set source_timezone explicitly."
        )
    try:
        zone = ZoneInfo(source_timezone)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise ValueError(
            "Use an installed IANA source timezone, such as Etc/UTC"
        ) from exc
    if (
        not isinstance(max_rows, int)
        or isinstance(max_rows, bool)
        or not 1 <= max_rows <= 5000
    ):
        raise ValueError("max_rows must be between 1 and 5000")
    if ambiguous_time not in {"reject", "earlier", "later"}:
        raise ValueError("ambiguous_time must be reject, earlier, or later")
    if account_id_field not in {"alt_external_id", "external_author_id"}:
        raise ValueError("Select alt_external_id or external_author_id explicitly")
    source_path = Path(input_path)
    destination = Path(output_path)
    if os.path.lexists(destination):
        raise FileExistsError("Output already exists; choose a new output path")
    if not destination.parent.is_dir():
        raise ValueError("The output directory must already exist")
    before = source_path.stat()
    if not source_path.is_file() or before.st_size > MAX_INPUT_BYTES:
        raise ValueError(
            "Input must be a local regular CSV file no larger than 512 MiB"
        )
    input_hash = _digest_file(source_path)
    required = {
        "tweet_id",
        account_id_field,
        "content",
        "publish_date",
        "harvested_date",
    }
    rejected = Counter()
    rejection_examples = []
    seen = set()
    rows_scanned = accepted = unknown_language = output_bytes = 0
    limit_reached = False
    output_digest = hashlib.sha256()
    processed_digest = hashlib.sha256()
    temp_path = None
    try:
        descriptor, temporary = tempfile.mkstemp(
            prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
        )
        temp_path = Path(temporary)
        with (
            os.fdopen(descriptor, "wb") as output,
            source_path.open("r", encoding="utf-8-sig", newline="") as source,
        ):
            reader = csv.DictReader(source)
            headers = reader.fieldnames or []
            if (
                len(headers) != len(set(headers))
                or any(not header.strip() for header in headers)
                or not required.issubset(headers)
            ):
                raise ValueError(
                    "CSV requires unique headers including "
                    + ", ".join(sorted(required))
                )
            for row_number, row in enumerate(reader, 1):
                if rows_scanned >= max_rows:
                    limit_reached = True
                    break
                rows_scanned += 1
                processed_digest.update(_json_bytes(list(row.items())) + b"\n")
                try:
                    if None in row or any(value is None for value in row.values()):
                        raise ValueError("column_count_mismatch")
                    event = _row_event(
                        row,
                        row_number,
                        zone=zone,
                        ambiguous_time=ambiguous_time,
                        date_format=date_format,
                        account_id_field=account_id_field,
                    )
                    if event.identity in seen:
                        raise ValueError("duplicate_tweet_id")
                except (ValueError, ValidationError) as exc:
                    reason = (
                        "post_event_validation_failed"
                        if isinstance(exc, ValidationError)
                        else str(exc)
                    )
                    rejected[reason] += 1
                    if len(rejection_examples) < 20:
                        rejection_examples.append(
                            {"csv_record_number": row_number, "reason": reason}
                        )
                    continue
                line = _json_bytes(event.model_dump(mode="json")) + b"\n"
                if output_bytes + len(line) > MAX_OUTPUT_BYTES:
                    raise ValueError(
                        "Converted output exceeds the 2 MB import ceiling; use fewer rows"
                    )
                output.write(line)
                output_digest.update(line)
                output_bytes += len(line)
                seen.add(event.identity)
                accepted += 1
                unknown_language += event.language is None
            output.flush()
            os.fsync(output.fileno())
        after = source_path.stat()
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise ValueError(
                "Input changed during conversion; retry with an immutable copy"
            )
        if not accepted:
            raise ValueError(
                "No valid observations; no output created. Rejections: "
                + json.dumps(dict(rejected), sort_keys=True)
            )
        # A hard link is an atomic create-if-absent on the same filesystem.
        # Unlike replace(), it cannot overwrite a concurrently created output.
        os.link(temp_path, destination)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return {
        "schema_version": 1,
        "adapter_version": ADAPTER_VERSION,
        "source_documentation": ARCHIVE_URL,
        "input_filename": source_path.name,
        "input_bytes": before.st_size,
        "input_sha256": input_hash,
        "processed_rows_sha256": processed_digest.hexdigest(),
        "output_filename": destination.name,
        "output_bytes": output_bytes,
        "output_sha256": output_digest.hexdigest(),
        "rows_scanned": rows_scanned,
        "observations_written": accepted,
        "rejected_rows": sum(rejected.values()),
        "rejections_by_reason": dict(rejected),
        "rejection_examples": rejection_examples,
        "rows_without_mapped_language": unknown_language,
        "scan_limit_reached": limit_reached,
        "assumptions": {
            "source_timezone": zone.key,
            "timezone_status": "caller_supplied_not_established_by_archive_readme",
            "date_format": date_format,
            "ambiguous_time_policy": ambiguous_time,
            "nonexistent_time_policy": "reject",
            "account_id_field": account_id_field,
            "account_id_policy": (
                "Archive-documented reconstructed author ID; no fallback"
                if account_id_field == "alt_external_id"
                else "Original external_author_id string; may contain archive rounding"
            ),
            "observed_at": "original harvested_date, never publish_date",
            "language_mapping": {"English": "en"},
            "url_evidence": "HTTP(S) links present in content only; redirects remain metadata",
        },
        "scope": "historical_observations_only_no_ground_truth_or_maliciousness_labels",
        "import_note": "The dashboard accepts at most 500 observations per import request.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=["ira"])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--source-timezone",
        required=True,
        help="Explicit IANA timezone assumption; the archive README does not specify one",
    )
    parser.add_argument("--max-rows", type=int, default=500)
    parser.add_argument(
        "--ambiguous-time", choices=["reject", "earlier", "later"], default="reject"
    )
    parser.add_argument(
        "--account-id-field",
        choices=["alt_external_id", "external_author_id"],
        default="alt_external_id",
    )
    parser.add_argument("--date-format", default=DATE_FORMAT)
    arguments = parser.parse_args(argv)
    try:
        report = convert_ira_csv(
            arguments.input,
            arguments.output,
            source_timezone=arguments.source_timezone,
            max_rows=arguments.max_rows,
            ambiguous_time=arguments.ambiguous_time,
            account_id_field=arguments.account_id_field,
            date_format=arguments.date_format,
        )
    except (OSError, ValueError, csv.Error, UnicodeError) as exc:
        parser.exit(2, f"Conversion failed: {exc}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
