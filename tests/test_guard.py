#!/usr/bin/env python3
"""emdash-hater regression tests.

    python3 tests/test_guard.py

No literal dash characters appear here either. One of the tests enforces that
across the whole repository.
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")

EM = chr(0x2014)
BAR = chr(0x2015)
EN = chr(0x2013)
DASHES = (EM, BAR, EN)

FAILS = []


def run(script, payload, env=None, locale="ko"):
    e = dict(os.environ)
    for k in list(e):
        if k.startswith("EMDASH_HATER") or k == "CLAUDE_ALLOW_EMDASH":
            del e[k]
    e["EMDASH_HATER_LOCALE"] = locale
    if env:
        e.update(env)
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)],
                       input=json.dumps(payload), capture_output=True,
                       text=True, env=e)
    out = p.stdout.strip()
    return (json.loads(out) if out else None), p.stderr


def check(name, cond, detail=""):
    if cond:
        print("  ok   %s" % name)
    else:
        print("  FAIL %s  %s" % (name, detail))
        FAILS.append(name)


def clean(s):
    return not any(d in s for d in DASHES)


print("== self immunity ==")
dirty = []
for path in glob.glob(os.path.join(ROOT, "**", "*"), recursive=True):
    if not os.path.isfile(path) or "/.git/" in path:
        continue
    if not path.endswith((".py", ".json", ".md", ".yml", ".yaml", ".txt")):
        continue
    try:
        body = open(path, encoding="utf-8").read()
    except Exception:
        continue
    if not clean(body):
        dirty.append(os.path.relpath(path, ROOT))
check("no source file holds a literal dash", not dirty, str(dirty))

print("== engine rules ==")
sys.path.insert(0, SCRIPTS)
os.environ["EMDASH_HATER_LOCALE"] = "ko"
import eh_core as core  # noqa: E402

cfg_ko = core.load_config()
os.environ["EMDASH_HATER_LOCALE"] = "en"
cfg_en = core.load_config()

check("ko targets three dashes", len(cfg_ko["chars"]) == 3, str(cfg_ko["chars"]))
check("en leaves the en dash alone", EN not in cfg_en["chars"], str(cfg_en["chars"]))
check("ko range uses a tilde",
      core.analyze("2020%s2024" % EM, cfg_ko).text == "2020~2024")
check("en range uses a hyphen",
      core.analyze("2020%s2024" % EM, cfg_en).text == "2020-2024")
check("en ignores an en dash range",
      core.analyze("2020%s2024" % EN, cfg_en).text == "2020%s2024" % EN)

r = core.analyze("%s author" % EM, cfg_ko)
check("line lead becomes a bullet", r.text == "- author", r.text)
r = core.analyze("text %s" % EM, cfg_ko)
check("trailing dash is dropped", r.text == "text", repr(r.text))
r = core.analyze("it is %s slow but %s certain" % (EM, EM), cfg_ko)
check("paired aside becomes parentheses", r.text == "it is (slow but) certain", r.text)
check("paired aside is flagged as ambiguous", len(r.low) == 1, str(r.records))
r = core.analyze("one %s two" % EM, cfg_ko)
check("spaced dash becomes a comma", r.text == "one, two", r.text)
check("spaced dash is confident", len(r.high) == 1 and not r.low, str(r.records))
r = core.analyze("a%sb" % EM, cfg_ko)
check("tight dash becomes a comma", r.text == "a, b", r.text)
check("tight dash is flagged as ambiguous", len(r.low) == 1, str(r.records))
r = core.analyze("```\ncode %s here\n```" % EM, cfg_ko)
check("code fence downgrades confidence", r.low and r.low[0]["reason"] == "reason.fence", str(r.records))
r = core.analyze("use `a %s b` inline" % EM, cfg_ko)
check("inline code downgrades confidence", r.low and r.low[0]["reason"] == "reason.inline", str(r.records))
before = "line one\nline two %s here\nline three" % EM
check("line count is preserved",
      core.analyze(before, cfg_ko).text.count("\n") == before.count("\n"))

print("== L1 Write ==")
content = "\n".join(["title",
                     "2020%s2024" % EM,
                     "one point %s the next" % EM,
                     "it is %s slow but %s certain" % (EM, EM)])
r, _ = run("pretool.py", {"tool_name": "Write", "cwd": "/tmp",
                          "tool_input": {"file_path": "/tmp/eh/doc.md",
                                         "content": content}})
ui = r["hookSpecificOutput"]["updatedInput"] if r else {}
check("Write returns updatedInput", "updatedInput" in (r or {}).get("hookSpecificOutput", {}), str(r))
check("Write output is clean", clean(ui.get("content", EM)))
check("Write keeps other fields", ui.get("file_path") == "/tmp/eh/doc.md")
ac = r["hookSpecificOutput"].get("additionalContext", "") if r else ""
check("Write reports the ambiguous spot", "L4" in ac, ac[:200])
check("Write counts the confident ones", "2" in ac and len(ac) > 40)

print("== L1 Edit ==")
r, _ = run("pretool.py", {"tool_name": "Edit", "cwd": "/tmp",
                          "tool_input": {"file_path": "/tmp/eh/a.md",
                                         "old_string": "opt %s note" % EM,
                                         "new_string": "opt %s new note" % EM,
                                         "replace_all": False}})
ui = r["hookSpecificOutput"]["updatedInput"] if r else {}
check("Edit never touches old_string", ui.get("old_string") == "opt %s note" % EM, str(ui))
check("Edit fixes new_string", clean(ui.get("new_string", EM)))
check("Edit keeps replace_all", ui.get("replace_all") is False)
r, _ = run("pretool.py", {"tool_name": "Edit", "cwd": "/tmp",
                          "tool_input": {"file_path": "/tmp/eh/a.md",
                                         "old_string": "opt %s note" % EM,
                                         "new_string": "opt, note"}})
check("Edit that removes a dash passes untouched", r is None, str(r))

print("== L1 MultiEdit ==")
r, _ = run("pretool.py", {"tool_name": "MultiEdit", "cwd": "/tmp",
                          "tool_input": {"file_path": "/tmp/eh/a.md",
                                         "edits": [
                                             {"old_string": "x %s y" % EM, "new_string": "p %s q" % EM},
                                             {"old_string": "m", "new_string": "n"}]}})
ui = r["hookSpecificOutput"]["updatedInput"] if r else {}
check("MultiEdit fixes each new_string",
      ui.get("edits", [{}])[0].get("new_string") == "p, q", str(ui))
check("MultiEdit leaves old_string alone",
      ui.get("edits", [{}])[0].get("old_string") == "x %s y" % EM, str(ui))

print("== L1 Bash ==")
ON = {"EMDASH_HATER_LAYERS": "bash=1"}
r, _ = run("pretool.py", {"tool_name": "Bash", "cwd": "/tmp",
                          "tool_input": {"command": "git commit -m 'fix %s urgent'" % EM}})
check("bash layer ships disabled", r is None, str(r))
cases = [
    ("grep is read only", "grep -n '%s' README.md" % EM, False),
    ("git commit is denied", "git commit -m 'fix %s urgent'" % EM, True),
    ("gh pr body is denied", "gh pr create --body 'note %s here'" % EM, True),
    ("redirect is denied", "echo 'a %s b' > /tmp/x.txt" % EM, True),
    ("heredoc is denied", "cat <<'EOF' > /tmp/x.md\na %s b\nEOF" % EM, True),
    ("sed in place is denied", "sed -i '' 's/a/%s/' f.txt" % EM, True),
    ("dev null is not a write", "grep '%s' f.md 2>/dev/null" % EM, False),
    ("own name escapes", "python3 ~/.claude/emdash-hater/x.py '%s'" % EM, False),
    ("no dash passes", "git commit -m 'plain message'", False),
]
for name, cmd, want in cases:
    r, _ = run("pretool.py", {"tool_name": "Bash", "cwd": "/tmp",
                              "tool_input": {"command": cmd}}, env=ON)
    got = bool(r) and r["hookSpecificOutput"].get("permissionDecision") == "deny"
    check(name, got == want, "deny=%s" % got)

print("== exemptions ==")
r, _ = run("pretool.py", {"tool_name": "Write", "cwd": "/tmp",
                          "tool_input": {"file_path": os.path.expanduser("~/.claude/skills/x/references/t.md"),
                                         "content": "sample %s here" % EM}})
check("skills references are exempt", r is None, str(r))
r, _ = run("pretool.py", {"tool_name": "Write", "cwd": "/tmp",
                          "tool_input": {"file_path": "/tmp/eh/a.md", "content": "a %s b" % EM}},
           env={"CLAUDE_ALLOW_EMDASH": "1"})
check("CLAUDE_ALLOW_EMDASH opts out", r is None, str(r))
r, _ = run("pretool.py", {"tool_name": "Write", "cwd": "/tmp",
                          "tool_input": {"file_path": "/tmp/eh/a.md", "content": "a %s b" % EM}},
           env={"EMDASH_HATER_OFF": "1"})
check("EMDASH_HATER_OFF opts out", r is None, str(r))
tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, ".claude"), exist_ok=True)
open(os.path.join(tmp, ".claude", "allow-emdash"), "w").close()
deep = os.path.join(tmp, "src", "deep")
os.makedirs(deep, exist_ok=True)
r, _ = run("pretool.py", {"tool_name": "Write", "cwd": deep,
                          "tool_input": {"file_path": os.path.join(deep, "d.md"),
                                         "content": "a %s b" % EM}})
check("repo marker file opts out", r is None, str(r))
r, _ = run("pretool.py", {"tool_name": "Write", "cwd": "/tmp",
                          "tool_input": {"file_path": "/tmp/eh/i.png", "content": "a %s b" % EM}})
check("binary extension is skipped", r is None, str(r))

print("== code file confidence ==")
r, _ = run("pretool.py", {"tool_name": "Write", "cwd": "/tmp",
                          "tool_input": {"file_path": "/tmp/eh/m.py",
                                         "content": "# note %s here\nLABEL = \"state %s value\"\n" % (EM, EM)}})
ac = r["hookSpecificOutput"].get("additionalContext", "") if r else ""
check("code line is reported as ambiguous", "L2" in ac, ac[:300])

print("== L2 MessageDisplay ==")
r, _ = run("display.py", {"delta": "one %s two.\n" % EM})
dc = r["hookSpecificOutput"]["displayContent"] if r else ""
check("display substitutes", clean(dc) and "one," in dc, dc)
r, _ = run("display.py", {"delta": "nothing to do\n"})
check("clean delta passes through", r is None, str(r))
r, _ = run("display.py", {"delta": "one %s two.\n" % EM},
           env={"EMDASH_HATER_LAYERS": "display=0"})
check("display layer can be turned off", r is None, str(r))

print("== L3 Stop ==")
r, _ = run("stop.py", {"stop_hook_active": False, "cwd": "/tmp",
                       "last_assistant_message": "one %s two." % EM})
check("confident only does not block", r is None, str(r))
r, _ = run("stop.py", {"stop_hook_active": False, "cwd": "/tmp",
                       "last_assistant_message": "a%sb balance." % EM})
check("ambiguous blocks", r and r.get("decision") == "block", str(r))
r, _ = run("stop.py", {"stop_hook_active": True, "cwd": "/tmp",
                       "last_assistant_message": "a%sb" % EM})
check("stop_hook_active prevents a second block", r is None, str(r))
r, _ = run("stop.py", {"stop_hook_active": False, "cwd": "/tmp",
                       "last_assistant_message": "a%sb" % EM},
           env={"EMDASH_HATER_STOP": "0"})
check("EMDASH_HATER_STOP turns it off", r is None, str(r))

print("== L0 SessionStart ==")
r, _ = run("session_start.py", {"cwd": "/tmp", "hook_event_name": "SessionStart"})
ctx = r["hookSpecificOutput"]["additionalContext"] if r else ""
check("session start injects the rule", "U+2014" in ctx, ctx[:200])
check("session start context is clean", clean(ctx))
r, _ = run("session_start.py", {"cwd": "/tmp"},
           env={"EMDASH_HATER_LAYERS": "session_start=0"})
check("session start layer can be turned off", r is None, str(r))

print("== locale messages ==")
r, _ = run("pretool.py", {"tool_name": "Write", "cwd": "/tmp",
                          "tool_input": {"file_path": "/tmp/eh/d.md", "content": "a%sb" % EM}},
           locale="en")
ac = r["hookSpecificOutput"].get("additionalContext", "") if r else ""
check("english report is english", "Replaced" in ac, ac[:120])
r, _ = run("pretool.py", {"tool_name": "Write", "cwd": "/tmp",
                          "tool_input": {"file_path": "/tmp/eh/d.md", "content": "a%sb" % EM}},
           locale="ko")
ac = r["hookSpecificOutput"].get("additionalContext", "") if r else ""
check("korean report is korean", "치환" in ac, ac[:120])

print("== locale option ==")
home = tempfile.mkdtemp()
r, _ = run("pretool.py", {"tool_name": "Write", "cwd": "/tmp",
                          "tool_input": {"file_path": "/tmp/eh/d.md", "content": "a%sb" % EM}},
           env={"HOME": home, "LANG": "en_US.UTF-8", "LC_ALL": "",
                "CLAUDE_PLUGIN_OPTION_LOCALE": "ko"}, locale="")
ac = r["hookSpecificOutput"].get("additionalContext", "") if r else ""
check("userConfig locale option wins over LANG", "치환" in ac, ac[:120])
src = "".join(open(os.path.join(SCRIPTS, f), encoding="utf-8").read()
              for f in os.listdir(SCRIPTS) if f.endswith(".py"))
check("scripts never open Claude Code settings.json",
      not re.search(r"[\"']settings\.json[\"']", src))

print("")
if FAILS:
    print("FAILED %d: %s" % (len(FAILS), ", ".join(FAILS)))
    sys.exit(1)
print("all tests passed")
