"""Synthetic adapter fixtures only; no fetched data, attribution, or performance labels."""

import csv
import hashlib
import json
from datetime import datetime, timezone

import pytest

from disinforadar import datasets
from disinforadar.contracts import PostEvent
from disinforadar.datasets import convert_ira_csv, main
from disinforadar.ingestion import parse_posts


def archive_file(tmp_path, rows=None, headers=None):
    record = {
        "external_author_id": "906000000000000000",
        "alt_external_id": "905874659358453760",
        "tweet_id": "914580356430536707",
        "author": "SYNTHETIC_FIXTURE",
        "content": "Synthetic fixture #Example https://example.org/actual.",
        "language": "English",
        "publish_date": "10/1/2017 19:58",
        "harvested_date": "10/1/2017 19:59",
        "article_url": "https://twitter.com/905874659358453760/status/914580356430536707",
        "tco1_step1": "https://example.org/redirect-metadata-only",
    }
    rows = [record | changes for changes in (rows if rows is not None else [{}])]
    path = tmp_path / "synthetic_fixture.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers or list(record))
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_conversion_preserves_original_ids_and_collection_availability(tmp_path):
    source = archive_file(tmp_path)
    destination = tmp_path / "observations.jsonl"
    report = convert_ira_csv(source, destination, source_timezone="Etc/UTC")
    events = parse_posts(destination.read_text())
    assert len(events) == 1
    post = events[0]
    assert post.identity == "twitter-ira-archive:914580356430536707"
    assert post.account_id == "905874659358453760"
    assert post.observed_at == datetime(2017, 10, 1, 19, 59, tzinfo=timezone.utc)
    assert post.created_at.minute == 58
    assert post.urls == ["https://example.org/actual"]
    assert post.hashtags == ["Example"]
    assert post.language == "en"
    provenance = post.account_metadata["archive_provenance"]
    assert provenance["original_external_author_id"] == "906000000000000000"
    assert provenance["original_alt_external_id"] == post.account_id
    assert provenance["original_redirects"]["tco1_step1"].endswith("metadata-only")
    assert provenance["csv_record_number"] == 1
    assert len(provenance["original_row_sha256"]) == 64
    assert report["observations_written"] == report["rows_scanned"] == 1
    assert report["input_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert (
        report["output_sha256"] == hashlib.sha256(destination.read_bytes()).hexdigest()
    )
    assert "no_ground_truth" in report["scope"]
    assert "not_established" in report["assumptions"]["timezone_status"]


@pytest.mark.parametrize("zone", [None, "", "Not/AZone"])
def test_timezone_is_never_guessed(tmp_path, zone):
    source = archive_file(tmp_path)
    destination = tmp_path / "observations.jsonl"
    with pytest.raises(ValueError, match="timezone"):
        convert_ira_csv(source, destination, source_timezone=zone)
    assert not destination.exists()


def test_local_timezone_offset_is_applied_to_both_date_columns(tmp_path):
    source = archive_file(tmp_path)
    destination = tmp_path / "observations.jsonl"
    convert_ira_csv(source, destination, source_timezone="America/New_York")
    event = PostEvent.model_validate_json(destination.read_text())
    assert event.created_at == datetime(2017, 10, 1, 23, 58, tzinfo=timezone.utc)
    assert event.observed_at == datetime(2017, 10, 1, 23, 59, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("date", "reason"),
    [
        ("11/5/2017 1:30", "ambiguous_local_timestamp"),
        ("3/12/2017 2:30", "nonexistent_local_timestamp"),
    ],
)
def test_dst_ambiguity_and_nonexistent_times_are_rejected(tmp_path, date, reason):
    source = archive_file(tmp_path, [{"publish_date": date, "harvested_date": date}])
    destination = tmp_path / "observations.jsonl"
    with pytest.raises(ValueError, match=reason):
        convert_ira_csv(source, destination, source_timezone="America/New_York")
    assert not destination.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_dst_ambiguity_requires_and_records_explicit_policy(tmp_path):
    source = archive_file(
        tmp_path,
        [{"publish_date": "11/5/2017 1:30", "harvested_date": "11/5/2017 1:31"}],
    )
    early = tmp_path / "earlier.jsonl"
    late = tmp_path / "later.jsonl"
    convert_ira_csv(
        source,
        early,
        source_timezone="America/New_York",
        ambiguous_time="earlier",
    )
    report = convert_ira_csv(
        source, late, source_timezone="America/New_York", ambiguous_time="later"
    )
    first = PostEvent.model_validate_json(early.read_text())
    second = PostEvent.model_validate_json(late.read_text())
    assert (second.created_at - first.created_at).total_seconds() == 3600
    assert report["assumptions"]["ambiguous_time_policy"] == "later"


