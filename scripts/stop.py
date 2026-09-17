#!/usr/bin/env python3
"""Stop layer.

Fires only when the finished response holds a LOW confidence replacement, that
is a spot where the mechanical rule may have misread the intent. Confident
spots are already handled on screen by the display layer and are not worth a
turn. Disable with layers.stop or EMDASH_HATER_STOP=0.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eh_core as core  # noqa: E402


def main():
    data = core.read_input()
    if not data or data.get("stop_hook_active"):
        return
    cfg = core.load_config()
    if not core.layer_on(cfg, "stop"):
        return
    if os.environ.get("EMDASH_HATER_STOP", "") in ("0", "false"):
        return
    if core.env_exempt() or core.marker_exempt(data.get("cwd") or os.getcwd()):
        return

    text = data.get("last_assistant_message")
    if not isinstance(text, str) or not core.has_dash(text, cfg):
        return
    res = core.analyze(text, cfg)
    if not res.low:
        return

    core.log("stop", {"n": len(res.records), "low": len(res.low)})
    body = core.build_report(res, core.msg(cfg, "label.response"), cfg) or ""
    core.emit({"decision": "block", "reason": core.msg(cfg, "stop.reason") + body})


if __name__ == "__main__":
    main()
