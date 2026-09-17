#!/usr/bin/env python3
"""SessionStart layer.

Injects the rule as context so the model mostly avoids dashes on its own and
the enforcing layers rarely have to fire. This is the cheapest layer and the
only one a plugin can use to reach the model directly, since a plugin cannot
write into the user's CLAUDE.md.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eh_core as core  # noqa: E402


def main():
    data = core.read_input()
    if data is None:
        return
    cfg = core.load_config()
    if not core.layer_on(cfg, "session_start") or core.env_exempt():
        return
    if core.marker_exempt(data.get("cwd") or os.getcwd()):
        return
    names = {core.EM: "U+2014", core.BAR: "U+2015", core.EN: "U+2013"}
    chars = ", ".join(names.get(c, repr(c)) for c in cfg["chars"])
    rng = core.LOCALES[cfg["locale"]]["range"]
    core.emit({"hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": core.msg(cfg, "session", chars=chars, range=rng),
    }})


if __name__ == "__main__":
    main()
