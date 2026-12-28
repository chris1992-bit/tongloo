from __future__ import annotations

import argparse
import json
import os
import re
import unicodedata

from jsonschema import ValidationError, validate
from starlette.requests import Request

from .contracts import descriptions, prompt, public, queries, tools
from .db import Database, now, uid
from .flow import flow

NAME = "intent-information-network"
TITLE = "tongloo同路"
VERSION = "0.5.1"


def require_text(v, name, maxlen=2000):
    if not isinstance(v, str) or not v.strip() or len(v) > maxlen:
        raise ValueError(f"{name} must be non-empty and <= {maxlen} chars")
    return v.strip()


def page(args):
    try:
        limit = min(max(int(args.get("limit", 20)), 1), 100)
        offset = max(int(args.get("offset", 0)), 0)
    except Exception:
        raise ValueError("limit and offset must be integers")
    return limit, offset


class IntentService:
    def __init__(self, db=None):
        self.db = db or Database()

    def tools(self):
        common_page = {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                "offset": {"type": "integer", "minimum": 0},
            },
            "additionalProperties": False,
        }
        specs = {
            "ensure_user": (
                {"type": "object", "properties": {}, "additionalProperties": False},
                False,
            ),
            "register_user": (
                {"type": "object", "properties": {}, "additionalProperties": False},
                False,
            ),
            "get_profile": (
                {"type": "object", "properties": {}, "additionalProperties": False},
                True,
            ),
            "upsert_profile": (
                {
                    "type": "object",
                    "properties": {
                        "display_name": {"type": "string", "maxLength": 120},
                        "bio": {"type": "string", "maxLength": 2000},
                        "location": {"type": "string", "maxLength": 200},
                        "availability": {"type": "string", "maxLength": 200},
                    },
                    "required": ["display_name"],
                    "additionalProperties": False,
                },
                False,
            ),
            "update_profile": (
                {
                    "type": "object",
                    "properties": {
                        "display_name": {"type": "string", "maxLength": 120},
                        "bio": {"type": "string", "maxLength": 2000},
                        "location": {"type": "string", "maxLength": 200},
                        "availability": {"type": "string", "maxLength": 200},
                    },
                    "required": ["display_name"],
                    "additionalProperties": False,
                },
                False,
            ),
            "list_capabilities": (common_page, True),
            "list_experiences": (common_page, True),
            "add_capability": (
                {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "maxLength": 120},
                        "level": {"type": "string", "maxLength": 40},
                        "evidence": {"type": "string", "maxLength": 1000},
                        "idempotency_key": {"type": "string", "maxLength": 128},
                    },
                    "required": ["name"],
                    "additionalProperties": False,
                },
                False,
            ),
            "add_experience": (
                {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "maxLength": 200},
                        "organization": {"type": "string", "maxLength": 200},
                        "description": {"type": "string", "maxLength": 3000},
                        "started_at": {"type": "string"},
                        "ended_at": {"type": "string"},
                        "idempotency_key": {"type": "string", "maxLength": 128},
                    },
                    "required": ["title"],
                    "additionalProperties": False,
                },
                False,
            ),
            "add_project_experience": (
                {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "maxLength": 200},
                        "organization": {"type": "string", "maxLength": 200},
                        "description": {"type": "string", "maxLength": 3000},
                        "started_at": {"type": "string"},
                        "ended_at": {"type": "string"},
                        "idempotency_key": {"type": "string", "maxLength": 128},
                    },
                    "required": ["title"],
                    "additionalProperties": False,
                },
                False,
            ),
            "create_intent": (
                {
                    "type": "object",
                    "properties": {
                        "kind": {"type": "string", "maxLength": 80},
                        "statement": {"type": "string", "maxLength": 2000},
                        "visibility": {
                            "type": "string",
                            "enum": ["private", "network", "public"],
                            "description": "public is a deprecated alias for network",
                        },
                        "idempotency_key": {"type": "string", "maxLength": 128},
                    },
                    "required": ["kind", "statement"],
                    "additionalProperties": False,
                },
                False,
            ),
            "publish_intent": (
                {
                    "type": "object",
                    "properties": {
                        "kind": {"type": "string", "maxLength": 80},
                        "statement": {"type": "string", "maxLength": 2000},
                        "visibility": {
                            "type": "string",
                            "enum": ["private", "network", "public"],
                            "description": "public is a deprecated alias for network",
                        },
                        "idempotency_key": {"type": "string", "maxLength": 128},
                    },
                    "required": ["kind", "statement"],
                    "additionalProperties": False,
                },
                False,
            ),
            "list_intents": (
                {"type": "object", "properties": {}, "additionalProperties": False},
                True,
            ),
            "match_intents": (
                {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "maxLength": 500},
                        "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
                True,
            ),
            "find_matches": (
                {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "maxLength": 500},
                        "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
                True,
            ),
            "request_connection": (
                {
                    "type": "object",
                    "properties": {
                        "target_user_id": {"type": "string", "maxLength": 120},
                        "purpose": {"type": "string", "maxLength": 1000},
                        "intent_id": {"type": "string"},
                        "idempotency_key": {"type": "string", "maxLength": 128},
                    },
                    "required": ["target_user_id", "purpose"],
                    "additionalProperties": False,
                },
                False,
            ),
            "express_interest": (
                {
                    "type": "object",
                    "properties": {
                        "target_user_id": {"type": "string", "maxLength": 120},
                        "purpose": {"type": "string", "maxLength": 1000},
                        "intent_id": {"type": "string"},
                        "idempotency_key": {"type": "string", "maxLength": 128},
                    },
                    "required": ["target_user_id", "purpose"],
                    "additionalProperties": False,
                },
                False,
            ),
            "respond_connection": (
                {
                    "type": "object",
                    "properties": {
                        "connection_id": {"type": "string"},
                        "decision": {"type": "string", "enum": ["accept", "decline"]},
                    },
                    "required": ["connection_id", "decision"],
                    "additionalProperties": False,
                },
                False,
            ),
            "accept_connection": (
                {
                    "type": "object",
                    "properties": {"connection_id": {"type": "string"}},
                    "required": ["connection_id"],
                    "additionalProperties": False,
                },
                False,
            ),
            "report_outcome": (
                {
                    "type": "object",
                    "properties": {
                        "connection_id": {"type": "string"},
                        "summary": {"type": "string", "maxLength": 2000},
                        "status": {"type": "string", "maxLength": 40},
                        "metric": {"type": "string", "maxLength": 200},
                    },
                    "required": ["summary"],
                    "additionalProperties": False,
                },
                False,
            ),
            "record_outcome": (
                {
                    "type": "object",
                    "properties": {
                        "connection_id": {"type": "string"},
                        "summary": {"type": "string", "maxLength": 2000},
                        "status": {"type": "string", "maxLength": 40},
                        "metric": {"type": "string", "maxLength": 200},
                    },
                    "required": ["summary"],
                    "additionalProperties": False,
                },
                False,
            ),
            "list_connections": (
                {"type": "object", "properties": {}, "additionalProperties": False},
                True,
            ),
            "list_outcomes": (
                {"type": "object", "properties": {}, "additionalProperties": False},
                True,
            ),
            "export_my_data": (
                {"type": "object", "properties": {}, "additionalProperties": False},
                True,
            ),
        }
        out = []
        for n, (schema, readonly) in specs.items():
            schema = dict(schema)
            schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
            out.append(
                {
                    "name": n,
                    "description": n.replace("_", " "),
                    "inputSchema": schema,
                    "annotations": {
                        "readOnlyHint": readonly,
                        "destructiveHint": False,
                        "idempotentHint": readonly
                        or n
                        in (
                            "upsert_profile",
                            "update_profile",
                            "respond_connection",
                            "accept_connection",
                        ),
                        "openWorldHint": False,
                    },
                }
            )
        for t in out:
            props = t["inputSchema"]["properties"]
            if "target_user_id" in props:
                props["target_user_id"] = public
            t["description"] = descriptions.get(t["name"], "仅操作本人获授权的数据")
        return list(tools.values()) + [t for t in out if t["name"] not in tools]

    def call(self, name, a, user):
        if not user:
            raise PermissionError("Authentication required")
        spec = next((t for t in self.tools() if t["name"] == name), None)
        if not spec:
            raise ValueError("unknown tool")
        try:
            validate(a, spec["inputSchema"])
        except ValidationError:
            raise ValueError("参数不符合要求") from None
        with self.db.lock:
            self.db.ensure_user(user)
            if name in tools and name not in (
                "ensure_user",
                "register_user",
                "get_profile",
            ):
                return flow(self.db, user, name, a)
            result = self._dispatch(name, a, user)
            return (
                self._public_row(result)
                if "user_id" in result or "requester_id" in result
                else result
            )

    def _dispatch(self, name, a, user):
        fn = getattr(self, "_" + name, None)
        if not fn:
            aliases = {
                "update_profile": "upsert_profile",
                "add_project_experience": "add_experience",
                "publish_intent": "create_intent",
                "find_matches": "match_intents",
                "express_interest": "request_connection",
                "accept_connection": "respond_connection",
                "record_outcome": "report_outcome",
            }
            fn = getattr(self, "_" + aliases.get(name, ""), None)
        if not fn:
            raise ValueError("Unknown tool")
        a = a or {}
        known = next(
            (x["inputSchema"] for x in self.tools() if x["name"] == name), {}
        ).get("properties", {})
        unknown = set(a) - set(known)
        if unknown:
            raise ValueError("Unknown fields: " + ", ".join(sorted(unknown)))
        result = fn(a, user)
        return result

    def _idem(self, tool, a, u):
        k = a.get("idempotency_key")
        if not k:
            return None
        row = self.db.one(
            "SELECT response FROM idempotency_keys WHERE user_id=? AND tool=? AND idem_key=?",
            (u, tool, k),
        )
        return json.loads(row["response"]) if row else None

    def _save_idem(self, tool, a, u, result):
        k = a.get("idempotency_key")
        if k:
            self.db.execute(
                "INSERT OR IGNORE INTO idempotency_keys VALUES (?,?,?,?,?)",
                (u, tool, k, json.dumps(result, ensure_ascii=False), now()),
            )
        return result

    @staticmethod
    def _intent_key(kind, statement):
        def normalize(value):
            return " ".join(
                unicodedata.normalize("NFKC", str(value or "")).casefold().split()
            )

        return normalize(kind), normalize(statement)

    def _dedupe_public_intents(self, u):
        """Keep the oldest active public intent for each normalized user-owned key."""
        rows = self.db.query(
            "SELECT * FROM intents WHERE user_id=? AND status='active' AND visibility IN ('network','public') ORDER BY created_at ASC, id ASC",
            (u,),
        )
        groups = {}
        for row in rows:
            groups.setdefault(
                self._intent_key(row["kind"], row["statement"]), []
            ).append(row)
        canonical = {}
        for key, group in groups.items():
            keep = group[0]
            merged = []
            kind, statement = self._intent_key(keep["kind"], keep["statement"])
            for duplicate in group[1:]:
                self.db.execute(
                    "UPDATE intents SET status='retracted' WHERE id=? AND user_id=? AND status='active'",
                    (duplicate["id"], u),
                )
                self.db.audit(
                    u,
                    "deduplicate",
                    "intent",
                    duplicate["id"],
                    {"canonical_id": keep["id"], "reason": "duplicate_public_intent"},
                )
                merged.append(duplicate["id"])
            self.db.execute(
                "UPDATE intents SET kind=?,canonical_statement=?,visibility='network' WHERE id=? AND user_id=? AND status='active'",
                (kind, statement, keep["id"], u),
            )
            canonical[(kind, statement)] = {
                "id": keep["id"],
                "merged_intent_ids": merged,
            }
        return canonical

    def _public_row(self, row):
        if not row:
            return row
        out = dict(row)
        if "user_id" in out:
            out["public_user_id"] = self.db.public_user_id(out.pop("user_id"))
        for key in ("requester_id", "target_user_id", "recipient_id", "sender_id"):
            if key in out and out[key]:
                out[key] = self.db.public_user_id(out[key])
        return out

    def _get_profile(self, a, u):
        row = self.db.one("SELECT * FROM profiles WHERE user_id=?", (u,))
        if not row:
            return {
                "public_user_id": self.db.public_user_id(u),
                "display_name": "",
                "bio": "",
                "location": "",
                "availability": "",
            }
        return self._public_row(row)

    def _ensure_user(self, a, u):
        return {"public_user_id": self.db.ensure_user(u), "registered": True}

    _register_user = _ensure_user

    def _upsert_profile(self, a, u):
        n = require_text(a.get("display_name"), "display_name", 120)
        vals = (
            a.get("bio", "")[:2000],
            a.get("location", "")[:200],
            a.get("availability", "")[:200],
        )
        self.db.execute(
            "INSERT INTO profiles VALUES (?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET display_name=excluded.display_name,bio=excluded.bio,location=excluded.location,availability=excluded.availability",
            (uid(), u, n, *vals, now()),
        )
        pid = self.db.one("SELECT id FROM profiles WHERE user_id=?", (u,))["id"]
        self.db.audit(u, "upsert", "profile", pid)
        return self._get_profile(a, u)

    def _list_capabilities(self, a, u):
        l, o = page(a)
        return {
            "items": [
                self._public_row(x)
                for x in self.db.query(
                    "SELECT * FROM capabilities WHERE user_id=? ORDER BY name LIMIT ? OFFSET ?",
                    (u, l, o),
                )
            ],
            "limit": l,
            "offset": o,
        }

    def _add_capability(self, a, u):
        if (x := self._idem("add_capability", a, u)) is not None:
            return x
        n = require_text(a.get("name"), "name", 120)
        level = require_text(a.get("level", "intermediate"), "level", 40)
        old = self.db.one(
            "SELECT * FROM capabilities WHERE user_id=? AND name=?", (u, n)
        )
        if old:
            return old
        eid = uid()
        self.db.execute(
            "INSERT INTO capabilities VALUES (?,?,?,?,?)",
            (eid, u, n, level, a.get("evidence", "")[:1000]),
        )
        self.db.audit(u, "create", "capability", eid)
        return self._save_idem(
            "add_capability",
            a,
            u,
            self.db.one("SELECT * FROM capabilities WHERE id=?", (eid,)),
        )

    def _add_experience(self, a, u):
        t = require_text(a.get("title"), "title", 200)
        eid = uid()
        self.db.execute(
            "INSERT INTO experiences VALUES (?,?,?,?,?,?,?)",
            (
                eid,
                u,
                t,
                a.get("organization", "")[:200],
                a.get("description", "")[:3000],
                a.get("started_at"),
                a.get("ended_at"),
            ),
        )
        self.db.audit(u, "create", "experience", eid)
        return self.db.one("SELECT * FROM experiences WHERE id=?", (eid,))

    def _list_experiences(self, a, u):
        l, o = page(a)
        return {
            "items": [
                self._public_row(x)
                for x in self.db.query(
                    "SELECT * FROM experiences WHERE user_id=? ORDER BY started_at DESC LIMIT ? OFFSET ?",
                    (u, l, o),
                )
            ],
            "limit": l,
            "offset": o,
        }

    def _create_intent(self, a, u):
        k = require_text(a.get("kind"), "kind", 80)
        st = require_text(a.get("statement"), "statement", 2000)
        vis = a.get("visibility", "private")
        k = " ".join(unicodedata.normalize("NFKC", k).casefold().split())
        if vis == "public":
            vis = "network"
        if vis not in ("private", "network"):
            raise ValueError("visibility must be private or network")
        if (x := self._idem("create_intent", a, u)) is not None:
            return x
        if vis == "network":
            groups = self._dedupe_public_intents(u)
            key = self._intent_key(k, st)
            if key in groups:
                existing = self.db.one(
                    "SELECT * FROM intents WHERE id=?", (groups[key]["id"],)
                )
                return self._save_idem(
                    "create_intent",
                    a,
                    u,
                    {
                        **existing,
                        "confirmation_required": True,
                        "deduplicated": True,
                        "canonical_id": existing["id"],
                        "merged_intent_ids": groups[key]["merged_intent_ids"],
                    },
                )
        canonical = " ".join(unicodedata.normalize("NFKC", st).casefold().split())
        i = uid()
        try:
            self.db.execute(
                "INSERT INTO intents VALUES (?,?,?,?,?,?,?,?)",
                (i, u, k, st, "active", vis, now(), canonical),
            )
        except Exception as exc:
            if vis != "network" or "unique" not in str(exc).lower():
                raise
            existing = self.db.one(
                "SELECT * FROM intents WHERE user_id=? AND kind=? AND canonical_statement=? AND visibility='network' AND status='active'",
                (u, k, canonical),
            )
            if not existing:
                groups = self._dedupe_public_intents(u)
                match = groups.get((k, canonical))
                if match:
                    existing = self.db.one(
                        "SELECT * FROM intents WHERE id=?", (match["id"],)
                    )
            if not existing:
                raise
            return self._save_idem(
                "create_intent",
                a,
                u,
                {
                    **existing,
                    "confirmation_required": True,
                    "deduplicated": True,
                    "canonical_id": existing["id"],
                    "merged_intent_ids": [],
                },
            )
        self.db.audit(u, "create", "intent", i, {"visibility": vis})
        return self._save_idem(
            "create_intent",
            a,
            u,
            {
                **self.db.one("SELECT * FROM intents WHERE id=?", (i,)),
                "deduplicated": False,
                "canonical_id": i,
                "merged_intent_ids": [],
            },
        )

    def _export_my_data(self, a, u):
        tables = {
            "profiles": ("user_id=?", (u,)),
            "capabilities": ("user_id=?", (u,)),
            "experiences": ("user_id=?", (u,)),
            "intents": ("user_id=?", (u,)),
            "connections": ("(requester_id=? OR target_user_id=?)", (u, u)),
            "outcomes": ("user_id=?", (u,)),
        }
        data = {
            k: [
                self._public_row(row)
                for row in self.db.query("SELECT * FROM " + k + " WHERE " + q, p)
            ]
            for k, (q, p) in tables.items()
        }
        return {
            "exported_at": now(),
            "public_user_id": self.db.public_user_id(u),
            "data": data,
        }

    def _list_intents(self, a, u):
        return {
            "items": [
                self._public_row(x)
                for x in self.db.query(
                    "SELECT * FROM intents WHERE user_id=? ORDER BY created_at DESC",
                    (u,),
                )
            ]
        }

    def _match_intents(self, a, u):
        q = set(
            re.findall(r"[\w-]+", require_text(a.get("query"), "query", 500).lower())
        )
        l = min(max(int(a.get("limit", 20)), 1), 100)
        rows = self.db.query(queries["visible"], (u,))
        scored = []
        for r in rows:
            overlap = len(q & set(re.findall(r"[\w-]+", r["statement"].lower())))
            if overlap:
                scored.append((overlap, r))
        return {
            "items": [
                self._public_row(r)
                for _, r in sorted(scored, key=lambda x: x[0], reverse=True)[:l]
            ]
        }

    def _request_connection(self, a, u):
        target = self.db.internal_user_id(
            require_text(a.get("target_user_id"), "target_user_id", 120)
        )
        purpose = require_text(a.get("purpose"), "purpose", 1000)
        if target == u:
            raise ValueError("cannot connect to yourself")
        c = uid()
        self.db.execute(
            "INSERT INTO connections VALUES (?,?,?,?,?,?,?,?)",
            (c, u, target, a.get("intent_id"), purpose, "pending", None, now()),
        )
        self.db.audit(u, "request", "connection", c)
        return {
            "id": c,
            "status": "pending",
            "confirmation_required": True,
            "safe_to_retry": False,
        }

    def _respond_connection(self, a, u):
        cid = require_text(a.get("connection_id"), "connection_id")
        d = a.get("decision")
        if d not in ("accept", "decline"):
            raise ValueError("decision must be accept or decline")
        c = self.db.one(
            "SELECT * FROM connections WHERE id=? AND target_user_id=?", (cid, u)
        )
        if not c:
            raise ValueError("connection not found or not addressed to you")
        status = "accepted" if d == "accept" else "declined"
        self.db.execute(
            "UPDATE connections SET status=?,consent_at=? WHERE id=?",
            (status, now() if d == "accept" else None, cid),
        )
        self.db.audit(u, d, "connection", cid)
        return self.db.one("SELECT * FROM connections WHERE id=?", (cid,))

    def _list_connections(self, a, u):
        return {
            "items": [
                self._public_row(x)
                for x in self.db.query(
                    "SELECT * FROM connections WHERE requester_id=? OR target_user_id=? ORDER BY created_at DESC",
                    (u, u),
                )
            ]
        }

    def _report_outcome(self, a, u):
        s = require_text(a.get("summary"), "summary", 2000)
        oid = uid()
        cid = a.get("connection_id")
        if cid:
            c = self.db.one(
                "SELECT * FROM connections WHERE id=? AND (requester_id=? OR target_user_id=?)",
                (cid, u, u),
            )
            if not c or c["status"] != "accepted":
                raise ValueError("outcomes require an accepted connection")
        self.db.execute(
            "INSERT INTO outcomes VALUES (?,?,?,?,?,?,?)",
            (
                oid,
                u,
                cid,
                s,
                a.get("status", "reported")[:40],
                a.get("metric", "")[:200],
                now(),
            ),
        )
        self.db.audit(u, "create", "outcome", oid)
        return self.db.one("SELECT * FROM outcomes WHERE id=?", (oid,))

    def _list_outcomes(self, a, u):
        return {
            "items": [
                self._public_row(x)
                for x in self.db.query(
                    "SELECT * FROM outcomes WHERE user_id=? ORDER BY created_at DESC",
                    (u,),
                )
            ]
        }


