from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import sqlite3

from jsonschema import validate
import pytest

from intent_server.contracts import tools, resource
from intent_server.db import Database, uid
from intent_server.server import IntentService, handle_rpc


@pytest.fixture
def svc():
    return IntentService(Database("sqlite:///:memory:"))


def home(s, user="123"):
    result = s.call("open_tongloo", {}, user)
    validate(result, tools["open_tongloo"]["outputSchema"])
    return result


def listings(s, user="123"):
    return [
        r
        for part in home(s, user)["sections"][1:3]
        for r in part["items"]
        if r["shared"]
    ]


def post(text, kind="需求", **kwargs):
    return (
        dict(
            action="publish",
            request_id=uid(),
            confirmed=True,
            statement=text,
            kind=kind,
            days=7,
        )
        | kwargs
    )


def submit(s, a, user="123"):
    return s.call("manage_listing", a, user)


def search(s, q, user="viewer"):
    return s.call("search_tongloo", dict(query=q), user)["sections"][3]["items"]


def test_home_app_and_explicit_choices(svc):
    h = home(svc)
    assert h["public_user_id"] == "000000001" and h["quota"] == dict(
        used=0, limit=5, remaining=5
    )
    assert [p["title"] for p in h["sections"]] == [
        "我的同路",
        "我在寻找",
        "我能提供",
        "值得认识",
    ]
    assert tools["open_tongloo"]["_meta"]["ui"]["resourceUri"] == resource["uri"]

    def rpc(m, **p):
        return handle_rpc(svc, dict(id=1, method=m, params=p), "123")["result"]

    assert (
        "ui/initialize"
        in rpc("resources/read", uri=resource["uri"])["contents"][0]["text"]
    )
    p = dict(name="open_tongloo", arguments={"choose": True})
    assert "inputRequests" not in rpc("tools/call", **p)
    meta = {"io.modelcontextprotocol/clientCapabilities": {"elicitation": {"url": {}}}}
    assert "inputRequests" not in rpc("tools/call", **p, _meta=meta)
    meta["io.modelcontextprotocol/clientCapabilities"]["elicitation"]["form"] = {}
    assert rpc("tools/call", **p, _meta=meta)["resultType"] == "input_required"
    assert (
        rpc(
            "tools/call", **p, _meta=meta, inputResponses={"next": {"action": "cancel"}}
        )["structuredContent"]["quota"]
        == h["quota"]
    )
    before = svc.db._conn.total_changes
    assert h == home(svc)
    assert svc.call("preview_note", dict(kind="服务", statement="装帧"), "123")[
        "preview"
    ]
    assert svc.db._conn.total_changes == before
    with pytest.raises(ValueError):
        svc.call("update_profile", {"display_name": "私密"}, "123")
    with pytest.raises(ValueError):
        svc.call(
            "publish_intent",
            dict(kind="商品", statement="纸", visibility="public"),
            "123",
        )
    svc.call("update_profile", {"display_name": "私密", "confirmed": True}, "123")
    svc.call("add_capability", dict(name="烘焙", confirmed=True), "123")
    svc.call("add_project_experience", dict(title="烘焙师", confirmed=True), "123")
    personal = home(svc)["sections"][0]
    assert (
        personal["skills"]
        and personal["history"]
        and not home(svc, "viewer")["sections"][0]["profile"]
    )
    assert not search(svc, "烘焙")


def test_zero_public_search_privacy_and_mutual_consent(svc):
    for k in ("能力", "已解决"):
        svc.call(
            "sync_summary",
            dict(
                kind=k,
                summary="擅长修理钢琴",
                ref=uid(),
                confirmed=True,
                days=2,
                action="save",
            ),
            "123",
        )
    draft = post("修钢琴", kind="服务", action="save")
    submit(svc, draft)
    assert (
        not listings(svc)
        and not search(svc, "钢琴")
        and not svc.call("discover_opportunities", {}, "viewer")["items"]
    )
    submit(svc, post("提供钢琴修理", kind="服务"))
    row = search(svc, "钢琴")[0]
    assert row["reason"] and not search(svc, "钢琴", "123") and not search(svc, "园艺")
    assert not listings(svc, "viewer") and not svc.db.query("SELECT * FROM connections")
    assert "user_id" not in row and "public_user_id" not in row
    svc.db.execute(
        "INSERT INTO user_settings(user_id,blocked_users) VALUES('123','[\"blocked\"]')"
    )
    assert not search(svc, "钢琴", "blocked")
    args = dict(intent_id=row["id"], confirmed=True)
    for fresh in [True, False]:
        assert svc.call("remember_opportunity", args, "viewer")["fresh"] == fresh
    assert not search(svc, "钢琴")
    args.update(preview=False, relation="供需")
    proposal = svc.call("propose_connection", args, "viewer")["items"][0]
    assert not svc.db.query("SELECT * FROM connections")
    reply = dict(
        action="accept", proposal_id=proposal["id"], preview=False, confirmed=True
    )
    assert not svc.call("respond_opportunity", reply, "other")["items"]
    svc.call("respond_opportunity", reply, "123")
    assert len(svc.call("list_connections", {}, "viewer")["items"]) == 1


