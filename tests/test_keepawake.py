from freeroom import keepawake


def test_does_nothing_without_a_public_address():
    assert keepawake.start("", 600) is None
    assert keepawake.start("https://example.test", 0) is None


def test_ping_survives_a_network_error(monkeypatch):
    def down(*args, **kwargs):
        raise keepawake.requests.ConnectionError("down")

    monkeypatch.setattr(keepawake.requests, "get", down)
    keepawake.ping("https://example.test/healthz")
