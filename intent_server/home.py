"""Private home, explicit searches and single-statement changes."""

from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

from .contracts import actions, choice, labels, queries, resource
from .db import uid

HOME = {
    "open_tongloo",
    "preview_note",
    "search_tongloo",
    "manage_listing",
    "remember_opportunity",
}
REVIEW = {
    "upsert_profile",
    "update_profile",
    "add_capability",
    "add_experience",
    "add_project_experience",
    "request_connection",
    "express_interest",
    "respond_connection",
    "accept_connection",
    "set_intent_expiry",
    "update_intent",
    "retract_intent",
}
LEGACY = {
    "create_intent",
    "publish_intent",
    "update_intent",
    "retract_intent",
    "set_intent_expiry",
}
FULL = "已经展示了五条。可以先存草稿，或选一条换掉。"
DUP = "这条已经在展示了，可以直接修改原来的内容。"
STALE = "内容已变，请重新查看再决定。"
CONFIRM = "请先核对内容并确认。"
PRIVATE = {
    "已解决",
    "能力",
    "经历",
    "经验",
    "技能",
    "机会",
    "档案",
    "草稿",
    "capability",
    "experience",
    "skill",
    "opportunity",
    "profile",
    "draft",
    "solved",
}
OFFERS = {
    "服务",
    "商品",
    "供给",
    "提供",
    "出售",
    "转让",
    "offer",
    "supply",
    "service",
    "product",
    "sell",
    "goods",
}


def app_resource():
    return {**resource, "text": Path(__file__).with_name("home.html").read_text()}


def extend_tools(specs):
    def spec(**props):
        return (
            dict(
                type="object",
                properties=props,
                required=["intent_id"],
                additionalProperties=False,
            ),
            False,
        )

    ident = dict(type="string", minLength=1)
    specs.update(
        update_intent=spec(
            intent_id=ident,
            statement=dict(**ident, maxLength=2000),
            kind=dict(**ident, maxLength=80),
            visibility=dict(type="string", enum=["private", "public", "network"]),
        ),
        retract_intent=spec(intent_id=ident),
        set_intent_expiry=spec(intent_id=ident, expires_at=ident),
    )
    specs["set_intent_expiry"][0]["required"].append("expires_at")
    for name in REVIEW | LEGACY:
        schema = specs[name][0]
        schema["properties"]["confirmed"] = dict(
            type="boolean", description="只在本人明确同意后填写"
        )
        if name in ("create_intent", "publish_intent"):
            schema["properties"]["days"] = dict(type="integer", minimum=1, maximum=90)


def native_choice(params, value):
    cap = (
        params.get("_meta", {})
        .get("io.modelcontextprotocol/clientCapabilities", {})
        .get("elicitation")
    )
    if params.get("name") != "open_tongloo" or not params.get("arguments", {}).get(
        "choose"
    ):
        return
    response = params.get("inputResponses", {}).get("next")
    if (
        isinstance(cap, dict)
        and (not cap or isinstance(cap.get("form"), dict))
        and response is None
    ):
        return choice
    if isinstance(response, dict):
        pick = (
            response.get("content", {}).get("direction")
            if response.get("action") == "accept"
            else None
        )
        if pick in labels[1:]:
            value["selected"] = pick
        else:
            value["text"] = "先看看，想继续时再告诉我。"


def normal(v):
    return " ".join(unicodedata.normalize("NFKC", v).lower().split())


def similar(a, b):
    def pairs(s):
        s = re.sub(r"[^\w]", "", normal(s))
        return {s[i : i + 2] for i in range(len(s) - 1)}

    x, y = pairs(a), pairs(b)
    return len(x & y) >= 2 and 2 * len(x & y) >= 0.6 * (len(x) + len(y))


def db_error(exc):
    for key, msg in (
        ("listing_full", FULL),
        ("listing_duplicate", DUP),
        ("listing_stale", STALE),
    ):
        if key in str(exc):
            return ValueError(msg)
    return exc


