#!/usr/bin/env python3
"""emdash-hater core engine.

Invariant: this repository contains no literal dash characters in any source
file. Every dash is produced with chr(). A test enforces it. Without that, the
guard could not edit its own sources.

Layers that use this module:
    pretool.py       PreToolUse   substitute before a write, report ambiguity
    display.py       MessageDisplay  substitute on screen
    stop.py          Stop         ask for a rewrite when a read was ambiguous
    session_start.py SessionStart inject the rule so the others rarely fire
"""
import json
import os
import re
import sys

PLUGIN_ROOT = os.environ.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))
USER_DIR = os.path.join(os.path.expanduser("~"), ".claude", "emdash-hater")
USER_CONFIG = os.path.join(USER_DIR, "config.json")
PLUGIN_CONFIG = os.path.join(PLUGIN_ROOT, "config.default.json")
LOG_PATH = os.path.join(USER_DIR, "hits.log")

EM = chr(0x2014)   # em dash
BAR = chr(0x2015)  # horizontal bar
EN = chr(0x2013)   # en dash

NAMED = {"em": EM, "bar": BAR, "en": EN}

HIGH = "high"
LOW = "low"

# Locale profiles. Only two things actually differ: which dashes count as a
# tell, and what a numeric range becomes. English typography treats an en dash
# in a range as correct, so it is not a target there.
LOCALES = {
    "en": {"chars": ["em", "bar"], "range": "-"},
    "ko": {"chars": ["em", "bar", "en"], "range": "~"},
}

COMMENT_PREFIXES = ("#", "//", "/*", "*", "--", ";", '"""', "'''", "<!--")

MESSAGES = {
    "en": {
        "reason.range": "numeric range",
        "reason.lead": "line-leading attribution or bullet",
        "reason.trail": "dash left hanging at end of line",
        "reason.paired": "paired aside read as parentheses",
        "reason.spaced": "sentence aside",
        "reason.tight": "tight dash read as a comma",
        "reason.fence": "inside a code block",
        "reason.inline": "inside inline code",
        "reason.codeline": "code line, may be a string literal",
        "head": "[emdash-hater] Replaced {n} dash character(s) in {label}.",
        "high": "{n} confident replacement(s) need no action ({detail}).",
        "clean": "Nothing ambiguous here. Continue without further action.",
        "clean2": "From now on pick the punctuation yourself instead of a dash.",
        "low.intro": "These {n} may have misread the intent. If the context is "
                     "fine, ignore them.",
        "low.intro2": "If not, fix just those spots with Edit now.",
        "lbl.orig": "orig",
        "lbl.new": " new",
        "lbl.why": " why",
        "more": "  ... and {n} more",
        "tail": "Writing a dash again triggers another replacement. Use other "
                "punctuation.",
        "label.response": "the response you just wrote",
        "bash.deny": (
            "[emdash-hater] This command records text containing a dash "
            "character (commit message, PR body, file write, and so on).\n"
            "Shell strings are not rewritten automatically because quoting "
            "would break. Replace the dash with a comma, parentheses or a "
            "colon and run it again.\n"
            "Read-only commands such as grep are never blocked."),
        "stop.reason": (
            "[emdash-hater] The response still contains dash characters, and "
            "some of them sit where a mechanical replacement may have misread "
            "the intent.\n"
            "Answer again, briefly, writing those parts with punctuation that "
            "fits the context. No need to repeat the whole response.\n\n"),
        "session": (
            "Punctuation rule (emdash-hater): never use dash characters "
            "({chars}) in any output, including chat replies, file contents, "
            "commit messages and PR bodies.\n"
            "Choose instead: comma for an aside, parentheses for an "
            "insertion, colon to introduce, {range} for a numeric range, "
            "hyphen for list markers.\n"
            "A hook replaces any dash that slips through and tells you which "
            "replacements were ambiguous. Check only those."),
    },
    "ko": {
        "reason.range": "숫자 범위",
        "reason.lead": "줄머리 출처 또는 목록",
        "reason.trail": "줄 끝에 남은 단독 대시",
        "reason.paired": "짝 삽입구를 괄호로 해석",
        "reason.spaced": "문장 부연",
        "reason.tight": "공백 없는 대시를 쉼표로 해석",
        "reason.fence": "코드 블록 안",
        "reason.inline": "인라인 코드 안",
        "reason.codeline": "코드 라인, 문자열 리터럴 가능",
        "head": "[emdash-hater] {label} 에서 대시 {n}개를 치환했습니다.",
        "high": "확정 치환 {n}건은 그대로 두면 됩니다 ({detail}).",
        "clean": "애매한 치환은 없습니다. 추가 조치 없이 계속하세요.",
        "clean2": "다음부터는 대시 대신 문장부호를 직접 고르세요.",
        "low.intro": "아래 {n}건은 규칙이 의도를 잘못 읽었을 수 있습니다. 문맥상 맞으면 무시하고,",
        "low.intro2": "아니면 지금 그 자리만 Edit로 고치세요.",
        "lbl.orig": "원문",
        "lbl.new": "치환",
        "lbl.why": "근거",
        "more": "  ... 외 {n}건 생략",
        "tail": "다시 쓸 때 대시를 넣으면 또 치환됩니다. 다른 문장부호를 쓰세요.",
        "label.response": "방금 작성한 응답",
        "bash.deny": (
            "[emdash-hater] 이 명령은 대시 문자를 포함한 텍스트를 기록합니다 "
            "(커밋 메시지, PR 본문, 파일 쓰기 등).\n"
            "셸 문자열은 따옴표가 깨질 수 있어 자동으로 고치지 않습니다. "
            "대시를 쉼표, 괄호, 콜론 같은 다른 문장부호로 바꿔 다시 실행하세요.\n"
            "읽기 전용 명령(grep 등)은 막지 않습니다."),
        "stop.reason": (
            "[emdash-hater] 응답에 대시가 남아 있고, 그중 일부는 기계적 치환이 "
            "의도를 잘못 읽을 수 있는 자리입니다.\n"
            "대시 없이, 문맥에 맞는 문장부호로 해당 부분만 다시 써서 짧게 다시 "
            "답하세요. 전체를 반복할 필요는 없습니다.\n\n"),
        "session": (
            "문장부호 규칙 (emdash-hater): 모든 출력물에 대시 문자({chars})를 "
            "쓰지 않는다. 채팅 응답, 파일 내용, 커밋 메시지, PR 본문 모두 해당한다.\n"
            "대신 고른다: 부연은 쉼표, 삽입구는 괄호, 앞말을 받을 때는 콜론, "
            "숫자 범위는 {range}, 목록 표기는 하이픈.\n"
            "빠져나간 대시는 훅이 치환하고 애매했던 자리를 알려준다. 그 자리만 확인하면 된다."),
    },
}

