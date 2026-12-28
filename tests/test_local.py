import secrets
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from intent_server.db import Database
from intent_server.demo import run
from intent_server.server import IntentService, create_app


def test_demo(capsys):
    run()
    result = capsys.readouterr().out
    assert (
        "合成匹配 1" in result
        and "declined 连接数 0" in result
        and "再次发现 0" in result
    )


def test_http(monkeypatch):
    s = IntentService(Database("sqlite:///:memory:"))
    monkeypatch.delenv("TONGLOO_TOKEN", raising=False)
    with pytest.raises(RuntimeError):
        create_app(s)
    token = secrets.token_hex(32)
    monkeypatch.setenv("TONGLOO_TOKEN", token)
    client = TestClient(create_app(s))
    body = dict(
        jsonrpc="2.0", id=1, method="tools/call", params=dict(name="get_profile")
    )
    assert client.post("/mcp", json=body).status_code == 401
    client.headers.update({"Authorization": "Bearer " + token})
    r = client.post("/mcp", json=body).json()["result"]["structuredContent"]
    assert r["public_user_id"] == "000000001" and "user_id" not in r
    body["params"]["arguments"] = {"user_id": "someone"}
    assert client.post("/mcp", json=body).json()["error"]["code"] == -32602


def test_numbers(tmp_path):
    path = "sqlite:///" + str(tmp_path / "test.db")
    db = Database(path)
    with ThreadPoolExecutor(5) as pool:
        numbers = list(
            pool.map(lambda x: Database(path).ensure_user(str(x % 5)), range(15))
        )
    assert len(set(numbers)) == 5 and numbers[:5] == numbers[5:10]
    db.execute("UPDATE user_number_sequence SET next_number=1000000000")
    with pytest.raises(OverflowError):
        db.ensure_user("extra")
    assert db.ensure_user("0") == numbers[0]
