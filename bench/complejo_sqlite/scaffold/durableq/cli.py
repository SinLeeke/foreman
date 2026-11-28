import argparse
import json
from dataclasses import asdict

from .queue import Queue


def main(argv=None):
    parser = argparse.ArgumentParser(prog="durableq")
    parser.add_argument("--db", required=True)
    parser.add_argument("--now", type=int)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("enqueue").add_argument("payload")
    commands.add_parser("claim")
    for name in ("get", "ack", "nack"):
        command = commands.add_parser(name)
        command.add_argument("id", type=int)
        if name != "get":
            command.add_argument("token")
        if name == "nack":
            command.add_argument("--delay", type=int)
    args = parser.parse_args(argv)
    queue = Queue(args.db)
    if args.command == "enqueue":
        result = queue.enqueue(json.loads(args.payload), now=args.now)
    elif args.command == "claim":
        job = queue.claim(now=args.now)
        result = asdict(job) if job else None
    elif args.command == "get":
        job = queue.get(args.id)
        result = asdict(job) if job else None
    elif args.command == "ack":
        result = queue.ack(args.id, args.token, now=args.now)
    else:
        options = {} if args.delay is None else {"delay": args.delay}
        result = queue.nack(args.id, args.token, now=args.now, **options)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
