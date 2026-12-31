"""Stage I: component guardrail, T-SI-20. Moved unchanged from the security tests."""

from __future__ import annotations

from pathlib import Path

import pytest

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


def test_guardrail_detects_a_planted_redis_pin_in_the_python_lock(tmp_path: Path) -> None:
    # GRD-1 gap: .lock files were not scanned, so a planted cache package in the lock passed.
    from app.guardrails import forbidden_components

    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "requirements.lock").write_text(
        "fastapi==0.115.0 \\\n    --hash=sha256:" + "a" * 64 + "\n"
        "redis==5.0.1 \\\n    --hash=sha256:" + "b" * 64 + "\n",
        encoding="utf-8",
    )
    assert "cache:api/requirements.lock" in forbidden_components(repo_root=tmp_path)


def test_guardrail_detects_a_planted_line_in_a_dockerfile(tmp_path: Path) -> None:
    # GRD-1 gap: Dockerfiles have no suffix and were skipped.
    from app.guardrails import forbidden_components

    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "Dockerfile").write_text("FROM python:3.12\nRUN pip install redis\n", encoding="utf-8")
    (tmp_path / "api" / "Dockerfile.test").write_text(
        "FROM python:3.12\nRUN pip install kafka-python\n", encoding="utf-8"
    )
    (tmp_path / "worker.dockerfile").write_text("FROM python:3.12\nRUN pip install ollama\n", encoding="utf-8")
    hits = forbidden_components(repo_root=tmp_path)
    assert "cache:api/Dockerfile" in hits
    assert "message-queue:api/Dockerfile.test" in hits
    assert "second-ai-provider:worker.dockerfile" in hits


def test_guardrail_ignores_a_commented_out_dockerfile_line(tmp_path: Path) -> None:
    from app.guardrails import forbidden_components

    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "Dockerfile").write_text("FROM python:3.12\n# RUN pip install redis\n", encoding="utf-8")
    assert forbidden_components(repo_root=tmp_path) == []


def test_guardrail_detects_a_planted_file_inside_a_nested_docs_folder(tmp_path: Path) -> None:
    # GRD-1 gap: any folder named docs was skipped, wherever it was.
    from app.guardrails import forbidden_components

    (tmp_path / "api" / "docs").mkdir(parents=True)
    (tmp_path / "api" / "docs" / "planted.py").write_text("broker = 'kafka'\n", encoding="utf-8")
    assert "message-queue:api/docs/planted.py" in forbidden_components(repo_root=tmp_path)


def test_guardrail_skips_root_docs_and_work_but_not_nested_folders_of_the_same_name(tmp_path: Path) -> None:
    from app.guardrails import forbidden_components

    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "note.py").write_text("broker = 'kafka'\n", encoding="utf-8")
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "scratch.py").write_text("store = 'redis'\n", encoding="utf-8")
    (tmp_path / "api" / "work").mkdir(parents=True)
    (tmp_path / "api" / "work" / "planted.py").write_text("store = 'redis'\n", encoding="utf-8")
    hits = forbidden_components(repo_root=tmp_path)
    assert hits == ["cache:api/work/planted.py"]


_VENDOR_CASES = [
    ("message-queue", "activemq"),
    ("message-queue", "kombu"),
    ("message-queue", "pika"),
    ("message-queue", "google pubsub"),
    ("message-queue", "cloud.pubsub"),
    ("message-queue", "apache pulsar"),
    ("cache", "ioredis"),
    ("cache", "valkey"),
    ("cache", "memcache"),
    ("cache", "keydb"),
    ("search", "typesense"),
    ("search", "solr"),
    ("second-ai-provider", "ollama"),
    ("second-ai-provider", "mistral"),
    ("second-ai-provider", "groq"),
    ("second-ai-provider", "aws bedrock"),
    ("second-ai-provider", "bedrock-runtime"),
]


@pytest.mark.parametrize(("rule", "word"), _VENDOR_CASES)
def test_guardrail_detects_each_added_vendor(tmp_path: Path, rule: str, word: str) -> None:
    from app.guardrails import forbidden_components

    (tmp_path / "planted.py").write_text(f"client = {word!r}\n", encoding="utf-8")
    assert f"{rule}:planted.py" in forbidden_components(repo_root=tmp_path)


def test_guardrail_does_not_flag_ordinary_words_that_share_a_vendor_name(tmp_path: Path) -> None:
    from app.guardrails import forbidden_components

    (tmp_path / "prose.py").write_text(
        "note = 'the bedrock of the design is solid'\n"
        "label = 'a solar panel and a solution'\n"
        "tag = 'bedrockish pubsubber'\n"
        "topic = 'a pubsub topic name in prose'\n",
        encoding="utf-8",
    )
    assert forbidden_components(repo_root=tmp_path) == []


def test_guardrail_skips_only_the_one_provider_schema_file_not_its_folder(tmp_path: Path) -> None:
    # GRD-1 review fix: the whole provider_schema folder was skipped, so a new file added there went unscanned.
    from app.guardrails import forbidden_components

    schema_dir = tmp_path / "api" / "app" / "registry" / "provider_schema"
    schema_dir.mkdir(parents=True)
    (schema_dir / "aws-5.100.0.json").write_text('{"description": "kafka opensearch"}\n', encoding="utf-8")
    (schema_dir / "planted_new.json").write_text('{"description": "kafka"}\n', encoding="utf-8")
    hits = forbidden_components(repo_root=tmp_path)
    assert "message-queue:api/app/registry/provider_schema/planted_new.json" in hits
    assert not any(item.endswith("aws-5.100.0.json") for item in hits)