def test_bad_rows_are_counted_without_fallback_or_fake_urls(tmp_path):
    source = archive_file(
        tmp_path,
        [
            {"alt_external_id": ""},
            {"tweet_id": "9.1e17"},
            {"harvested_date": "10/1/2017 19:57"},
            {
                "language": "Unreviewed language name",
                "article_url": "javascript:alert(1)",
                "content": "Synthetic fixture example.org is a bare domain #Example",
            },
        ],
    )
    destination = tmp_path / "observations.jsonl"
    report = convert_ira_csv(source, destination, source_timezone="Etc/UTC")
    event = PostEvent.model_validate_json(destination.read_text())
    assert report["rejected_rows"] == 3
    assert report["rows_without_mapped_language"] == 1
    assert event.language is None
    assert event.url is None
    assert event.urls == []
    assert event.hashtags == ["Example"]
    assert not any("label" in key for key in event.model_dump())


def test_explicit_original_account_id_selection_is_reported(tmp_path):
    source = archive_file(tmp_path)
    destination = tmp_path / "observations.jsonl"
    report = convert_ira_csv(
        source,
        destination,
        source_timezone="Etc/UTC",
        account_id_field="external_author_id",
    )
    event = PostEvent.model_validate_json(destination.read_text())
    assert event.account_id == "906000000000000000"
    assert "rounding" in report["assumptions"]["account_id_policy"]


def test_scan_bound_and_duplicate_identity_handling(tmp_path):
    source = archive_file(tmp_path, [{}, {}, {"tweet_id": "3"}])
    destination = tmp_path / "observations.jsonl"
    report = convert_ira_csv(source, destination, source_timezone="Etc/UTC", max_rows=2)
    assert report["rows_scanned"] == 2
    assert report["observations_written"] == 1
    assert report["rejections_by_reason"] == {"duplicate_tweet_id": 1}
    assert report["scan_limit_reached"]


def test_existing_output_is_never_changed_and_temp_files_are_removed(tmp_path):
    source = archive_file(tmp_path)
    destination = tmp_path / "observations.jsonl"
    destination.write_text("original bytes")
    with pytest.raises(FileExistsError):
        convert_ira_csv(source, destination, source_timezone="Etc/UTC")
    assert destination.read_text() == "original bytes"
    assert not list(tmp_path.glob("*.tmp"))


def test_concurrent_output_creation_is_never_overwritten(tmp_path, monkeypatch):
    source = archive_file(tmp_path)
    destination = tmp_path / "observations.jsonl"
    real_link = datasets.os.link

    def raced_link(temporary, target):
        destination.write_text("concurrently created original")
        return real_link(temporary, target)

    monkeypatch.setattr(datasets.os, "link", raced_link)
    with pytest.raises(FileExistsError):
        convert_ira_csv(source, destination, source_timezone="Etc/UTC")
    assert destination.read_text() == "concurrently created original"
    assert not list(tmp_path.glob("*.tmp"))


def test_output_budget_failure_is_atomic(tmp_path, monkeypatch):
    source = archive_file(tmp_path)
    destination = tmp_path / "observations.jsonl"
    monkeypatch.setattr(datasets, "MAX_OUTPUT_BYTES", 10)
    with pytest.raises(ValueError, match="2 MB"):
        convert_ira_csv(source, destination, source_timezone="Etc/UTC")
    assert not destination.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_changing_input_is_rejected_before_publication(tmp_path, monkeypatch):
    source = archive_file(tmp_path)
    destination = tmp_path / "observations.jsonl"
    real_digest = datasets._digest_file

    def changed_digest(path):
        result = real_digest(path)
        with source.open("a") as handle:
            handle.write("\n")
        return result

    monkeypatch.setattr(datasets, "_digest_file", changed_digest)
    with pytest.raises(ValueError, match="Input changed"):
        convert_ira_csv(source, destination, source_timezone="Etc/UTC")
    assert not destination.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_column_mismatch_rejected_without_breaking_report_hash(tmp_path):
    source = archive_file(tmp_path)
    with source.open("a") as handle:
        handle.write("extra,unmatched,columns\n")
        handle.write("1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22\n")
    destination = tmp_path / "observations.jsonl"
    report = convert_ira_csv(source, destination, source_timezone="Etc/UTC")
    assert report["observations_written"] == 1
    assert report["rejections_by_reason"] == {"column_count_mismatch": 2}


def test_missing_headers_do_not_leave_partial_output(tmp_path):
    source = tmp_path / "bad.csv"
    source.write_text("tweet_id,content\n1,Synthetic fixture\n")
    destination = tmp_path / "observations.jsonl"
    with pytest.raises(ValueError, match="unique headers"):
        convert_ira_csv(source, destination, source_timezone="Etc/UTC")
    assert not destination.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_cli_outputs_machine_readable_manifest(tmp_path, capsys):
    source = archive_file(tmp_path)
    destination = tmp_path / "observations.jsonl"
    main(["ira", str(source), str(destination), "--source-timezone", "Etc/UTC"])
    report = json.loads(capsys.readouterr().out)
    assert report["observations_written"] == 1
    with pytest.raises(SystemExit) as exit_info:
        main(["ira", str(source), str(destination), "--source-timezone", "Etc/UTC"])
    assert exit_info.value.code == 2
