"""SQLite 数据层：自动建表、首次灌入模拟数据，并提供清晰的读写接口。"""

from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from config import DB_PATH
from data import (
    generate_eval_questions,
    generate_kb_documents,
    generate_market_data,
    generate_news_data,
    generate_prompt_templates,
)
from news import extract_news_rule


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def get_connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """每次请求使用独立连接，兼容 Streamlit 的重复脚本执行。"""
    path = Path(db_path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS market_daily (
    trade_date TEXT PRIMARY KEY,
    spot_price REAL NOT NULL CHECK (spot_price > 0),
    futures_price REAL NOT NULL CHECK (futures_price > 0),
    basis REAL NOT NULL,
    port_inventory REAL NOT NULL CHECK (port_inventory >= 0),
    tire_rate REAL NOT NULL CHECK (tire_rate BETWEEN 0 AND 100),
    CHECK (ABS(basis - (spot_price - futures_price)) < 0.0001)
);

CREATE TABLE IF NOT EXISTS news (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    publish_date TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    source TEXT NOT NULL,
    impact_direction TEXT NOT NULL,
    impact_intensity TEXT NOT NULL,
    variables_json TEXT NOT NULL,
    summary TEXT NOT NULL,
    extraction_method TEXT NOT NULL,
    extracted_at TEXT NOT NULL,
    expected_category TEXT NOT NULL,
    expected_direction TEXT NOT NULL,
    expected_intensity TEXT NOT NULL,
    expected_variables_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kb_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_key TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    source_name TEXT NOT NULL,
    content TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id TEXT NOT NULL UNIQUE,
    question TEXT NOT NULL,
    expected_doc_keys_json TEXT NOT NULL,
    required_terms_json TEXT NOT NULL,
    should_refuse INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS prompt_templates (
    name TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    content TEXT NOT NULL,
    current_version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prompt_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    template_name TEXT NOT NULL,
    version INTEGER NOT NULL,
    content TEXT NOT NULL,
    change_note TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(template_name, version),
    FOREIGN KEY(template_name) REFERENCES prompt_templates(name) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    confirmed_at TEXT,
    status TEXT NOT NULL,
    final_summary TEXT NOT NULL DEFAULT '',
    confirmation_note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS agent_steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    step_order INTEGER NOT NULL,
    step_name TEXT NOT NULL,
    input_text TEXT NOT NULL,
    output_text TEXT NOT NULL,
    status TEXT NOT NULL,
    duration_ms INTEGER NOT NULL,
    FOREIGN KEY(run_id) REFERENCES agent_runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    feedback_date TEXT NOT NULL,
    target_key TEXT NOT NULL,
    point_text TEXT NOT NULL,
    helpful INTEGER NOT NULL CHECK (helpful IN (0, 1)),
    correction TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_news_date_category ON news(publish_date, category);
CREATE INDEX IF NOT EXISTS idx_agent_steps_run ON agent_steps(run_id, step_order);
"""


def _seed_database(conn: sqlite3.Connection) -> None:
    """首次启动时在一个事务中写入全部模拟数据。"""
    market_rows = generate_market_data()
    conn.executemany(
        """
        INSERT INTO market_daily
        (trade_date, spot_price, futures_price, basis, port_inventory, tire_rate)
        VALUES (:trade_date, :spot_price, :futures_price, :basis, :port_inventory, :tire_rate)
        """,
        market_rows,
    )

    for raw in generate_news_data():
        extracted = extract_news_rule(raw["title"], raw["body"])
        conn.execute(
            """
            INSERT INTO news (
                publish_date, category, title, body, source,
                impact_direction, impact_intensity, variables_json, summary, extraction_method, extracted_at,
                expected_category, expected_direction, expected_intensity, expected_variables_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                raw["publish_date"],
                extracted["category"],
                raw["title"],
                raw["body"],
                raw["source"],
                extracted["direction"],
                extracted["intensity"],
                json.dumps(extracted["variables"], ensure_ascii=False),
                extracted["summary"],
                extracted["method"],
                _now(),
                raw["expected_category"],
                raw["expected_direction"],
                raw["expected_intensity"],
                json.dumps(raw["expected_variables"], ensure_ascii=False),
            ),
        )

    conn.executemany(
        """
        INSERT INTO kb_documents (doc_key, title, category, source_name, content)
        VALUES (:doc_key, :title, :category, :source_name, :content)
        """,
        generate_kb_documents(),
    )

    for item in generate_eval_questions():
        conn.execute(
            """
            INSERT INTO eval_questions
            (question_id, question, expected_doc_keys_json, required_terms_json, should_refuse)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                item["question_id"],
                item["question"],
                json.dumps(item["expected_doc_keys"], ensure_ascii=False),
                json.dumps(item["required_terms"], ensure_ascii=False),
                item["should_refuse"],
            ),
        )

    for template in generate_prompt_templates():
        now = _now()
        conn.execute(
            """
            INSERT INTO prompt_templates (name, description, content, current_version, updated_at)
            VALUES (?, ?, ?, 1, ?)
            """,
            (template["name"], template["description"], template["content"], now),
        )
        conn.execute(
            """
            INSERT INTO prompt_versions (template_name, version, content, change_note, created_at)
            VALUES (?, 1, ?, ?, ?)
            """,
            (template["name"], template["content"], "初始模板", now),
        )

    conn.executemany(
        "INSERT INTO app_meta (key, value) VALUES (?, ?)",
        [
            ("schema_version", "1"),
            ("seeded_at", _now()),
            ("mock_today", "2026-12-18"),
            ("data_notice", "全部为模拟数据，仅用于面试演示"),
        ],
    )


def init_db(db_path: str | Path | None = None) -> None:
    """自动建表；若行情表为空则写入完整初始数据。可重复调用。"""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA)
        market_count = conn.execute("SELECT COUNT(*) FROM market_daily").fetchone()[0]
        if market_count == 0:
            _seed_database(conn)


def reset_database(db_path: str | Path | None = None) -> None:
    """仅用于开发/测试：删除数据文件后重新初始化。"""
    path = Path(db_path or DB_PATH)
    if path.exists():
        path.unlink()
    init_db(path)


def _rows(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def get_market_data() -> list[dict[str, Any]]:
    with get_connection() as conn:
        return _rows(conn.execute("SELECT * FROM market_daily ORDER BY trade_date").fetchall())


def get_news() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = _rows(conn.execute("SELECT * FROM news ORDER BY publish_date DESC, id ASC").fetchall())
    for row in rows:
        row["variables"] = json.loads(row.pop("variables_json"))
        row["expected_variables"] = json.loads(row.pop("expected_variables_json"))
    return rows


def get_kb_documents() -> list[dict[str, Any]]:
    with get_connection() as conn:
        return _rows(conn.execute("SELECT * FROM kb_documents ORDER BY id").fetchall())


def get_eval_questions() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = _rows(conn.execute("SELECT * FROM eval_questions ORDER BY id").fetchall())
    for row in rows:
        row["expected_doc_keys"] = json.loads(row.pop("expected_doc_keys_json"))
        row["required_terms"] = json.loads(row.pop("required_terms_json"))
    return rows


def get_prompt_templates() -> list[dict[str, Any]]:
    with get_connection() as conn:
        return _rows(conn.execute("SELECT * FROM prompt_templates ORDER BY rowid").fetchall())


def get_prompt_template(name: str) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM prompt_templates WHERE name = ?", (name,)).fetchone()
    return dict(row) if row else None


def save_prompt_version(name: str, content: str, change_note: str) -> int:
    """保存 Prompt 新版本并返回版本号；空内容或空变更说明会被拒绝。"""
    cleaned = content.strip()
    note = change_note.strip()
    if not cleaned:
        raise ValueError("Prompt 内容不能为空")
    if not note:
        raise ValueError("请填写本次修改说明")
    with get_connection() as conn:
        current = conn.execute(
            "SELECT current_version FROM prompt_templates WHERE name = ?", (name,)
        ).fetchone()
        if not current:
            raise ValueError("Prompt 模板不存在")
        next_version = int(current["current_version"]) + 1
        now = _now()
        conn.execute(
            """
            INSERT INTO prompt_versions (template_name, version, content, change_note, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, next_version, cleaned, note, now),
        )
        conn.execute(
            "UPDATE prompt_templates SET content = ?, current_version = ?, updated_at = ? WHERE name = ?",
            (cleaned, next_version, now, name),
        )
    return next_version


def get_prompt_versions(name: str) -> list[dict[str, Any]]:
    with get_connection() as conn:
        return _rows(
            conn.execute(
                "SELECT * FROM prompt_versions WHERE template_name = ? ORDER BY version DESC",
                (name,),
            ).fetchall()
        )


def create_agent_run() -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO agent_runs (started_at, status) VALUES (?, 'running')",
            (_now(),),
        )
        return int(cursor.lastrowid)


def save_agent_steps(run_id: int, steps: list[dict[str, Any]]) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM agent_steps WHERE run_id = ?", (run_id,))
        conn.executemany(
            """
            INSERT INTO agent_steps
            (run_id, step_order, step_name, input_text, output_text, status, duration_ms)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    run_id,
                    step["order"],
                    step["name"],
                    step["input"],
                    step["output"],
                    step["status"],
                    int(step["duration_ms"]),
                )
                for step in steps
            ],
        )


def finish_agent_run(run_id: int, status: str, final_summary: str = "") -> None:
    fields = "status = ?, final_summary = ?"
    params: list[Any] = [status, final_summary]
    if status in {"completed", "failed"}:
        fields += ", completed_at = ?"
        params.append(_now())
    params.append(run_id)
    with get_connection() as conn:
        conn.execute(f"UPDATE agent_runs SET {fields} WHERE id = ?", params)


def confirm_agent_run(run_id: int, note: str = "") -> None:
    """人工确认是工作流最后一个显式步骤，确认后才记为完成。"""
    now = _now()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE agent_runs
            SET status = 'completed', confirmed_at = ?, completed_at = ?, confirmation_note = ?
            WHERE id = ?
            """,
            (now, now, note.strip() or "人工已复核", run_id),
        )
        conn.execute(
            "UPDATE agent_steps SET status = '完成' WHERE run_id = ? AND step_order = 7",
            (run_id,),
        )


def get_agent_run(run_id: int) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
    return dict(row) if row else None


def get_latest_agent_run() -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM agent_runs ORDER BY id DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def get_agent_steps(run_id: int) -> list[dict[str, Any]]:
    with get_connection() as conn:
        return _rows(
            conn.execute(
                "SELECT * FROM agent_steps WHERE run_id = ? ORDER BY step_order", (run_id,)
            ).fetchall()
        )


def add_feedback(point_text: str, helpful: bool, correction: str, target_key: str) -> int:
    clean_point = point_text.strip()
    clean_correction = correction.strip()
    if not clean_point:
        raise ValueError("反馈要点不能为空")
    if not clean_correction:
        raise ValueError("请填写修正意见，便于形成人工干预闭环")
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO feedback (feedback_date, target_key, point_text, helpful, correction, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("2026-12-18", target_key, clean_point, 1 if helpful else 0, clean_correction, _now()),
        )
        return int(cursor.lastrowid)


def get_feedback(limit: int = 20) -> list[dict[str, Any]]:
    with get_connection() as conn:
        return _rows(
            conn.execute("SELECT * FROM feedback ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        )


def database_counts() -> dict[str, int]:
    tables = ["market_daily", "news", "kb_documents", "eval_questions", "feedback"]
    with get_connection() as conn:
        return {table: int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in tables}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="初始化或重置模拟数据库")
    parser.add_argument("--reset", action="store_true", help="删除数据库并重新生成模拟数据")
    args = parser.parse_args()
    if args.reset:
        reset_database()
    else:
        init_db()
    print(json.dumps(database_counts(), ensure_ascii=False, indent=2))
