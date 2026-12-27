"""Offline CLI and read-only MCP stdio transport over one pinned snapshot."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from pydantic import Field, ValidationError

from crawler import __version__
from crawler.nexus import DEFAULT, Index, Profile, Query, Strict, classify, evaluate


class Lookup(Strict):
    id: str = Field(min_length=1, max_length=72)


class Match(Lookup):
    profile: Profile


TOOLS = {
    "search": (Query, "Search the local snapshot. Active includes unconfirmed leads."),
    "deadlines": (Query, "Search dated opportunities. Check the evidence and precision."),
    "verify_source": (Lookup, "Inspect a stored source receipt and its current validity. Offline."),
    "eligibility": (Match, "Explain per-field eligibility. Unknown is never an approval."),
}


def invoke(index, name, arguments):
    if name not in TOOLS:
        raise ValueError("Unknown tool")
    args = TOOLS[name][0].model_validate(arguments)
    if isinstance(args, Query):
        return index.query(args, deadlines=name == "deadlines")
    now = datetime.now(UTC)
    row = next((i for i in index.items if i.id == args.id), None)
    if row is None:
        raise ValueError("Unknown id")
    if isinstance(args, Match):
        return {"id": row.id, "layer": classify(row, now), **evaluate(row, args.profile, now)}
    return {
        "id": row.id,
        "layer": classify(row, now),
        "as_of": now.isoformat(),
        "observed": row.observed,
        "expires": row.expires,
        "url": row.url,
        "receipt": index.sources[row.source],
        "conflicts": row.conflicts,
        "evidence": row.evidence,
        "alternatives": row.alternatives,
        "live_request": False,
    }


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def serve(index, stream, output):
    initialized = False
    ready = False
    for line in stream:
        response = {"jsonrpc": "2.0", "id": None}
        try:
            request = json.loads(line)
            if (
                not isinstance(request, dict)
                or request.get("jsonrpc") != "2.0"
                or not isinstance(request.get("method"), str)
            ):
                raise ValueError
            method = request["method"]
            params = request.get("params", {})
            if "id" not in request:
                if method == "notifications/initialized" and initialized:
                    ready = True
                continue
            if type(request["id"]) not in (int, str) or not isinstance(params, dict):
                raise ValueError
            response["id"] = request["id"]
            if method == "initialize":
                initialized = True
                ready = False
                response["result"] = {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "opin", "version": __version__},
                }
            elif method == "ping":
                response["result"] = {}
            elif not ready:
                response["error"] = {"code": -32002, "message": "Initialize first"}
            elif method == "tools/list":
                response["result"] = {
                    "tools": [
                        {
                            "name": name,
                            "description": helptext,
                            "annotations": {"readOnlyHint": True, "openWorldHint": False},
                            "inputSchema": schema.model_json_schema(),
                        }
                        for name, (schema, helptext) in TOOLS.items()
                    ]
                }
            elif method == "tools/call":
                try:
                    result = invoke(index, params["name"], params.get("arguments", {}))
                    response["result"] = {
                        "content": [{"type": "text", "text": encode(result)}],
                        "structuredContent": result,
                        "isError": False,
                    }
                except (KeyError, ValueError, TypeError):
                    response["result"] = {
                        "isError": True,
                        "content": [
                            {"type": "text", "text": "Invalid arguments, tool or record ID"}
                        ],
                    }
            else:
                response["error"] = {"code": -32601, "message": "Method not found"}
        except json.JSONDecodeError:
            response["error"] = {"code": -32700, "message": "Parse error"}
        except (ValueError, TypeError, RecursionError):
            response["error"] = {"code": -32600, "message": "Invalid request"}
        print(encode(response), file=output, flush=True)


def execute(args):
    try:
        index = Index.read(args.index)
        if args.command == "mcp":
            serve(index, sys.stdin, sys.stdout)
            return 0
        values = vars(args).copy()
        for key in ("command", "func", "index"):
            values.pop(key, None)
        profile = values.pop("profile", None)
        if profile:
            values["profile"] = json.loads(profile.read_bytes())
        print(encode(invoke(index, args.command, values)))
        return 0
    except (ValidationError, ValueError, KeyError):
        print("Invalid query, profile, ID or index. See --help.", file=sys.stderr)
        return 2


def register(sub):
    for name in [*TOOLS, "mcp"]:
        p = sub.add_parser(name, help=TOOLS[name][1] if name != "mcp" else "Read-only MCP on stdio")
        p.add_argument("--index", type=Path, default=DEFAULT)
        if name in {"search", "deadlines"}:
            for key in ("q", "source", "kind", "id"):
                p.add_argument("--" + key, default="")
            p.add_argument(
                "--layer",
                choices=["all", "active", "verified", "radar", "archive"],
                default="active",
            )
            p.add_argument("--sort", choices=["updated", "title", "deadline"], default="deadline")
            p.add_argument("--limit", type=int, default=20)
            p.add_argument("--offset", type=int, default=0)
            p.add_argument("--before", help="Inclusive date as written at source")
            p.add_argument("--since", help="Exclusive update instant with UTC offset")
            p.add_argument("--mainland", action="store_true", help="CN undergraduate preview")
        elif name != "mcp":
            p.add_argument("id")
        if name not in {"mcp", "verify_source"}:
            p.add_argument("--profile", type=Path, required=name == "eligibility")
        p.set_defaults(func=execute)
