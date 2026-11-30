"""Local SQLite storage with run isolation, durable provenance, and review history."""

import hashlib
import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

from .contracts import PostEvent, utc_now
from .scoring import CONFIG


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS runs (
              id TEXT PRIMARY KEY, name TEXT, mode TEXT, created_at TEXT, config TEXT, source_state TEXT);
            CREATE TABLE IF NOT EXISTS observations (
              run_id TEXT, identity TEXT, created_at TEXT, available_at TEXT, body TEXT, predictions TEXT,
              input_hash TEXT, PRIMARY KEY(run_id, identity));
            CREATE INDEX IF NOT EXISTS observation_time ON observations(run_id, created_at);
            CREATE TABLE IF NOT EXISTS alerts (
              id TEXT PRIMARY KEY, run_id TEXT, campaign_id TEXT, created_at TEXT, updated_at TEXT,
              status TEXT, body TEXT, UNIQUE(run_id,campaign_id));
            CREATE TABLE IF NOT EXISTS reviews (
              id INTEGER PRIMARY KEY AUTOINCREMENT, alert_id TEXT, at TEXT, status TEXT, note TEXT);
            CREATE TABLE IF NOT EXISTS briefs (
              id TEXT PRIMARY KEY, run_id TEXT, campaign_id TEXT, generated_at TEXT,
              cutoff TEXT, status TEXT, body TEXT);
            CREATE INDEX IF NOT EXISTS brief_run ON briefs(run_id, generated_at);
            CREATE TABLE IF NOT EXISTS brief_reviews (
              id INTEGER PRIMARY KEY AUTOINCREMENT, brief_id TEXT, at TEXT, status TEXT, note TEXT);
            CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS run_preferences (
              run_id TEXT PRIMARY KEY, archived INTEGER NOT NULL DEFAULT 0,
              monitor_enabled INTEGER NOT NULL DEFAULT 0, interval_seconds INTEGER NOT NULL DEFAULT 60);
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(str(self.path), timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=15000")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def decode_run(row):
        if row is None:
            return None
        result = dict(row)
        result["config"] = json.loads(result["config"])
        result["source_state"] = json.loads(result["source_state"])
        return result

    def create_run(self, name, mode, hashtag=None):
        run_id = uuid.uuid4().hex
        now = utc_now().isoformat()
        state = {
            "provider": "mastodon",
            "host": "mastodon.social",
            "hashtag": hashtag,
            "status": "idle",
            "cursor": None,
            "last_success_at": None,
            "last_attempt_at": None,
            "last_received_at": None,
            "last_matching_post_at": None,
            "coverage": "Best-effort hashtag sample visible to one Mastodon server; not a complete network stream",
        }
        with self.connect() as db:
            db.execute(
                "INSERT INTO runs VALUES(?,?,?,?,?,?)",
                (run_id, name, mode, now, json.dumps(CONFIG), json.dumps(state)),
            )
        return self.get_run(run_id)

    def get_run(self, run_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            result = self.decode_run(row)
            if result:
                result["post_count"] = db.execute(
                    "SELECT count(*) FROM observations WHERE run_id=?", (run_id,)
                ).fetchone()[0]
                preferences = db.execute(
                    "SELECT * FROM run_preferences WHERE run_id=?", (run_id,)
                ).fetchone()
                result["archived"] = (
                    bool(preferences["archived"]) if preferences else False
                )
                result["monitor"] = {
                    "enabled": bool(preferences["monitor_enabled"])
                    if preferences
                    else False,
                    "interval_seconds": preferences["interval_seconds"]
                    if preferences
                    else 60,
                }
            return result

    def list_runs(self, archived=False):
        with self.connect() as db:
            ids = [
                r[0]
                for r in db.execute(
                    "SELECT r.id FROM runs r LEFT JOIN run_preferences p ON p.run_id=r.id "
                    "WHERE coalesce(p.archived,0)=? ORDER BY r.created_at DESC LIMIT 100",
                    (int(archived),),
                )
            ]
        return [self.get_run(i) for i in ids]

    def settings(self):
        with self.connect() as db:
            return {
                r["key"]: json.loads(r["value"])
                for r in db.execute("SELECT * FROM app_settings")
            }

    def save_settings(self, values):
        # Only non-secret preferences are durable. Reject accidental credential storage.
        allowed = {"text_models_enabled", "ai_provider", "ai_model", "ai_language"}
        if set(values) - allowed:
            raise ValueError("Unsupported settings key")
        with self.connect() as db:
            for key, value in values.items():
                db.execute(
                    "INSERT INTO app_settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (key, json.dumps(value)),
                )

    def update_run(self, run_id, name, archived=False):
        with self.connect() as db:
            db.execute("UPDATE runs SET name=? WHERE id=?", (name, run_id))
            db.execute(
                "INSERT INTO run_preferences(run_id,archived) VALUES(?,?) ON CONFLICT(run_id) DO UPDATE SET archived=excluded.archived",
                (run_id, int(archived)),
            )
            if archived:
                db.execute(
                    "UPDATE run_preferences SET monitor_enabled=0 WHERE run_id=?",
                    (run_id,),
                )
        return self.get_run(run_id)

    def set_monitor(self, run_id, enabled, interval_seconds):
        with self.connect() as db:
            db.execute(
                "INSERT INTO run_preferences(run_id,monitor_enabled,interval_seconds) VALUES(?,?,?) ON CONFLICT(run_id) DO UPDATE SET monitor_enabled=excluded.monitor_enabled,interval_seconds=excluded.interval_seconds",
                (run_id, int(enabled), interval_seconds),
            )
        return self.get_run(run_id)["monitor"]

    def enabled_monitors(self):
        with self.connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    "SELECT run_id,interval_seconds FROM run_preferences WHERE monitor_enabled=1 AND archived=0"
                )
            ]

    def update_predictions(self, run_id, predictions):
        with self.connect() as db:
            db.executemany(
                "UPDATE observations SET predictions=? WHERE run_id=? AND identity=?",
                [
                    (json.dumps(scores), run_id, identity)
                    for identity, scores in predictions.items()
                ],
            )

    def source_state(self, run_id, state):
        with self.connect() as db:
            db.execute(
                "UPDATE runs SET source_state=? WHERE id=?", (json.dumps(state), run_id)
            )

    def add_posts(self, run_id, posts, predictions):
        inserted = 0
        with self.connect() as db:
            for post, scores in zip(posts, predictions, strict=True):
                serialized = post.model_dump(mode="json")
                result = db.execute(
                    "INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?,?,?)",
                    (
                        run_id,
                        post.identity,
                        post.created_at.isoformat(),
                        (post.observed_at or post.created_at).isoformat(),
                        json.dumps(serialized),
                        json.dumps(scores),
                        hashlib.sha256(post.text.encode()).hexdigest(),
                    ),
                )
                inserted += result.rowcount
        return inserted

    def observations(self, run_id, limit=5000, offset=0, cutoff=None, search=None):
        condition = "run_id=?"
        values = [run_id]
        if cutoff is not None:
            condition += " AND available_at<=? AND created_at<=?"
            values.extend([cutoff.isoformat(), cutoff.isoformat()])
        if search:
            condition += " AND (instr(lower(json_extract(body,'$.text')),lower(?))>0 OR instr(lower(json_extract(body,'$.account_id')),lower(?))>0)"
            values.extend([search, search])
        with self.connect() as db:
            rows = db.execute(
                f"SELECT * FROM observations WHERE {condition} ORDER BY available_at, identity LIMIT ? OFFSET ?",
                (*values, limit, offset),
            ).fetchall()
        return [
            {
                "post": json.loads(r["body"]),
                "signals": json.loads(r["predictions"]),
                "input_hash": r["input_hash"],
            }
            for r in rows
        ]

    def count_observations(self, run_id, cutoff=None, search=None):
        condition, values = "run_id=?", [run_id]
        if cutoff is not None:
            condition += " AND available_at<=? AND created_at<=?"
            values.extend([cutoff.isoformat(), cutoff.isoformat()])
        if search:
            condition += " AND (instr(lower(json_extract(body,'$.text')),lower(?))>0 OR instr(lower(json_extract(body,'$.account_id')),lower(?))>0)"
            values.extend([search, search])
        with self.connect() as db:
            return db.execute(
                f"SELECT count(*) FROM observations WHERE {condition}",
                values,
            ).fetchone()[0]

    def events(self, run_id):
        records = self.observations(run_id)
        return (
            [PostEvent.model_validate(r["post"]) for r in records],
            {
                f"{r['post']['source']}:{r['post']['post_id']}": r["signals"]
                for r in records
            },
        )

    def update_alerts(self, run_id, snapshot):
        now = utc_now().isoformat()
        with self.connect() as db:
            for campaign in snapshot["campaigns"]:
                identity = f"{run_id}:{campaign['id']}"
                db.execute(
                    """INSERT INTO alerts VALUES(?,?,?,?,?,?,?)
                              ON CONFLICT(run_id,campaign_id) DO UPDATE SET updated_at=excluded.updated_at,body=excluded.body""",
                    (
                        identity,
                        run_id,
                        campaign["id"],
                        now,
                        now,
                        "new",
                        json.dumps(campaign),
                    ),
                )

    def alerts(self, run_id):
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM alerts WHERE run_id=? ORDER BY updated_at DESC",
                (run_id,),
            ).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                item["body"] = json.loads(item["body"])
                item["reviews"] = [
                    dict(r)
                    for r in db.execute(
                        "SELECT at,status,note FROM reviews WHERE alert_id=? ORDER BY id",
                        (item["id"],),
                    )
                ]
                result.append(item)
            return result

    def review(self, alert_id, status, note):
        with self.connect() as db:
            result = db.execute(
                "UPDATE alerts SET status=? WHERE id=?", (status, alert_id)
            )
            if not result.rowcount:
                return False
            db.execute(
                "INSERT INTO reviews(alert_id,at,status,note) VALUES(?,?,?,?)",
                (alert_id, utc_now().isoformat(), status, note),
            )
        return True

    def save_brief(self, brief):
        with self.lock, self.connect() as db:
            existing = db.execute(
                "SELECT id FROM briefs WHERE id=?", (brief["id"],)
            ).fetchone()
            if not existing:
                count = db.execute(
                    "SELECT count(*) FROM briefs WHERE run_id=?", (brief["run_id"],)
                ).fetchone()[0]
                if count >= 100:
                    raise ValueError(
                        "This prototype bounds each run to 100 immutable briefs"
                    )
                db.execute(
                    "INSERT INTO briefs VALUES(?,?,?,?,?,?,?)",
                    (
                        brief["id"],
                        brief["run_id"],
                        brief["campaign_id"],
                        brief["generated_at"],
                        brief["cutoff"],
                        "new",
                        json.dumps(brief),
                    ),
                )
        return self.get_brief(brief["id"])

    def get_brief(self, brief_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM briefs WHERE id=?", (brief_id,)).fetchone()
            if row is None:
                return None
            return {
                "brief": json.loads(row["body"]),
                "review_status": row["status"],
                "reviews": [
                    dict(r)
                    for r in db.execute(
                        "SELECT at,status,note FROM brief_reviews WHERE brief_id=? ORDER BY id",
                        (brief_id,),
                    )
                ],
            }

    def list_briefs(self, run_id):
        with self.connect() as db:
            rows = db.execute(
                "SELECT id,campaign_id,generated_at,cutoff,status,"
                "json_extract(body,'$.workflow_mode') AS workflow_mode,"
                "json_extract(body,'$.ai_analysis.language') AS language "
                "FROM briefs WHERE run_id=? ORDER BY generated_at DESC",
                (run_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def review_brief(self, brief_id, status, note):
        with self.connect() as db:
            result = db.execute(
                "UPDATE briefs SET status=? WHERE id=?", (status, brief_id)
            )
            if not result.rowcount:
                return False
            db.execute(
                "INSERT INTO brief_reviews(brief_id,at,status,note) VALUES(?,?,?,?)",
                (brief_id, utc_now().isoformat(), status, note),
            )
        return True