def test_five_all_paths_atomicity_and_restore(svc):
    call = lambda n, **a: svc.call(n, a, "123")
    first = post("寻求花艺指导")
    submit(svc, first)
    submit(svc, first)
    submit(svc, post("寻求花艺指导"))
    close = post("寻求花艺指导周末")
    assert call("preview_note", statement=close["statement"], kind="需求")["preview"][
        "similar"
    ]
    with pytest.raises(ValueError, match="相似"):
        submit(svc, close)
    submit(svc, post("护理古书", "服务"))
    call(
        "sync_summary",
        action="save",
        kind="供给",
        summary="手工皮具护理",
        days=1,
        confirmed=True,
        ref="sourceref",
    )
    orig = call(
        "publish_intent",
        kind="商品",
        statement="旧书架",
        visibility="public",
        confirmed=True,
    )
    svc.db.execute(
        "INSERT INTO intents VALUES(?,?,?,?,?,?,?,?)",
        ("27", "123", "other", "花盆", "active", "public", "2020", ""),
    )
    assert home(svc)["quota"]["used"] == 5
    sixth = post("卷尺", "商品")
    with pytest.raises(ValueError, match="五条"):
        submit(svc, sixth)
    with pytest.raises(ValueError, match="五条"):
        call(
            "create_intent",
            kind="求购",
            statement="雨衣",
            visibility="network",
            confirmed=True,
        )
    with pytest.raises(ValueError, match="五条"):
        call(
            "sync_summary",
            action="save",
            kind="需求",
            summary="小区志愿服务",
            days=1,
            confirmed=True,
            ref="different",
        )
    private = call("create_intent", kind="服务", statement="洗衣")
    with pytest.raises(ValueError, match="五条"):
        call(
            "update_intent",
            intent_id=private["id"],
            visibility="public",
            confirmed=True,
        )
    assert not search(svc, "洗衣")
    pr = call("preview_note", kind="商品", statement="卷尺")["preview"]
    assert pr["suggestion"]["reason"]
    submit(svc, dict(sixth, action="save", request_id=uid()))
    draft = next(
        r
        for r in home(svc)["sections"][2]["items"]
        if not r["shared"] and r["kind"] == "商品"
    )
    original = listings(svc)
    chosen = next(r for r in original if r["origin"] == "summary")
    rep = dict(
        sixth,
        action="replace",
        target_id=chosen["id"],
        revision=chosen["revision"],
        draft_id=draft["id"],
        draft_revision=draft["revision"],
    )
    for kwargs in [dict(confirmed=False), dict(revision=999)]:
        with pytest.raises(ValueError):
            submit(svc, rep | kwargs)
    with pytest.raises(ValueError):
        submit(svc, rep, "other")
    svc.db.execute(
        "CREATE TRIGGER fault BEFORE INSERT ON intents BEGIN SELECT RAISE(ABORT,'fault'); END"
    )
    with pytest.raises(sqlite3.IntegrityError):
        submit(svc, rep)
    assert original == listings(svc)
    svc.db.execute("DROP TRIGGER fault")
    submit(svc, rep)
    submit(svc, rep)
    assert chosen not in listings(svc) and len(listings(svc)) == 5

    def expire(delta):
        call(
            "set_intent_expiry",
            intent_id=orig["id"],
            expires_at=(datetime.now(timezone.utc) + timedelta(days=delta)).isoformat(),
            confirmed=True,
        )

    expire(-1)
    assert len(listings(svc)) == 4 and not search(svc, "旧书架")
    submit(svc, post("找装订工具"))
    with pytest.raises(ValueError, match="五条"):
        expire(1)
    with pytest.raises(sqlite3.IntegrityError), svc.db._conn:
        svc.db.execute("DELETE FROM validity WHERE intent_id=?", (orig["id"],))
    with pytest.raises(sqlite3.IntegrityError), svc.db._conn:
        svc.db.execute(
            "UPDATE summaries SET until_s=unixepoch()+500 WHERE id=?", (chosen["id"],)
        )
    call("retract_intent", intent_id="27", confirmed=True)
    expire(1)
    assert len(listings(svc)) == 5
    x = listings(svc)[0]
    submit(
        svc,
        dict(
            action="complete",
            request_id=uid(),
            confirmed=True,
            target_id=x["id"],
            revision=x["revision"],
        ),
    )
    assert len(listings(svc)) == 4
    with pytest.raises(sqlite3.IntegrityError), svc.db._conn:
        svc.db.execute(
            "UPDATE intents SET status='active' WHERE id IN (?,?)", (x["id"], "27")
        )


def test_last_slot_concurrency(tmp_path):
    url = "sqlite:///" + str(tmp_path / "network.db")
    s = IntentService(Database(url))
    for v in ("果树", "摩托", "收银", "希望小学"):
        submit(s, post(v))

    def run(task):
        try:
            submit(IntentService(Database(url)), post(task))
        except ValueError as exc:
            assert "五条" in str(exc)
            return 0
        return 1

    with ThreadPoolExecutor(5) as pool:
        assert sum(pool.map(run, ["猫", "狗", "兔", "风", "雨"])) == 1
    assert len(listings(s)) == 5
