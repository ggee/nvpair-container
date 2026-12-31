"""Local PAIR administration. Pairing PINs are prompted, never command arguments."""

import argparse
import getpass
import json
import sys

from supervisor import MANAGED_ENGINES, broker_timeout, checked_rpc, enabled_managed_engines


def pending():
    invitations = {}
    events = checked_rpc("control:events")
    for event in events:
        if event.get("method") == "cluster:invite-received":
            invite = event.get("params", {})
            invitations[invite.get("inviteId", invite.get("id"))] = invite
    active = []
    for ident, invite in invitations.items():
        if ident:
            status = checked_rpc("cluster:invite-status", {"inviteId": ident})
            if status.get("state") == "pending":
                active.append({"inviteId": ident, "from": invite.get("from", invite.get("fromNodeId", "peer"))})
    return active


def engine_command(args, parser):
    engine = args.command
    if engine not in enabled_managed_engines():
        parser.error(f"{MANAGED_ENGINES[engine][0]} requires PAIR_ENABLE_{engine.upper()}=true")
    params = {"engine": engine}
    if args.operation in ("models", "pull", "load"):
        method = "engine:action"
        params["action"] = {"models": "list_models", "pull": "pull_model", "load": "load_model"}[args.operation]
        if args.operation != "models":
            params["params"] = {"model": args.model}
    else:
        method = f"engine:{args.operation}"
        if args.operation == "install":
            params["start"] = True
    result = checked_rpc(method, params, timeout=broker_timeout(method, params) + 5)
    if engine == "llamacpp" and args.operation == "pull":
        # PAIR 1.2.0 can report success even when the router did not cache a model.
        inventory = checked_rpc("engine:action", {"engine": engine, "action": "list_models"})
        if not result.get("success") or not any(
            model["id"] == args.model and model.get("status", {}).get("value") != "downloading"
            for model in inventory.get("data", [])
        ):
            raise RuntimeError(f"llama.cpp did not confirm {args.model!r} in its model cache; check the repository and quantization")
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("status", "pending", "accept", "reject"):
        commands.add_parser(command)
    engine_parsers = {}
    for engine, (label, _, _) in MANAGED_ENGINES.items():
        engine_parser = commands.add_parser(engine, help=f"manage the local {label}")
        engine_parsers[engine] = engine_parser
        operations = engine_parser.add_subparsers(dest="operation", required=True)
        for operation in ("install", "start", "stop", "status", "models"):
            operations.add_parser(operation)
        for operation in ("pull", "load"):
            operations.add_parser(operation).add_argument("model")
    args = parser.parse_args()
    if args.command in engine_parsers:
        engine_command(args, engine_parsers[args.command])
        return
    if args.command == "status":
        identity = checked_rpc("cluster:get-node-id")
        members = checked_rpc("nodes:get-initial")["nodes"]
        status = {
            "name": identity["name"],
            "paired": bool(identity.get("clusterId")),
            "members": [{"name": m["name"], "state": m["state"]} for m in members],
            "engine": checked_rpc("engine:status", {"engine": "ollama"}),
            "proxy": checked_rpc("ollama-proxy:get-status"),
        }
        for engine in enabled_managed_engines():
            status[engine] = {
                "engine": checked_rpc("engine:status", {"engine": engine}),
                "proxy": checked_rpc(f"{engine}-proxy:get-status"),
            }
        print(json.dumps(status, indent=2))
        return
    invites = pending()
    if args.command == "pending":
        print(json.dumps(invites, indent=2))
        return
    if len(invites) != 1:
        raise RuntimeError("Expected one pending invitation. Send a fresh invitation from Windows PAIR, then retry.")
    params = {"inviteId": invites[0]["inviteId"], "accept": args.command == "accept"}
    if params["accept"]:
        if not sys.stdin.isatty():
            raise RuntimeError("Accept requires an interactive terminal; rerun docker exec -it nvpair python3 /app/admin.py accept.")
        pin = getpass.getpass("PIN displayed by the inviting PAIR node: ").strip()
        if len(pin) != 6 or not pin.isascii() or not pin.isdecimal():
            raise ValueError("PAIR PIN must contain exactly six digits")
        params["pin"] = pin
    result = checked_rpc("cluster:respond-to-invite", params)
    print("Pairing result:", result["state"])
    if result["state"] not in ("paired", "declined"):
        raise RuntimeError("Pairing did not complete; send a fresh invitation and retry")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
