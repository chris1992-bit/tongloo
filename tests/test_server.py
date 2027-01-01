import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from intent_server.db import Database
from intent_server.server import IntentService, handle_rpc


def svc():
    return IntentService(Database("sqlite:///:memory:"))


def call(s, n, a, u="alice"):
    if n in {
        "upsert_profile",
        "request_connection",
        "respond_connection",
        "publish_intent",
        "create_intent",
    }:
        a = dict(a, confirmed=True)
    return json.loads(
        handle_rpc(
            s,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": n, "arguments": a},
            },
            u,
        )["result"]["content"][0]["text"]
    )


def test_profile_isolation():
    s = svc()
    call(s, "upsert_profile", {"display_name": "Alice"}, "alice")
    call(s, "upsert_profile", {"display_name": "Bob"}, "bob")
    assert call(s, "get_profile", {}, "alice")["display_name"] == "Alice"


def test_consent_and_outcome():
    s = svc()
    call(
        s,
        "create_intent",
        {
            "kind": "collaborate",
            "statement": "Python data platform",
            "visibility": "network",
        },
        "bob",
    )
    call(s, "upsert_profile", {"display_name": "A"}, "alice")
    c = call(
        s,
        "request_connection",
        {
            "target_user_id": call(s, "get_profile", {}, "bob")["public_user_id"],
            "purpose": "collaborate",
        },
        "alice",
    )
    assert c["confirmation_required"]
    with pytest.raises(ValueError):
        s.call("report_outcome", {"connection_id": c["id"], "summary": "x"}, "alice")
    with pytest.raises(ValueError):
        s.call(
            "respond_connection",
            {"connection_id": c["id"], "decision": "accept"},
            "alice",
        )
    call(
        s, "respond_connection", {"connection_id": c["id"], "decision": "accept"}, "bob"
    )
    assert (
        call(
            s,
            "report_outcome",
            {"connection_id": c["id"], "summary": "shipped"},
            "alice",
        )["status"]
        == "reported"
    )


def test_match_visibility():
    s = svc()
    call(
        s,
        "create_intent",
        {"kind": "x", "statement": "Python machine learning", "visibility": "network"},
        "bob",
    )
    call(
        s,
        "create_intent",
        {"kind": "x", "statement": "Python machine learning", "visibility": "private"},
        "carol",
    )
    assert len(call(s, "match_intents", {"query": "python"}, "alice")["items"]) == 1


def test_rpc_tools():
    s = svc()
    r = handle_rpc(s, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, "alice")
    assert len(r["result"]["tools"]) >= 10


def test_schema_unknown_idempotency_resources_export_and_empty_match():
    s = svc()
    listed = handle_rpc(
        s, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, "alice"
    )["result"]["tools"]
    cap = next(x for x in listed if x["name"] == "add_capability")
    assert (
        cap["inputSchema"]["additionalProperties"] is False
        and cap["annotations"]["readOnlyHint"] is False
    )
    bad = handle_rpc(
        s,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "add_capability",
                "arguments": {"name": "Python", "unexpected": 1},
            },
        },
        "alice",
    )
    assert bad["error"]["code"] == -32602
    args = {"name": "Python", "confirmed": True, "idempotency_key": "same"}
    first = json.loads(
        handle_rpc(
            s,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "add_capability", "arguments": args},
            },
            "alice",
        )["result"]["content"][0]["text"]
    )
    second = json.loads(
        handle_rpc(
            s,
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "add_capability", "arguments": args},
            },
            "alice",
        )["result"]["content"][0]["text"]
    )
    assert (
        first["id"] == second["id"]
        and len(s.db.query("SELECT * FROM capabilities WHERE user_id=?", ("alice",)))
        == 1
    )
    rr = handle_rpc(
        s,
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "resources/read",
            "params": {"uri": "intent://profile"},
        },
        "alice",
    )
    assert rr["result"]["contents"][0]["uri"] == "intent://profile"
    exported = json.loads(
        handle_rpc(
            s,
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "export_my_data", "arguments": {}},
            },
            "alice",
        )["result"]["content"][0]["text"]
    )
    assert "data" in exported and "profiles" in exported["data"]
    matches = json.loads(
        handle_rpc(
            s,
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "find_matches",
                    "arguments": {"query": "no-such-term"},
                },
            },
            "alice",
        )["result"]["content"][0]["text"]
    )
    assert matches["items"] == []


def test_public_intents_are_normalized_and_merged_per_user():
    s = svc()
    first = call(
        s,
        "publish_intent",
        {
            "kind": "collaboration",
            "statement": "  Shared  AI   partner ",
            "visibility": "public",
        },
        "alice",
    )
    duplicate = call(
        s,
        "publish_intent",
        {
            "kind": "COLLABORATION",
            "statement": "shared AI partner",
            "visibility": "network",
        },
        "alice",
    )
    rows = s.db.query(
        "SELECT * FROM intents WHERE user_id=? AND visibility IN ('network','public')",
        ("alice",),
    )
    assert first["id"] == duplicate["id"] and duplicate["deduplicated"] is True
    assert (
        duplicate["merged_intent_ids"] == []
        and len(rows) == 1
        and rows[0]["visibility"] == "network"
    )


