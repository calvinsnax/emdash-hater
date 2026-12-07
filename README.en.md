# emdash-hater

[한국어](README.md) | **English**

Sick of the em dash (&mdash;)?

One of them anywhere in your copy, your docs or your product UI and readers know a machine wrote it. It has become the signature of AI slop. And telling the model to stop using it only works when the model feels like listening.

So here is `emdash-hater`.

## A hook, not a skill

emdash-hater is a plugin built on hooks, not a skill.

A skill is loaded into context, which means the model can forget the instruction at any time. A hook is planted at a specific point in the model's behavior, so it enforces. Before a file is saved, before a reply reaches your screen, a separate process steps in and rewrites the content. The model does not get a vote.

## How it works

The idea is simple. When the model produces output, a script detects em dashes and replaces them with something appropriate.

That script clears the first pass. For the cases a mechanical replacement cannot settle, the ones that depend on context, a prepared set of rules makes the model remove the dash itself.

The second pass exists because the job an em dash is doing changes with the context. Look at these:

| What the dash was doing | Before | Final result |
| :--- | :--- | :--- |
| Introducing what follows | One problem &mdash; the cost. | One problem, the cost. |
| Insertion | The plan &mdash; revised twice &mdash; works. | The plan (revised twice) works. |
| Pairing two items | the speed&mdash;accuracy tradeoff | the speed/accuracy tradeoff (fixed by the model in the second pass) |
| Numeric range | 2020&mdash;2024 | 2020-2024 |

Sometimes the dash turns into parentheses, sometimes a slash, sometimes a hyphen. A blanket swap to a spaced hyphen or a colon does not cover it.

So the first pass scores every replacement for confidence, and anything less than certain is reported to the model along with the rule that fired, so the model resolves the dash itself.

You might ask why not skip straight to the second pass. Because then the model has to stop, judge and revise every time. A script replacing text by rule costs no tokens; the second pass does. Add that step to every single thing the model writes and you have a token bill and a bottleneck. Injecting the rule at session start comes from the same thinking: catch as much as possible at the front so this plugin does not eat your tokens.

## The four layers

| Layer | Event | What it does |
| :--- | :--- | :--- |
| Prevention | `SessionStart` | Injects the rule as context, so the rest rarely fire |
| Files | `PreToolUse` | Rewrites `Write`, `Edit`, `MultiEdit`, `NotebookEdit` content before it lands, then reports the ambiguous spots |
| Screen | `MessageDisplay` | Replaces dashes in the streaming reply, so nothing you read or copy contains one |
| Correction | `Stop` | Only when an ambiguous replacement was made, sends the turn back for a rewrite |

An optional fifth layer denies write shaped `Bash` commands that would record a dash, such as `git commit -m` or `gh pr create --body`. It ships **disabled**, because having your commits blocked is a strong opinion to force on someone. Shell strings are never rewritten automatically: quoting would break.

## Install

```
/plugin marketplace add calvinsnax/emdash-hater
/plugin install emdash-hater
```

On Claude Code 2.1.275 or later, one line does it.

```
/plugin install emdash-hater --marketplace calvinsnax/emdash-hater
```

Requires `python3` on `PATH`. Tested on macOS and Linux. Windows is not supported yet, since the hooks shell out to `python3`.

## Configure

Plugin defaults live in `config.default.json`. Do not edit that file. Put your overrides in `~/.claude/emdash-hater/config.json`, which is merged on top.

```json
{
  "locale": "auto",
  "chars": null,
  "layers": {
    "pretool": true,
    "display": true,
    "stop": true,
    "session_start": true,
    "bash": false
  },
  "max_report": 8,
  "allow_path_substrings": ["/.claude/skills/", "/fixtures/"]
}
```

`chars` takes the names `em` (U+2014), `bar` (U+2015) and `en` (U+2013). Leave it `null` to use the locale default.

## Turning it off

| Scope | How |
| :--- | :--- |
| One repository | `touch <repo>/.claude/allow-emdash` |
| One session | `EMDASH_HATER_OFF=1` |
| One layer, one session | `EMDASH_HATER_LAYERS="stop=0,bash=1"` |
| The correction layer only | `EMDASH_HATER_STOP=0` |
| Specific paths, always | `allow_path_substrings` in your config |

Skill reference directories under `~/.claude/skills/` are exempt by default, since a document about dash usage needs to contain the character it documents.

## Locale

Replacement is locale aware, resolved from `EMDASH_HATER_LOCALE`, then your config, then the plugin's `locale` option, then `LANG`.

Claude Code's own `language` setting is not used. If your system language is English but you want Korean, set the `locale` option to `ko`, either in the `/plugin` screen or from a terminal:

```
echo '{"locale":"ko"}' | claude plugin configure emdash-hater --values-stdin
```

| | English | Korean |
| :--- | :--- | :--- |
| Aside | comma | comma |
| Numeric range | `2020-2024` | `2020~2024` |
| En dash targeted | no | yes |

English leaves the en dash alone because an en dash in a range is correct typography rather than a machine tell. Korean has no such convention, so it is treated as one more tell.

The reports the hooks send to the model are written in the resolved locale too.

## Known limits

The screen layer changes the screen and nothing else. Your actual conversation record keeps the original text, and the correction layer reads that original when it decides what to do.

That creates one side effect. The screen layer processes text in pieces as it streams, so it cannot tell whether it is currently inside a code block. If a code block contains an em dash, that one gets replaced on screen too.

The saved file is fine. But copying code straight off the terminal can differ from what is actually on disk, so copy code from the file rather than the screen.

## Development

```
python3 tests/test_guard.py
```

58 checks, no dependencies. One of them enforces the invariant that no file in this repository contains a literal dash character: every one is produced with `chr()`. Without that rule the plugin could not edit its own sources.

Which is why the em dash at the top of this document is not a real character either. It is a `&mdash;` entity: visible on screen, absent from the file.

## License

MIT
