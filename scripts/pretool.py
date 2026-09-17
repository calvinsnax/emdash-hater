#!/usr/bin/env python3
"""PreToolUse layer.

Write / Edit / MultiEdit / NotebookEdit
    Replace dashes through updatedInput, then report the ambiguous spots
    through additionalContext so the model can correct what the rule misread.

Bash (opt-in, layers.bash)
    Deny write-shaped commands. A shell string is never rewritten: quoting
    would break. Read-only uses of a dash, such as grep, pass through.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eh_core as core  # noqa: E402

TEXT_TOOLS = {
    "Write": ("content", "file_path"),
    "Edit": ("new_string", "file_path"),
    "NotebookEdit": ("new_source", "notebook_path"),
}

BASH_WRITE_PATTERNS = [
    r"git\s+commit\b[^|;&]*(-m|-F|--message|--file)",
    r"gh\s+(pr|issue|release|gist)\s+\w+[^|;&]*(--body|-b\b|--notes)",
    r">>?\s*(?!/dev/(?:null|stderr|stdout|fd|tty))[^\s|&;]",
    r"\|\s*tee\b",
    r"<<[-~]?\s*['\"]?\w+",
    r"\bsed\b[^|;&]*\s-i\b",
    r"\bperl\b[^|;&]*\s-i\b",
]


def main():
    data = core.read_input()
    if not data:
        return
    cfg = core.load_config()
    if not core.layer_on(cfg, "pretool"):
        return

    tool = data.get("tool_name", "")
    tin = data.get("tool_input") or {}
    cwd = data.get("cwd") or os.getcwd()

    if core.env_exempt() or core.marker_exempt(cwd):
        return

    if tool == "Bash":
        return handle_bash(tin, cfg)
    if tool == "MultiEdit":
        return handle_multiedit(tin, cfg)

    spec = TEXT_TOOLS.get(tool)
    if not spec:
        return
    field, path_field = spec

    text = tin.get(field)
    if not isinstance(text, str) or not core.has_dash(text, cfg):
        return
    path = tin.get(path_field) or ""
    if core.is_exempt_path(path, cfg):
        return

    res = core.analyze(text, cfg, code_file=core.is_code_file(path, cfg))
    if not res.changed:
        return

    new_input = dict(tin)
    new_input[field] = res.text
    label = os.path.basename(path) or tool
    if tool == "Edit":
        label = "%s (Edit new_string)" % label

    core.log("pretool", {"tool": tool, "path": path,
                         "n": len(res.records), "low": len(res.low)})
    out = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                  "updatedInput": new_input}}
    report = core.build_report(res, label, cfg)
    if report:
        out["hookSpecificOutput"]["additionalContext"] = report
    core.emit(out)


def handle_multiedit(tin, cfg):
    edits = tin.get("edits")
    if not isinstance(edits, list):
        return
    path = tin.get("file_path") or ""
    if core.is_exempt_path(path, cfg):
        return
    code = core.is_code_file(path, cfg)
    new_edits, reports, total, lows = [], [], 0, 0
    for i, e in enumerate(edits):
        e = dict(e) if isinstance(e, dict) else e
        ns = e.get("new_string") if isinstance(e, dict) else None
        if isinstance(ns, str) and core.has_dash(ns, cfg):
            res = core.analyze(ns, cfg, code_file=code)
            if res.changed:
                e["new_string"] = res.text
                total += len(res.records)
                lows += len(res.low)
                rep = core.build_report(
                    res, "%s edits[%d]" % (os.path.basename(path), i), cfg)
                if rep:
                    reports.append(rep)
        new_edits.append(e)
    if not total:
        return
    new_input = dict(tin)
    new_input["edits"] = new_edits
    core.log("pretool", {"tool": "MultiEdit", "path": path, "n": total, "low": lows})
    out = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                  "updatedInput": new_input}}
    if reports:
        out["hookSpecificOutput"]["additionalContext"] = "\n\n".join(reports)
    core.emit(out)


def handle_bash(tin, cfg):
    if not core.layer_on(cfg, "bash"):
        return
    cmd = tin.get("command")
    if not isinstance(cmd, str) or not core.has_dash(cmd, cfg):
        return
    if "emdash-hater" in cmd or "EMDASH_HATER" in cmd:
        return
    if not any(re.search(p, cmd) for p in BASH_WRITE_PATTERNS):
        return
    core.log("pretool", {"tool": "Bash", "denied": True})
    core.emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": core.msg(cfg, "bash.deny"),
    }})


if __name__ == "__main__":
    main()