def change(db, u, a):
    act = a["action"]
    if not a["confirmed"]:
        raise ValueError(CONFIRM)
    if db.one(queries["receipt"], (u, a["request_id"])):
        return "已处理过这次操作。"
    if act in ("save", "publish", "replace") and not all(
        a.get(k) for k in ("kind", "statement")
    ):
        raise ValueError("请先写一句话。")
    if act in ("publish", "replace") and not a.get("days"):
        raise ValueError("请选择展示天数。")
    target = act in ("replace", "withdraw", "complete")
    if target != bool(a.get("target_id")) or (target and "revision" not in a):
        raise ValueError("请选定要更改的那一条。")
    if (a.get("draft_id") and act in ("withdraw", "complete")) or (
        act == "discard" and not a.get("draft_id")
    ):
        raise ValueError(STALE)
    statement = a.get("statement", "").strip()
    if act in ("publish", "replace", "save"):
        for row in db.query(queries["mine"], (u,)):
            if row["id"] in (a.get("target_id"), a.get("draft_id")):
                continue
            if row["area"] != ("offer" if a["kind"] in OFFERS else "need"):
                continue
            if bool(row["shared"]) != (act != "save"):
                continue
            if normal(statement) == normal(row["statement"]):
                return DUP if act != "save" else "草稿里已有这句话。"
            if (
                act != "save"
                and similar(statement, row["statement"])
                and not a.get("keep_separate")
            ):
                raise ValueError("已有相似内容，请先决定修改原条目还是分开展示。")
    db.execute(
        queries["change"],
        (
            u,
            a["request_id"],
            uid(),
            act,
            a.get("kind"),
            statement,
            normal(statement),
            a.get("days"),
            a.get("target_id"),
            a.get("revision"),
            a.get("draft_id"),
            a.get("draft_revision"),
        ),
    )
    return dict(
        save="草稿已保存，只有你能看到。",
        publish="已开始展示。",
        replace="已换好，原来的内容已停止展示。",
        complete="已完成并停止展示。",
        withdraw="已撤回。",
        discard="已忽略草稿。",
    )[act]


def home(db, u, number, name, a):
    def read(key, *args):
        return db.query(queries[key], (u, *args))

    if name == "remember_opportunity":
        if not a["confirmed"]:
            raise ValueError(CONFIRM)
        with db._conn:
            return dict(fresh=bool(read("quiet", a["intent_id"])))
    status = change(db, u, a) if name == "manage_listing" else ""
    rows = read("mine")
    visible = [r for r in rows if r["shared"] and r["area"] != "personal"]
    drafts = [r for r in rows if not r["shared"]]
    used = len(visible)
    profile = read("personal")
    inbox = read("inbox")
    for item in inbox:
        item["statement"] = next(
            (r["statement"] for r in visible if r["id"] == item["source"]), ""
        )
    sections = [
        dict(id=k, title=l, items=[r for r in rows if r["area"] == k])
        for k, l in zip(("personal", "need", "offer", "people"), labels)
    ]
    sections[0].update(
        profile=profile[0] if profile else {},
        skills=read("skills"),
        history=read("history"),
    )
    sections[3]["invitations"] = inbox
    action, label = (
        ("inbox", "看看收到的邀请")
        if inbox
        else ("draft", "看看私密草稿")
        if drafts
        else ("search", "找一找能互相帮忙的人")
        if used
        else ("write", "用一句话说说你需要什么")
    )
    msg = f"我的同路 · {number}，已展示 {used}/5 条，还可展示 {max(0, 5 - used)} 条。"
    msg += "".join(
        f"\n{s['title']} · 展示 {sum(r['shared'] for r in s['items'])} 条，草稿 {sum(1 - r['shared'] for r in s['items'])} 条。"
        for s in sections[1:3]
    )
    msg += f"\n值得认识 · {len(inbox)} 条邀请。"
    result = dict(
        version=1,
        public_user_id=number,
        sections=sections,
        quota=dict(used=used, remaining=max(0, 5 - used), limit=5),
        actions=actions,
    )
    if name == "search_tongloo":
        terms = normal(a["query"]).split()
        if not terms:
            raise ValueError("请输入关键词。")
        items = read("lookup", json.dumps(terms), a.get("area", "any"))
        for r in items:
            r["reason"] = (
                ("对方能提供" if r["area"] == "offer" else "对方在找")
                + "，内容提到了「"
                + "、".join(terms)
                + "」。"
            )
        sections[3].update(items=items, searched=True)
        msg = (
            "\n".join(x["statement"] + " · " + x["reason"] for x in items)
            or "暂时没找到合适的人。可以缩短关键词，过些时候再找。"
        )
        action, label = (
            ("people", "查看合适的内容") if items else ("search", "换个关键词")
        )
    if name == "preview_note":
        stmt = a["statement"].strip()
        matches = [
            r
            for r in visible
            if r["area"] == ("need" if a["kind"] == "需求" else "offer")
        ]
        exact = next(
            (r for r in matches if normal(r["statement"]) == normal(stmt)), None
        )
        near = next((r for r in matches if similar(stmt, r["statement"])), None)
        suggestion = near or (visible[0] if used >= 5 else None)
        reason = (
            "内容相近，可以修改原来的那条。"
            if near
            else "这条最早到期。"
            if suggestion and suggestion["until_s"]
            else "这条展示得最久。"
        )
        preview = dict(
            kind=a["kind"],
            statement=stmt,
            days=a.get("days", 7),
            request_id=uid(),
            duplicate=bool(exact),
            similar=bool(near),
            suggestion=dict(id=suggestion["id"], reason=reason) if suggestion else None,
        )
        result["preview"] = preview
        msg = f"仅你可见 · {stmt}。还没保存或展示。"
        if exact:
            msg += DUP
        elif suggestion:
            msg += (
                ("已满五条。" if used >= 5 else "")
                + f"可考虑修改「{suggestion['statement']}」。"
                + reason
            )
        action, label = "review", "查看、修改或忽略"
    result.update(
        next=dict(action=action, label=label),
        text=(status + "\n" if status else "") + msg + "\n" + label + "。",
    )
    return result


