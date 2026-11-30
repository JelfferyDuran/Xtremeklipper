# 🛡️ CONTENT RULES — The Standing Law of This Pipeline

Set by the owner, Nov 29, 2026. These rules outrank virality, always.

## The rule in one line

**Funny and viral, but clean.** Nothing that disrespects the audience,
the owner's wife, or the family watching at home.

## Specifically banned from output

1. **Woman-centered clips** — a woman as the subject/focus of the moment
   (the owner respects his wife; this is her rule and his word).
2. **Sensual scenes** — suggestive framing, dancing, body focus.
3. **Seductive messages** — flirting, piropos, insinuations, come-ons,
   whether spoken by participants or written in captions/hooks.

## How the filter enforces it (`src/detect.py`)

- **HARD_BLOCK patterns** (explicit terms) → window is `REJECTED`.
- **SEDUCTIVE patterns** ("qué rica", "mamacita", "estás buena", coqueteo…)
  → window is `REJECTED`, tagged `seductive:<pattern>`.
- **WOMAN_FOCUS patterns** (mujer, ella, la tipa, morena…) — one flag sends
  the window to `REVIEW`; two or more → `REJECTED`.
- **Per-segment censor marks** — inside any kept window, individual
  transcript segments matching hard/seductive patterns are listed in
  `censor_segments`; the render stage **cuts those seconds out**.

## Design philosophy

- **False rejects are acceptable; false passes are not.** The filter is
  deliberately conservative (it will occasionally reject a harmless window
  because a pattern matched inside an innocent word — that's fine).
- The filter is a **first** line of defense. The owner's approval tap is
  the second. Neither replaces the other.
- Pattern lists are living documents: when the owner flags a miss, add the
  pattern the same day and note it in the changelog of this file.

## Proven

Nov 29, 2026, on the 41-minute Rony/Edward test broadcast, the filter
rejected the exact "policía" window the owner later ordered taken down on
sight, and passed the Chucky 30 mock-trial windows as `CLEAN`.

## Changelog

- 2026-11-29 — Rules created (owner's takedown order). SEDUCTIVE list and
  per-segment censor marks added the same day on the owner's extension:
  "censor any sensual scene or seductive message that could disrespect
  the audience."
