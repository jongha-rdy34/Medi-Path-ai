"""Production settings come from the environment (T31: Caddy in front, HTTPS)."""

import importlib

import config.settings as settings_module


def reload_with(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return importlib.reload(settings_module)


def test_csrf_trusted_origins_and_hosts_from_env(monkeypatch):
    s = reload_with(
        monkeypatch,
        DJANGO_ALLOWED_HOSTS="medipath.duckdns.org",
        DJANGO_CSRF_TRUSTED_ORIGINS="https://medipath.duckdns.org",
    )

    assert s.ALLOWED_HOSTS == ["medipath.duckdns.org"]
    assert s.CSRF_TRUSTED_ORIGINS == ["https://medipath.duckdns.org"]
    monkeypatch.delenv("DJANGO_CSRF_TRUSTED_ORIGINS")
    assert importlib.reload(settings_module).CSRF_TRUSTED_ORIGINS == []


def test_https_is_detected_behind_the_proxy(monkeypatch):
    s = reload_with(monkeypatch)

    # Caddy terminates TLS and sets X-Forwarded-Proto (Django docs: SECURE_PROXY_SSL_HEADER).
    assert s.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")
    assert s.DEBUG is False