DEFAULT_CONFIG = {
    "locale": "auto",
    "chars": None,
    "layers": {
        "pretool": True,
        "display": True,
        "stop": True,
        "session_start": True,
        "bash": False,
    },
    "max_report": 8,
    "allow_path_substrings": [
        "/.claude/skills/",
        "/emdash-hater/",
        "/node_modules/",
        "/.git/",
    ],
    "skip_ext": [
        ".lock", ".map", ".svg", ".pdf", ".png", ".jpg", ".jpeg", ".gif",
        ".webp", ".ico", ".woff", ".woff2", ".ttf", ".zip", ".gz", ".bin",
    ],
    "code_ext": [
        ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".rs",
        ".java", ".kt", ".swift", ".c", ".h", ".cc", ".cpp", ".hpp", ".rb",
        ".php", ".sh", ".bash", ".zsh", ".sql", ".vue", ".svelte", ".scala",
    ],
}


# --------------------------------------------------------------- config

def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    for path in (PLUGIN_CONFIG, USER_CONFIG):
        loaded = _read_json(path)
        for k, v in loaded.items():
            if k == "layers" and isinstance(v, dict):
                cfg["layers"].update(v)
            elif not k.startswith("_"):
                cfg[k] = v
    apply_layer_env(cfg)
    cfg["locale"] = resolve_locale(cfg.get("locale", "auto"))
    cfg["chars"] = resolve_chars(cfg)
    return cfg



def apply_layer_env(cfg):
    """EMDASH_HATER_LAYERS="bash=1,stop=0" overrides layer toggles.

    Lets a user flip a layer for one session, and lets the test suite exercise
    a layer that ships disabled."""
    spec = os.environ.get("EMDASH_HATER_LAYERS", "")
    if not spec:
        return
    for part in spec.split(","):
        if "=" not in part:
            continue
        key, _, val = part.partition("=")
        key = key.strip()
        if key in cfg["layers"]:
            cfg["layers"][key] = val.strip() not in ("0", "false", "")


