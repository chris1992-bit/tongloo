"""Attach on_event to an authorized host event bus. Only the host sees the event."""

from .contracts import prompt


def on_event(event, call, infer):
    if event.get("authorized") is not True:
        return []
    limits = dict(max_minutes=10000000, max_cost_fen=10000000, min_reward_fen=0)
    ranked = []
    offset = 0
    while True:
        page = call("discover_opportunities", {"offset": offset})
        # infer runs inside the authorized host, never on the shared MCP server.
        result = infer(prompt, event["text"], page)
        bounds = {k: result.get(k, v) for k, v in limits.items()}
        ids = {x["id"] for x in page["items"]}
        assessments = [x for x in result["assessments"] if x["intent_id"] in ids]
        hits = call("match_context", dict(**bounds, assessments=assessments))["items"]
        ranked.extend((x, bounds) for x in hits)
        offset += len(page["items"])
        if len(page["items"]) < 50:
            break
    for hit, bounds in sorted(ranked, key=lambda pair: -pair[0]["score"]):
        verified = call(
            "evaluate_opportunity", dict(**bounds, assessment=hit["assessment"])
        )["items"]
        if (
            verified
            and call(
                "remember_opportunity",
                dict(intent_id=verified[0]["id"], confirmed=True),
            )["fresh"]
        ):
            return verified
    return []
