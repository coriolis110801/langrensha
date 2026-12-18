"""python -m asr <model_dir>：stdin 每行一帧，stdout 每行一事件。"""

import json
import sys

from asr.engine import Engine


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    _utf8(sys.stdout)
    _utf8(sys.stderr)
    if len(args) != 1:
        print("用法: python -m asr <model_dir>", file=sys.stderr)
        return 1
    try:
        engine = Engine(args[0])
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    for line in sys.stdin:
        if not line.strip():
            print("坏行", file=sys.stderr)
            return 1
        try:
            events = engine.feed(json.loads(line))
        except (ValueError, json.JSONDecodeError) as exc:
            print(f"坏行: {exc}", file=sys.stderr)
            return 1
        for event in events:
            print(json.dumps(event, ensure_ascii=False), flush=True)
    for event in engine.flush():
        print(json.dumps(event, ensure_ascii=False), flush=True)
    return 0


def _utf8(stream):
    if hasattr(stream, "reconfigure"):
        try:
            stream.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    sys.exit(main())
