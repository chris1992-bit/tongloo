"""Offline synthetic two-party example. No network, model, or persistent storage."""

from .db import Database
from .host import on_event
from .server import IntentService


def run():
    service = IntentService(Database("sqlite:///:memory:"))

    def request(name, args):
        return service.call(name, args, "reader")

    def provider(name, args):
        return service.call(name, args, "helper")

    source = dict(
        action="save",
        ref="example01",
        days=7,
        confirmed=True,
        kind="已解决",
        summary="多渠道订单归一化与对账",
    )
    provider("sync_summary", source)

    # Deterministic fixture for a single candidate. Replace with the authorized
    # host model in an integration. Never treat this score as a real estimate.
    def simulated_model(prompt, text, page):
        return {
            "assessments": [
                dict(
                    intent_id=row["id"],
                    relation="互助",
                    quality=90,
                    evidence=row["statement"],
                    reason="可交流交易数据合并方法",
                    compatible=True,
                    minutes=None,
                    cost_fen=None,
                    reward_fen=None,
                    unknowns=["意愿", "可用时间"],
                )
                for row in page["items"]
            ]
        }

    event = dict(text="怎么把不同配送平台的交易明细接到同一张表？", authorized=True)
    matches = on_event(event, request, simulated_model)
    print("合成匹配", len(matches), matches[0]["assessment"]["reason"])
    consent = dict(confirmed=True, preview=False)
    proposal = request(
        "propose_connection",
        dict(intent_id=matches[0]["id"], relation="互助", **consent),
    )["items"][0]
    reply = provider(
        "respond_opportunity",
        dict(proposal_id=proposal["id"], action="decline", **consent),
    )
    print(
        "对方选择",
        reply["items"][0]["state"],
        "连接数",
        len(request("list_connections", {})["items"]),
    )
    print("再次发现", len(on_event(event, request, simulated_model)))


if __name__ == "__main__":
    run()
