from solar_wind.data.providers.network import normalize_proxy_environment


def test_normalize_socks_proxy_scheme(monkeypatch):
    monkeypatch.setenv("ALL_PROXY", "socks://127.0.0.1:2080/")
    normalize_proxy_environment()
    assert __import__("os").environ["ALL_PROXY"] == "socks5://127.0.0.1:2080/"


def test_leave_http_proxy_unchanged(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:2080")
    normalize_proxy_environment()
    assert __import__("os").environ["HTTPS_PROXY"] == "http://127.0.0.1:2080"


def test_get_json_with_retry_recovers_from_transient_server_error():
    import httpx

    from solar_wind.data.providers.network import get_json_with_retry

    class Response:
        def __init__(self, status, payload):
            self.status_code = status
            self.payload = payload

        def raise_for_status(self):
            if self.status_code >= 400:
                request = httpx.Request("GET", "https://example.test/data")
                response = httpx.Response(self.status_code, request=request)
                raise httpx.HTTPStatusError("temporary failure", request=request, response=response)

        def json(self):
            return self.payload

    class Client:
        def __init__(self):
            self.responses = [Response(503, None), Response(200, [{"value": 7}])]
            self.calls = 0

        def get(self, _url):
            self.calls += 1
            return self.responses.pop(0)

    client = Client()
    assert get_json_with_retry(client, "https://example.test/data", retry_delay=0) == [{"value": 7}]
    assert client.calls == 2


def test_get_json_with_retry_does_not_retry_client_errors():
    import httpx
    import pytest

    from solar_wind.data.providers.network import get_json_with_retry

    class Client:
        calls = 0

        def get(self, _url):
            self.calls += 1
            request = httpx.Request("GET", "https://example.test/data")
            response = httpx.Response(404, request=request)
            raise httpx.HTTPStatusError("not found", request=request, response=response)

    client = Client()
    with pytest.raises(httpx.HTTPStatusError):
        get_json_with_retry(client, "https://example.test/data", retry_delay=0)
    assert client.calls == 1


def test_get_json_with_retry_retries_transport_errors():
    import httpx

    from solar_wind.data.providers.network import get_json_with_retry

    class Client:
        calls = 0

        def get(self, _url):
            self.calls += 1
            if self.calls == 1:
                raise httpx.ConnectError("connection reset")
            return type("Response", (), {"raise_for_status": lambda self: None,
                                         "json": lambda self: {"ok": True}})()

    client = Client()
    assert get_json_with_retry(client, "https://example.test/data", retry_delay=0) == {"ok": True}
    assert client.calls == 2


def test_get_json_with_retry_honors_bounded_retry_after(monkeypatch):
    import httpx

    from solar_wind.data.providers.network import get_json_with_retry

    sleeps = []
    monkeypatch.setattr("time.sleep", sleeps.append)

    class Client:
        calls = 0

        def get(self, url):
            self.calls += 1
            request = httpx.Request("GET", url)
            if self.calls == 1:
                response = httpx.Response(429, headers={"Retry-After": "9"}, request=request)
                raise httpx.HTTPStatusError("rate limited", request=request, response=response)
            return httpx.Response(200, json={"ok": True}, request=request)

    client = Client()
    assert get_json_with_retry(client, "https://example.test/data") == {"ok": True}
    assert sleeps == [5.0]
    assert client.calls == 2


def test_get_json_with_retry_does_not_retry_invalid_json():
    import httpx
    import pytest

    from solar_wind.data.providers.network import get_json_with_retry

    class Client:
        calls = 0

        def get(self, url):
            self.calls += 1
            request = httpx.Request("GET", url)
            return httpx.Response(200, content=b"{invalid", request=request)

    client = Client()
    with pytest.raises(ValueError):
        get_json_with_retry(client, "https://example.test/data", retry_delay=0)
    assert client.calls == 1


def test_get_json_with_retry_stops_after_configured_attempts():
    import httpx
    import pytest

    from solar_wind.data.providers.network import get_json_with_retry

    class Client:
        calls = 0

        def get(self, url):
            self.calls += 1
            request = httpx.Request("GET", url)
            response = httpx.Response(503, request=request)
            raise httpx.HTTPStatusError("unavailable", request=request, response=response)

    client = Client()
    with pytest.raises(httpx.HTTPStatusError):
        get_json_with_retry(client, "https://example.test/data", attempts=3, retry_delay=0)
    assert client.calls == 3
