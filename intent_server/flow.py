import json

from .contracts import queries as q
from .db import uid


def flow(db, u, name, a):
    def read(key, *args):
        return db.query(q[key], (u, *args))

    def write(key, *args):
        db.execute(q[key], (u, *args))

    def muted():
        rows = read("muted")
        return json.loads(rows[0]["muted"]) if rows else []

    if name == "discover_opportunities":
        return dict(items=read("discover", a.get("offset", 0)), muted=muted())
    if name in ("evaluate_opportunity", "match_context"):
        if "assessment" in a:
            a = dict(a, assessments=[a["assessment"]] if a["assessment"] else [])
        items = read("rank", json.dumps(a))
        for item in items:
            item["assessment"] = json.loads(item.pop("a"))
        return dict(items=items)
    action = a.get("action")
    if name == "sync_summary":
        if action != "list":
            if not a["confirmed"] or not a.get("ref"):
                raise ValueError("需要授权和来源代号")
            if action == "withdraw":
                write("withdraw", a["ref"])
            elif all(k in a for k in ("kind", "summary", "days")):
                write("sync", json.dumps(a), uid())
            else:
                raise ValueError("需要摘要和期限")
        if action != "list":
            db.execute("DELETE FROM summaries WHERE until_s<=unixepoch()")
        return dict(items=read("summaries"))
    if action not in ("view", "list") and not a["preview"] and not a["confirmed"]:
        raise ValueError("需要明确同意")
    if name == "learn_preferences":
        if action == "replace" and not a.get("muted"):
            raise ValueError("需要反馈")
        if action != "view" and not a["preview"]:
            write(
                "save",
                json.dumps(sorted(set(a["muted"])) if action == "replace" else []),
            )
        return dict(muted=muted())
    if action == "list":
        return dict(preview=a["preview"], items=read("inbox"))
    if a["preview"]:
        return dict(preview=True, items=[])
    if name == "propose_connection":
        write("propose", json.dumps(a), uid())
        rows = read("sent", a["intent_id"])
    else:
        if not a.get("proposal_id"):
            raise ValueError("需要请求编号")
        write(
            "respond",
            a["proposal_id"],
            dict(accept="accepted", decline="declined", ignore="ignored")[action],
        )
        rows = read("received", a["proposal_id"])
    return dict(preview=False, items=rows)