def legacy(db, u, name, a):
    if name == "retract_intent":
        if not db.execute(
            "UPDATE intents SET status='retracted' WHERE user_id=? AND id=?",
            (u, a["intent_id"]),
        ):
            raise ValueError(STALE)
        return dict(intent_id=a["intent_id"], status="retracted")
    if name == "set_intent_expiry":
        try:
            dt = datetime.fromisoformat(a["expires_at"].replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("请选择有效的时间。") from None
        if not dt.tzinfo or not db.execute(
            queries["expiry"], (u, a["intent_id"], int(dt.timestamp()))
        ):
            raise ValueError(STALE)
        return dict(intent_id=a["intent_id"], expires_at=a["expires_at"])
    old = {}
    if name == "update_intent":
        old = db.one(
            "SELECT * FROM intents WHERE user_id=? AND id=?", (u, a["intent_id"])
        )
        if not old:
            raise ValueError(STALE)
    k = normal(a.get("kind", old.get("kind", "")))
    st = a.get("statement", old.get("statement", "")).strip()
    if not k or not st:
        raise ValueError("请写清类别和内容。")
    vis = a.get("visibility", old.get("visibility", "private"))
    if vis != "private":
        if k in PRIVATE:
            raise ValueError("请先把愿意提供的帮助写成一条服务或商品。")
        if not a.get("confirmed"):
            raise ValueError(CONFIRM)
        vis = "network"

    def find():
        for x in db.query(queries["duplicate"], (u,)):
            if (normal(x["kind"]) in OFFERS) == (k in OFFERS) and normal(
                x["statement"]
            ) == normal(st):
                return x["id"]

    def result(i, duplicate=False):
        row = db.one("SELECT * FROM intents WHERE id=? AND user_id=?", (i, u))
        if not row:
            raise ValueError(DUP)
        return dict(**row, deduplicated=duplicate, canonical_id=i, merged_intent_ids=[])

    if (
        vis == "network"
        and not find()
        and any(
            normal(row["statement"]) != normal(st)
            and row["id"] != old.get("id")
            and similar(st, row["statement"])
            and (normal(row["kind"]) in OFFERS) == (k in OFFERS)
            for row in db.query(queries["duplicate"], (u,))
        )
    ):
        raise ValueError("有相似内容，请打开同路首页，选择修改原条目或分开展示。")
    if old:
        db.execute(
            "UPDATE intents SET statement=?,kind=?,canonical_statement=?,visibility=? WHERE user_id=? AND id=?",
            (st, k, normal(st), vis, u, a["intent_id"]),
        )
        return result(a["intent_id"])
    key = "legacy-" + (a.get("idempotency_key") or uid())
    receipt = db.one(queries["receipt"], (u, key))
    if receipt:
        return result(receipt["item"])
    if vis == "network" and (same := find()):
        return result(same, True)
    try:
        db.execute(
            queries["change"],
            (
                u,
                key,
                uid(),
                "save" if vis == "private" else "publish",
                k,
                st,
                normal(st),
                a.get("days", 30),
                None,
                None,
                None,
                None,
            ),
        )
    except sqlite3.IntegrityError as exc:
        db._conn.rollback()
        if "listing_duplicate" in str(exc) and (same := find()):
            return result(same, True)
        raise
    return result(db.one(queries["receipt"], (u, key))["item"])
