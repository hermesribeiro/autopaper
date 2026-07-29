from pathlib import Path

import pytest

from autopaper_agent.config import ConfigError, load_settings


def write(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def test_load_settings_reads_fixed_autopaper_and_secrets_files(tmp_path):
    write(
        tmp_path / "autopaper.toml",
        """
        [zotero]
        library_id = "123456"
        library_type = "user"
        local = true
        collection_key = "ABCDEF"

        [index]
        persist_dir = ".autopaper/index"

        [llm]
        model = "gpt-4o-mini"
        """,
    )
    write(
        tmp_path / "secrets.toml",
        """
        [zotero]
        api_key = "zotero-secret"

        [openai]
        api_key = "openai-secret"
        """,
    )

    settings = load_settings(tmp_path)

    assert settings.zotero.library_id == "123456"
    assert settings.zotero.library_type == "user"
    assert settings.zotero.local is True
    assert settings.zotero.collection_key == "ABCDEF"
    assert settings.index.persist_dir == tmp_path / ".autopaper/index"
    assert settings.llm.model == "gpt-4o-mini"
    assert settings.zotero_secrets.api_key == "zotero-secret"
    assert settings.openai_secrets.api_key == "openai-secret"


def test_load_settings_rejects_missing_autopaper_toml(tmp_path):
    write(
        tmp_path / "secrets.toml",
        """
        [zotero]
        api_key = "zotero-secret"
        [openai]
        api_key = "openai-secret"
        """,
    )

    with pytest.raises(ConfigError, match="Missing autopaper.toml"):
        load_settings(tmp_path)


def test_load_settings_rejects_missing_secret(tmp_path):
    write(
        tmp_path / "autopaper.toml",
        """
        [zotero]
        library_id = "123456"
        library_type = "user"
        local = true
        collection_key = "ABCDEF"
        """,
    )
    write(
        tmp_path / "secrets.toml",
        """
        [zotero]
        api_key = "zotero-secret"
        """,
    )

    with pytest.raises(ConfigError, match="openai.api_key"):
        load_settings(tmp_path)


def test_load_settings_rejects_unsupported_library_type(tmp_path):
    write(
        tmp_path / "autopaper.toml",
        """
        [zotero]
        library_id = "123456"
        library_type = "team"
        local = true
        collection_key = "ABCDEF"
        """,
    )
    write(
        tmp_path / "secrets.toml",
        """
        [zotero]
        api_key = "zotero-secret"
        [openai]
        api_key = "openai-secret"
        """,
    )

    with pytest.raises(ConfigError, match="library_type"):
        load_settings(tmp_path)