def resolve_locale(setting):
    env = os.environ.get("EMDASH_HATER_LOCALE", "").strip().lower()
    if env in LOCALES:
        return env
    if setting and setting != "auto":
        return setting if setting in LOCALES else "en"
    # The locale option from plugin.json userConfig. Claude Code's own
    # settings.json is deliberately not read: it can hold API keys, and a
    # plugin must not open a file that may contain credentials.
    opt = os.environ.get("CLAUDE_PLUGIN_OPTION_LOCALE", "").strip().lower()
    if opt in LOCALES:
        return opt
    env_lang = os.environ.get("LC_ALL") or os.environ.get("LANG") or ""
    if env_lang.lower().startswith("ko"):
        return "ko"
    return "en"


def resolve_chars(cfg):
    names = cfg.get("chars")
    if not names:
        names = LOCALES[cfg["locale"]]["chars"]
    out = []
    for n in names:
        if n in NAMED:
            out.append(NAMED[n])
        elif isinstance(n, str) and len(n) == 1:
            out.append(n)
    return out or [EM, BAR]


def msg(cfg, key, **kw):
    table = MESSAGES.get(cfg["locale"], MESSAGES["en"])
    text = table.get(key, MESSAGES["en"].get(key, key))
    return text.format(**kw) if kw else text


def layer_on(cfg, name):
    return bool(cfg.get("layers", {}).get(name, True))


def has_dash(text, cfg):
    return bool(text) and any(c in text for c in cfg["chars"])


# ------------------------------------------------------------ exemptions

def env_exempt():
    for var in ("CLAUDE_ALLOW_EMDASH", "EMDASH_HATER_OFF"):
        if os.environ.get(var, "") not in ("", "0", "false"):
            return True
    return False


def marker_exempt(start_dir):
    try:
        cur = os.path.abspath(start_dir)
    except Exception:
        return False
    home = os.path.expanduser("~")
    for _ in range(40):
        if os.path.exists(os.path.join(cur, ".claude", "allow-emdash")):
            return True
        parent = os.path.dirname(cur)
        if parent == cur or cur == home:
            break
        cur = parent
    return False


def is_exempt_path(path, cfg):
    if not path:
        return False
    p = os.path.abspath(path)
    for sub in cfg.get("allow_path_substrings", []):
        if sub in p:
            return True
    low = p.lower()
    return any(low.endswith(ext) for ext in cfg.get("skip_ext", []))


def is_code_file(path, cfg):
    if not path:
        return False
    low = path.lower()
    return any(low.endswith(ext) for ext in cfg.get("code_ext", []))


# ---------------------------------------------------------- code regions

def fenced_lines(text):
    inside, open_at = set(), None
    for i, line in enumerate(text.split("\n"), start=1):
        if line.lstrip().startswith("```"):
            if open_at is None:
                open_at = i
            else:
                inside.update(range(open_at, i + 1))
                open_at = None
    return inside


def inline_code_spans(line):
    return [(m.start(), m.end()) for m in re.finditer(r"`+[^`\n]*`+", line)]


def looks_like_comment(line):
    return line.strip().startswith(COMMENT_PREFIXES)


# -------------------------------------------------------------- analysis

class Result(object):
    def __init__(self, original, text, records):
        self.original = original
        self.text = text
        self.records = records

    @property
    def changed(self):
        return self.text != self.original

    @property
    def low(self):
        return [r for r in self.records if r["conf"] == LOW]

    @property
    def high(self):
        return [r for r in self.records if r["conf"] == HIGH]