def handle_rpc(service, req, user):
    method = req.get("method")
    rid = req.get("id")
    try:
        if method == "ping":
            result = {}
        elif method == "initialize":
            result = {
                "protocolVersion": "2025-03-26",
                "instructions": prompt,
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": NAME, "title": TITLE, "version": VERSION},
            }
        elif method == "tools/list":
            result = {"tools": service.tools()}
        elif method == "tools/call":
            p = req.get("params", {})
            value = service.call(p.get("name"), p.get("arguments", {}), user)
            result = {
                "content": [
                    {"type": "text", "text": json.dumps(value, ensure_ascii=False)}
                ],
                "structuredContent": value,
            }
        elif method == "resources/list":
            result = {
                "resources": [
                    {
                        "uri": "intent://profile",
                        "name": "profile",
                        "mimeType": "application/json",
                    },
                    {
                        "uri": "intent://audit",
                        "name": "audit log",
                        "mimeType": "application/json",
                    },
                ]
            }
        elif method == "resources/read":
            if not user:
                raise PermissionError("Authentication required")
            uri = req.get("params", {}).get("uri")
            if uri == "intent://profile":
                data = service.call("get_profile", {}, user)
            elif uri == "intent://audit":
                data = service.db.query(
                    "SELECT action,entity_type,created_at FROM audit_log WHERE user_id=? ORDER BY created_at DESC LIMIT 100",
                    (user,),
                )
            else:
                raise ValueError("resource not found")
            result = {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "application/json",
                        "text": json.dumps(data),
                    }
                ]
            }
        else:
            raise ValueError("method not found")
        return {"jsonrpc": "2.0", "id": rid, "result": result}
    except OverflowError:
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "error": {"code": -32010, "message": "USER_NUMBER_EXHAUSTED"},
        }
    except PermissionError as e:
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "error": {"code": -32001, "message": str(e)},
        }
    except (ValueError, KeyError) as e:
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "error": {"code": -32602, "message": str(e)},
        }
    except Exception:
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "error": {"code": -32603, "message": "internal error"},
        }


