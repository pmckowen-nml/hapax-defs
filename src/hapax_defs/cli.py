"""`hapax-defs` CLI: validate / parse / device / devices, locally or against the service.

    hapax-defs validate FILE.txt            # exit 1 on errors
    hapax-defs parse FILE.txt               # JSON
    hapax-defs devices [QUERY]
    hapax-defs device ID [--outport A] [--outchan 1] [--type POLY] [-o OUT.txt]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import service


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="hapax-defs")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("validate", "parse"):
        p = sub.add_parser(name)
        p.add_argument("file")
    p = sub.add_parser("devices")
    p.add_argument("query", nargs="?")
    p.add_argument("--limit", type=int, default=50)
    p = sub.add_parser("device")
    p.add_argument("id")
    p.add_argument("--outport")
    p.add_argument("--outchan", type=int)
    p.add_argument("--type")
    p.add_argument("--trackname")
    p.add_argument("-o", "--output")
    args = ap.parse_args(argv)

    if args.cmd in ("validate", "parse"):
        text = Path(args.file).read_text(encoding="utf-8")
        result = service.validate_text(text) if args.cmd == "validate" \
            else service.parse_text(text)
        print(json.dumps(result, indent=2))
        return 0 if result["valid"] else 1
    if args.cmd == "devices":
        for d in service.search_devices(args.query, args.limit)["devices"]:
            print(f"{d['id']:45} {d['manufacturer']} {d['name']} [{d['source']}]")
        return 0
    result = service.device_definition(args.id, args.outport, args.outchan, args.type,
                                       args.trackname)
    if args.output:
        Path(args.output).write_text(result["text"], encoding="utf-8")
        print(f"wrote {args.output} ({len(result['text'])} bytes, valid={result['valid']})")
    else:
        sys.stdout.write(result["text"])
    return 0 if result["valid"] else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