def analyze(text, cfg, code_file=False):
    """Apply the rules. No rule adds or removes a newline, so line numbers
    stay comparable between the original and the result."""
    if not has_dash(text, cfg):
        return Result(text, text, [])

    original = text
    cls = "[" + "".join(re.escape(c) for c in cfg["chars"]) + "]"
    notcls = "[^" + "".join(re.escape(c) for c in cfg["chars"]) + r"\n]"
    rng = LOCALES[cfg["locale"]]["range"]

    fenced = fenced_lines(original)
    orig_lines = original.split("\n")
    records, touched = [], set()

    def record(pos, cur, rule, conf, reason_key):
        ln = cur.count("\n", 0, pos) + 1
        col = pos - cur.rfind("\n", 0, pos) - 1
        c, why = conf, reason_key
        if ln in fenced:
            c, why = LOW, "reason.fence"
        else:
            src = orig_lines[ln - 1] if ln - 1 < len(orig_lines) else ""
            if any(a <= col < b for a, b in inline_code_spans(src)):
                c, why = LOW, "reason.inline"
            elif code_file and not looks_like_comment(src):
                c, why = LOW, "reason.codeline"
        records.append({"line": ln, "rule": rule, "conf": c, "reason": why})
        touched.add(ln)

    def apply(pattern, repl, rule, conf, reason_key, flags=0):
        nonlocal text

        def fn(m):
            record(m.start(), text, rule, conf, reason_key)
            return repl(m)

        text = re.sub(pattern, fn, text, flags=flags)

    apply(r"(?<=\d)[ \t]*" + cls + r"[ \t]*(?=\d)",
          lambda m: rng, "range", HIGH, "reason.range")

    apply(r"(?m)^([ \t]*)" + cls + r"[ \t]*",
          lambda m: m.group(1) + "- ", "lead", HIGH, "reason.lead")

    apply(r"(?m)[ \t]*" + cls + r"[ \t]*$",
          lambda m: "", "trail", HIGH, "reason.trail")

    apply(r"[ \t]+" + cls + r"[ \t]+(" + notcls + r"{1,60})[ \t]+" + cls + r"[ \t]+",
          lambda m: " (" + m.group(1) + ") ", "paired", LOW, "reason.paired")

    apply(r"(?:[ \t]+" + cls + r"[ \t]*|" + cls + r"[ \t]+)",
          lambda m: ", ", "spaced", HIGH, "reason.spaced")

    apply(cls, lambda m: ", ", "tight", LOW, "reason.tight")

    lines = text.split("\n")
    for ln in touched:
        if ln - 1 >= len(lines):
            continue
        s = lines[ln - 1]
        s = re.sub(r",{2,}", ",", s)
        s = re.sub(r",[ \t]*,", ",", s)
        s = re.sub(r"[ \t]+,", ",", s)
        s = re.sub(r",[ \t]*([.!?,;:\)\]\}»」』】])", r"\1", s)
        s = re.sub(r"([\(\[\{«「『【])[ \t]*,[ \t]*", r"\1", s)
        s = re.sub(r"\([ \t]+", "(", s)
        s = re.sub(r"[ \t]+\)", ")", s)
        s = re.sub(r"[ \t]+$", "", s)
        lines[ln - 1] = s
    return Result(original, "\n".join(lines), records)


# ---------------------------------------------------------------- report

def build_report(result, label, cfg, line_prefix="L"):
    if not result.changed:
        return None
    orig_lines = result.original.split("\n")
    new_lines = result.text.split("\n")
    lows, highs = result.low, result.high

    out = [msg(cfg, "head", label=label, n=len(result.records)), ""]

    if highs:
        kinds = {}
        for r in highs:
            k = msg(cfg, r["reason"])
            kinds[k] = kinds.get(k, 0) + 1
        detail = ", ".join("%s %d" % (k, v) for k, v in sorted(kinds.items()))
        out.append(msg(cfg, "high", n=len(highs), detail=detail))
        out.append("")

    if not lows:
        out.append(msg(cfg, "clean"))
        out.append(msg(cfg, "clean2"))
        return "\n".join(out)

    out.append(msg(cfg, "low.intro", n=len(lows)))
    out.append(msg(cfg, "low.intro2"))
    out.append("")

    seen, shown = set(), 0
    cap = cfg.get("max_report", 8)
    for r in lows:
        ln = r["line"]
        if ln in seen:
            continue
        seen.add(ln)
        if shown >= cap:
            out.append(msg(cfg, "more", n=len(lows) - shown))
            break
        before = orig_lines[ln - 1].strip() if ln - 1 < len(orig_lines) else ""
        after = new_lines[ln - 1].strip() if ln - 1 < len(new_lines) else ""
        if len(before) > 160:
            before = before[:160] + " ..."
        if len(after) > 160:
            after = after[:160] + " ..."
        out.append("  %s%d  %s: %s" % (line_prefix, ln, msg(cfg, "lbl.orig"), before))
        out.append("        %s: %s" % (msg(cfg, "lbl.new"), after))
        out.append("        %s: %s" % (msg(cfg, "lbl.why"), msg(cfg, r["reason"])))
        shown += 1

    out.append("")
    out.append(msg(cfg, "tail"))
    return "\n".join(out)


def log(event, payload):
    try:
        os.makedirs(USER_DIR, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            rec = {"event": event}
            rec.update(payload)
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def emit(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))
    sys.stdout.flush()


def read_input():
    try:
        return json.load(sys.stdin)
    except Exception:
        return None
