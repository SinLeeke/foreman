import argparse
import json
import sqlite3
import sys
from dataclasses import asdict

from .errors import InvalidArgument, QueueError
from .queue import DEFAULT_LEASE, Queue


def main(argv=None):
    parser = argparse.ArgumentParser(prog="durableq")
    parser.add_argument("--db", required=True)
    parser.add_argument("--now", type=int)
    parser.add_argument("--details", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    enqueue = commands.add_parser("enqueue")
    enqueue.add_argument("payload")
    enqueue.add_argument("--key")
    enqueue.add_argument("--max-attempts", type=int, default=3)
    enqueue.add_argument("--delay", type=int, default=0)
    commands.add_parser("claim").add_argument("--lease-duration", type=int, default=DEFAULT_LEASE)
    for name in ("get", "ack", "nack", "extend", "cancel"):
        command = commands.add_parser(name)
        command.add_argument("id", type=int)
        if name in ("ack", "nack", "extend"):
            command.add_argument("token")
        if name == "nack":
            command.add_argument("--delay", type=int)
        if name == "extend":
            command.add_argument("--lease-duration", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        result = dispatch(args)
    except (QueueError, sqlite3.Error, OSError) as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


def dispatch(args):
    if args.command == "enqueue":
        try:
            payload = json.loads(args.payload)
        except (ValueError, RecursionError) as exc:
            raise InvalidArgument("payload must be valid JSON") from exc
        return Queue(args.db).enqueue(payload, key=args.key, max_attempts=args.max_attempts,
                                      delay=args.delay, now=args.now)
    queue = Queue(args.db)
    if args.command == "claim":
        result = queue.claim(now=args.now, lease_duration=args.lease_duration)
    elif args.command == "get":
        result = queue.get(args.id)
    elif args.command == "cancel":
        return queue.cancel(args.id)
    elif args.command == "ack":
        return queue.ack(args.id, args.token, now=args.now)
    elif args.command == "nack":
        return queue.nack(args.id, args.token, now=args.now, delay=args.delay)
    else:
        return queue.extend(args.id, args.token, now=args.now, lease_duration=args.lease_duration)
    if result is None:
        return None
    fields = asdict(result)
    if args.details:
        return fields
    return {key: fields[key] for key in ("id", "payload", "state", "available_at", "token")}


if __name__ == "__main__":
    raise SystemExit(main())
