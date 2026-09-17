#!/usr/bin/env python3
"""MessageDisplay layer.

Replaces dashes in the streaming assistant text so nothing the reader sees or
copies from the terminal contains one. Display only: the transcript and the
model's own context keep the original, which is what the Stop layer reads.

Kept deliberately small. Claude Code holds each batch until this returns.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    import eh_core as core
    data = core.read_input()
    if not data:
        return
    delta = data.get("delta")
    if not isinstance(delta, str) or not delta:
        return
    cfg = core.load_config()
    if not core.layer_on(cfg, "display"):
        return
    if core.env_exempt() or not core.has_dash(delta, cfg):
        return
    res = core.analyze(delta, cfg)
    if not res.changed:
        return
    core.emit({"hookSpecificOutput": {"hookEventName": "MessageDisplay",
                                      "displayContent": res.text}})


if __name__ == "__main__":
    main()
