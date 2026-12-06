"""PostgreSQL SQL adaptation — LIKE/strftime percent escaping for psycopg2."""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import _pg_escape_bare_percent, list_feature_flags  # noqa: E402


@pytest.mark.parametrize(
    "sql,expected",
    [
        ("WHERE key LIKE 'flag_%'", "WHERE key LIKE 'flag_%%'"),
        ("WHERE key LIKE %s", "WHERE key LIKE %s"),
        ("strftime('%w', ts)", "strftime('%%w', ts)"),
        ("WHERE a=%s AND b LIKE 'x%y'", "WHERE a=%s AND b LIKE 'x%%y'"),
    ],
)
def test_pg_escape_bare_percent(sql: str, expected: str) -> None:
    assert _pg_escape_bare_percent(sql.replace("?", "%s")) == expected


def test_list_feature_flags_sqlite_smoke() -> None:
    """Parameterized LIKE works on SQLite (local CI)."""
    flags = list_feature_flags()
    assert isinstance(flags, dict)
