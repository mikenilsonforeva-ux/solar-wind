from solar_wind.data.providers.network import normalize_proxy_environment


def test_normalize_socks_proxy_scheme(monkeypatch):
    monkeypatch.setenv("ALL_PROXY", "socks://127.0.0.1:2080/")
    normalize_proxy_environment()
    assert __import__("os").environ["ALL_PROXY"] == "socks5://127.0.0.1:2080/"


def test_leave_http_proxy_unchanged(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:2080")
    normalize_proxy_environment()
    assert __import__("os").environ["HTTPS_PROXY"] == "http://127.0.0.1:2080"
