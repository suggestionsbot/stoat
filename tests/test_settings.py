import pytest

from bot.settings import InvalidSettings, load_settings

REQUIRED = {
    "STOAT_BOT_TOKEN": "secret-token",
    "DATABASE_URL": "postgresql://user:secret-password@localhost/db",
}


def test_defaults():
    settings = load_settings(REQUIRED)

    assert settings.default_prefix == "s!"
    assert settings.log_level == "INFO"
    assert settings.api_url == "https://api.stoat.chat"
    assert settings.websocket_url == "wss://events.stoat.chat"
    assert settings.is_telemetry_on is False


def test_blank_settings_use_the_default():
    settings = load_settings(REQUIRED | {"DEFAULT_PREFIX": "", "STOAT_API_URL": " "})

    assert settings.default_prefix == "s!"
    assert settings.api_url == "https://api.stoat.chat"


def test_telemetry_can_be_turned_on():
    assert load_settings(REQUIRED | {"OTEL_ENABLED": "True"}).is_telemetry_on is True


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+asyncpg"])
def test_database_url_uses_asyncpg(scheme):
    url = f"{scheme}://user:pass@localhost/db"
    settings = load_settings(REQUIRED | {"DATABASE_URL": url})

    assert settings.database_url == "postgresql+asyncpg://user:pass@localhost/db"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("STOAT_BOT_TOKEN", ""),
        ("OTEL_ENABLED", "yes"),
        ("DATABASE_URL", ""),
        ("DATABASE_URL", "mysql://user:secret-password@localhost/db"),
        ("DATABASE_URL", "postgresql://user:secret:p@ss:secret@localhost/db"),
        ("DATABASE_URL", f"{REQUIRED['DATABASE_URL']}?channel_binding=require"),
        ("DEFAULT_PREFIX", "a b"),
        ("STOAT_WS_URL", "wss://events.example.com"),
        ("STOAT_API_URL", "https://api.example.com"),
        ("LOG_LEVEL", "LOUD"),
    ],
)
def test_invalid_settings_name_the_setting_without_its_secret(name, value):
    with pytest.raises(InvalidSettings, match=name) as error:
        load_settings(REQUIRED | {name: value})

    assert "secret" not in str(error.value)


def test_stoat_addresses_need_the_right_scheme():
    addresses = {"STOAT_API_URL": "https://a.example", "STOAT_WS_URL": "b.example"}

    with pytest.raises(InvalidSettings, match="STOAT_WS_URL must start with"):
        load_settings(REQUIRED | addresses)


def test_links_use_the_instances_own_address():
    settings = load_settings(REQUIRED | {"STOAT_APP_URL": "https://a.example/"})

    assert settings.app_url == "https://a.example"
    with pytest.raises(InvalidSettings, match="STOAT_APP_URL must start with"):
        load_settings(REQUIRED | {"STOAT_APP_URL": "a.example"})


def test_a_hosted_database_url_with_sslmode_works_with_asyncpg():
    url = f"{REQUIRED['DATABASE_URL']}?sslmode=require"
    settings = load_settings(REQUIRED | {"DATABASE_URL": url})

    assert settings.database_url.endswith("@localhost/db?ssl=require")


def test_secrets_are_not_printed():
    assert "secret" not in repr(load_settings(REQUIRED))
