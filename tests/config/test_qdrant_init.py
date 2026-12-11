from pathlib import Path

import pytest

from busmora_ai.main_qdrant_init import ensure_env_file, validate_local_qdrant_url


def test_ensure_env_file_creates_from_example(tmp_path: Path) -> None:
    example = tmp_path / ".env.example"
    env = tmp_path / ".env"
    example.write_text("BUSMORA_AI_QDRANT__URL=http://127.0.0.1:6333\n", encoding="utf-8")

    ensure_env_file(env, example)

    assert env.read_text(encoding="utf-8") == example.read_text(encoding="utf-8")


def test_ensure_env_file_preserves_existing_values_and_adds_missing_qdrant_url(
    tmp_path: Path,
) -> None:
    example = tmp_path / ".env.example"
    env = tmp_path / ".env"
    example.write_text("BUSMORA_AI_QDRANT__URL=http://127.0.0.1:6333\n", encoding="utf-8")
    env.write_text("BUSMORA_AI_LOG_LEVEL=DEBUG\n", encoding="utf-8")

    ensure_env_file(env, example)

    assert env.read_text(encoding="utf-8") == (
        "BUSMORA_AI_LOG_LEVEL=DEBUG\nBUSMORA_AI_QDRANT__URL=http://127.0.0.1:6333\n"
    )


def test_ensure_env_file_does_not_overwrite_an_existing_qdrant_url(tmp_path: Path) -> None:
    example = tmp_path / ".env.example"
    env = tmp_path / ".env"
    example.write_text("BUSMORA_AI_QDRANT__URL=http://127.0.0.1:6333\n", encoding="utf-8")
    env.write_text("BUSMORA_AI_QDRANT__URL=http://localhost:6333\n", encoding="utf-8")

    ensure_env_file(env, example)

    assert env.read_text(encoding="utf-8") == "BUSMORA_AI_QDRANT__URL=http://localhost:6333\n"


def test_qdrant_init_refuses_remote_database_urls() -> None:
    with pytest.raises(RuntimeError, match="localhost"):
        validate_local_qdrant_url("https://qdrant.example.com:6333")
