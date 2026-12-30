"""Stage I: component guardrail, T-SI-20. Moved unchanged from the security tests."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_guardrail_finds_no_queue_cache_search_or_second_ai_provider() -> None:
    from app.guardrails import forbidden_components  # SI-11.3

    assert forbidden_components(repo_root=REPO_ROOT) == []


def test_guardrail_detects_a_planted_queue_cache_search_and_second_ai_provider(tmp_path: Path) -> None:
    from app.guardrails import forbidden_components

    (tmp_path / "queue.py").write_text("broker = 'rabbitmq'\n", encoding="utf-8")
    (tmp_path / "cache.py").write_text("store = 'redis'\n", encoding="utf-8")
    (tmp_path / "search.py").write_text("engine = 'elasticsearch'\n", encoding="utf-8")
    (tmp_path / "model.py").write_text("provider = 'openai'\n", encoding="utf-8")
    hits = forbidden_components(repo_root=tmp_path)
    assert any(item.startswith("message-queue:") for item in hits)
    assert any(item.startswith("cache:") for item in hits)
    assert any(item.startswith("search:") for item in hits)
    assert any(item.startswith("second-ai-provider:") for item in hits)


def test_guardrail_ignores_prohibition_comments_but_detects_planted_usage(tmp_path: Path) -> None:
    from app.guardrails import forbidden_components

    (tmp_path / "docs_only.py").write_text(
        '"""No Celery and no Redis"""\n'
        "# No Celery and no Redis\n"
        "class Worker:\n"
        '    """No Celery and no Redis."""\n'
        "    def start(self) -> None:\n"
        '        """No Celery and no Redis."""\n'
        "        return None\n",
        encoding="utf-8",
    )
    (tmp_path / "notes.ts").write_text(
        "// No Celery and no Redis\n/* No Celery and no Redis */\nexport const ready = true;\n",
        encoding="utf-8",
    )
    (tmp_path / "compose.yml").write_text(
        "# No Celery and no Redis\nservices:\n  api:\n    image: app\n",
        encoding="utf-8",
    )
    assert forbidden_components(repo_root=tmp_path) == []

    (tmp_path / "planted.py").write_text(
        '"""No Celery and no Redis"""\n# still a prohibition comment\n'
        "broker = 'celery'\nstore = 'redis'\n",
        encoding="utf-8",
    )
    hits = forbidden_components(repo_root=tmp_path)
    assert "message-queue:planted.py" in hits
    assert "cache:planted.py" in hits