def test_public_duplicate_history_is_preserved_without_cross_user_or_private_merge():
    s = svc()
    first = call(
        s,
        "publish_intent",
        {"kind": "collaboration", "statement": "same intent", "visibility": "network"},
        "alice",
    )
    # Pre-upgrade duplicate. Existing entries must not be silently retired.
    s.db.execute("DROP TRIGGER listed_insert")
    duplicate_id = "old-duplicate"
    s.db.execute(
        "INSERT INTO intents VALUES (?,?,?,?,?,?,?)",
        (
            duplicate_id,
            "alice",
            "COLLABORATION",
            " same   intent ",
            "active",
            "public",
            "2000-01-01T00:00:00+00:00",
        ),
    )
    bob = call(
        s,
        "publish_intent",
        {"kind": "collaboration", "statement": "same intent", "visibility": "public"},
        "bob",
    )
    private = call(
        s,
        "publish_intent",
        {"kind": "collaboration", "statement": "same intent", "visibility": "private"},
        "alice",
    )
    # Repeating a publish must not change historical records.
    merged = call(
        s,
        "publish_intent",
        {"kind": "collaboration", "statement": "same intent", "visibility": "network"},
        "alice",
    )
    statuses = {
        r["id"]: r["status"]
        for r in s.db.query("SELECT id,status FROM intents WHERE user_id=?", ("alice",))
    }
    assert (
        bob["public_user_id"] == call(s, "get_profile", {}, "bob")["public_user_id"]
        and bob["id"] != first["id"]
    )
    assert private["id"] != first["id"] and private["visibility"] == "private"
    assert (
        statuses[duplicate_id] == "active"
        and statuses[first["id"]] == "active"
        and merged["id"] == duplicate_id
    )


def test_public_intent_idempotency_replays_dedup_result():
    s = svc()
    args = {
        "kind": "collaboration",
        "statement": "idempotent intent",
        "visibility": "network",
        "idempotency_key": "intent-1",
    }
    first = call(s, "publish_intent", args, "alice")
    second = call(s, "publish_intent", args, "alice")
    assert first == second
    assert (
        len(
            s.db.query(
                "SELECT * FROM intents WHERE user_id=? AND status=?",
                ("alice", "active"),
            )
        )
        == 1
    )


def test_legacy_public_intent_remains_matchable():
    s = svc()
    call(
        s,
        "publish_intent",
        {
            "kind": "collaboration",
            "statement": "legacy public matching",
            "visibility": "public",
        },
        "bob",
    )
    assert len(call(s, "find_matches", {"query": "legacy"}, "alice")["items"]) == 1


def test_legacy_public_empty_canonical_is_matched_without_rewriting_history():
    s = svc()
    old_id = "legacy-public"
    s.db._conn.execute(
        "INSERT INTO intents VALUES (?,?,?,?,?,?,?,?)",
        (
            old_id,
            "alice",
            "Collaboration",
            "  Same   Legacy   Intent  ",
            "active",
            "public",
            "2000-01-01T00:00:00+00:00",
            "",
        ),
    )
    s.db._conn.commit()
    result = call(
        s,
        "publish_intent",
        {
            "kind": "COLLABORATION",
            "statement": "same legacy intent",
            "visibility": "network",
        },
        "alice",
    )
    rows = s.db.query(
        "SELECT id,status,visibility,kind,canonical_statement FROM intents WHERE user_id=?",
        ("alice",),
    )
    assert result["deduplicated"] is True and result["id"] == old_id
    assert len([r for r in rows if r["status"] == "active"]) == 1
    assert rows[0]["visibility"] == "public" and rows[0]["kind"] == "Collaboration"


def test_concurrent_public_publish_keeps_one_active_canonical():
    with TemporaryDirectory() as directory:
        db_path = Path(directory) / "intent.sqlite"
        seed = Database(f"sqlite:///{db_path}")
        seed._conn.execute(
            "INSERT INTO intents VALUES (?,?,?,?,?,?,?,?)",
            (
                "legacy-public",
                "alice",
                "COLLABORATION",
                "  Concurrent   intent ",
                "active",
                "public",
                "2000-01-01T00:00:00+00:00",
                "",
            ),
        )
        seed._conn.commit()
        args = {
            "kind": "Collaboration",
            "statement": "  Concurrent   intent ",
            "visibility": "public",
        }

        def publish(_):
            service = IntentService(Database(f"sqlite:///{db_path}"))
            return call(service, "publish_intent", args, "alice")

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(publish, range(10)))
        service = IntentService(Database(f"sqlite:///{db_path}"))
        active = service.db.query(
            "SELECT * FROM intents WHERE user_id=? AND visibility IN ('network','public') AND status='active'",
            ("alice",),
        )
        assert (
            len(active) == 1
            and active[0]["id"] == "legacy-public"
            and all(r["canonical_id"] == active[0]["id"] for r in results)
        )
        assert sum(bool(r["deduplicated"]) for r in results) >= 1
