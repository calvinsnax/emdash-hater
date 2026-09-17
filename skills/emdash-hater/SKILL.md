---
name: emdash-hater
description: Choose the right replacement when a dash character would have been used. Use when writing or editing prose, documentation, commit messages or PR bodies, and whenever an emdash-hater hook reports that a replacement may have misread the intent.
---

# Choosing punctuation instead of a dash

The hooks in this plugin remove dash characters mechanically. A rule cannot
read intent, so it reports the spots it was unsure about. This skill is how you
decide whether the replacement it picked was right.

## What the dash was actually doing

Find the function first, then pick the punctuation. The same character does six
different jobs.

| Function | Example shape | Replacement |
| :--- | :--- | :--- |
| Aside or afterthought | `the plan works, mostly` | comma |
| Insertion inside a sentence | `the plan (revised twice) works` | parentheses |
| Introducing what follows | `one problem: the cost` | colon |
| Two items held together | `the speed/accuracy tradeoff` | slash, or a conjunction |
| Numeric or date range | `2020-2024`, `pages 12 to 15` | hyphen, or the word `to` |
| List marker or attribution | `- Ursula Le Guin` | hyphen |

## Reading the hook report

Confident replacements are counted, not listed. Leave them alone.

Ambiguous ones are listed with the original line, the replacement, and the rule
that fired. Two rules produce most of them.

**Paired aside read as parentheses.** The rule saw two dashes on one line and
wrapped the text between them. That is usually right, but sometimes the two
dashes were doing unrelated jobs and the parentheses are nonsense. Read the
sentence aloud. If the wrapped part can be lifted out without damage, keep it.

**Tight dash read as a comma.** A dash with no spaces around it is often not an
aside at all. It frequently joins two items (`speed/accuracy`), marks a range,
or stands in for a conjunction. A comma is the safe default and the wrong answer
more often than any other rule here. Check these first.

## Writing so the hooks never fire

The dash is usually a symptom, not the problem. Reaching for one often means a
sentence is carrying two ideas that would be clearer apart.

Before replacing the punctuation, try ending the sentence and starting another.
That resolves more cases cleanly than any substitution, and it is why prose
written without dashes tends to read tighter rather than merely different.

## Language

Replacements are locale aware. Korean uses a wave dash for numeric ranges and
targets the en dash as well, since Korean typography has no legitimate use for
it. English leaves the en dash alone, because an en dash in a range is correct
typography rather than a machine tell.
