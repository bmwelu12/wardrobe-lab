import pytest
from pydantic import ValidationError

from wardrobe_lab.config import Settings, is_loopback


def test_default_host_is_loopback() -> None:
    assert Settings().host == "127.0.0.1"


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.5", "::1", "localhost"])
def test_loopback_hosts_accepted(host: str) -> None:
    assert is_loopback(host)
    assert Settings(host=host).host == host


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.20", "::", "example.com"])
def test_non_loopback_hosts_refused(host: str) -> None:
    assert not is_loopback(host)
    with pytest.raises(ValidationError):
        Settings(host=host)


def test_env_cannot_open_the_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WARDROBE_LAB_HOST", "0.0.0.0")
    with pytest.raises(ValidationError):
        Settings()