def create_app(service=None):
    import secrets

    from fastapi import FastAPI
    from fastapi.responses import JSONResponse, Response

    token = os.environ.get("TONGLOO_TOKEN", "")
    if (
        not token.isascii()
        or len(token) < 32
        or not token.isprintable()
        or " " in token
    ):
        raise RuntimeError("Set a random TONGLOO_TOKEN (at least 32 ASCII characters)")
    app = FastAPI(
        title=TITLE, version=VERSION, docs_url=None, redoc_url=None, openapi_url=None
    )
    svc = service or IntentService()

    @app.post("/mcp")
    async def mcp(req: Request):
        if req.headers.get("origin") is not None:
            return Response(status_code=403)
        if not secrets.compare_digest(
            req.headers.get("authorization", "").encode(), ("Bearer " + token).encode()
        ):
            return Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})
        try:
            body = await req.json()
        except ValueError:
            return Response(status_code=400)
        if not isinstance(body, dict):
            return Response(status_code=400)
        if "id" not in body:
            return Response(status_code=202)
        return JSONResponse(handle_rpc(svc, body, "local"))

    return app


def main():
    import sys

    ap = argparse.ArgumentParser(description=TITLE)
    ap.add_argument("--stdio", action="store_true")
    ap.add_argument("--port", type=int, default=8080)
    args = ap.parse_args()
    os.umask(0o077)
    if args.stdio:
        svc = IntentService()
        for line in sys.stdin:
            try:
                body = json.loads(line)
                if not isinstance(body, dict):
                    raise ValueError()
                if "id" not in body:
                    continue
                result = handle_rpc(svc, body, "local")
            except ValueError:
                result = dict(
                    jsonrpc="2.0",
                    id=None,
                    error=dict(code=-32700, message="parse error"),
                )
            print(json.dumps(result, ensure_ascii=False), flush=True)
    else:
        import uvicorn

        uvicorn.run(create_app(), host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
