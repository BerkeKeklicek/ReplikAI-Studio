"""Game Engine Control-Tag & Placeholder Locker.

Prevents neural translators from corrupting engine control tags such as:
- Rockstar RAGE (GTA 5 / RDR 2): ~y~, ~s~, ~r~, ~b~, ~n~, ~1~, ~a~, ~INPUT_CONTEXT~, <C>, </C>, <font ...>
- Unreal Engine 4/5 & Mafia: {0}, {PlayerName}, <RichStyle>...</>, %s, %d
- Capcom RE Engine (Resident Evil): <ICON ...>, <COLOR ...>, </COLOR>, <LF>

Guarantees 100% tag survival and balanced '~' delimiters so patched games never crash or glitch HUD elements.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List


# Ordered from most specific to general so nested/compound patterns match cleanly
_TAG_PATTERN = re.compile(
    r"(?:"
    r"~[A-Za-z0-9_]+~"                         # Rockstar RAGE tags (~y~, ~s~, ~INPUT_VEH_EXIT~, ~1~)
    r"|<[^>]{1,240}>"                          # Scaleform / RE Engine / UE5 RichText tags (</>, <BoldText>, <input .../>)
    r"|\[delay:[0-9.]+\]"                      # Hangar 13 H13Lexicon subtitle timing tags ([delay:2.7])
    r"|\[(?:CINE|outdated)\]"                  # Hangar 13 cutscene / string control markers
    r"|\{[0-9A-Za-z_.:-]{1,48}\}"              # Format placeholders ({0}, {Player}, {Key:Jump})
    r"|%(?:\d+\$)?[-+0# ]*\d*(?:\.\d+)?[sdifxX]"  # printf tokens (%s, %d, %1$s, %.2f)
    r"|\\[rn]"                                 # Escaped newline sequences (\n, \r)
    r")"
)

_TOKEN_RE = re.compile(r"\[\s*\[\s*T\s*([0-9O]+)\s*\]\s*\]", re.IGNORECASE)


@dataclass(frozen=True)
class LockedText:
    masked_text: str
    tags: List[str]

    @property
    def has_translatable_words(self) -> bool:
        stripped = _TOKEN_RE.sub(" ", self.masked_text).strip()
        return any(ch.isalpha() for ch in stripped)


def lock_tags(source_text: str) -> LockedText:
    """Replaces all engine tags/placeholders with immutable [[T0]], [[T1]] tokens."""
    if not source_text:
        return LockedText(masked_text="", tags=[])

    tags: List[str] = []

    def _repl(match: re.Match) -> str:
        idx = len(tags)
        tags.append(match.group(0))
        return f"[[T{idx}]]"

    masked = _TAG_PATTERN.sub(_repl, source_text)
    return LockedText(masked_text=masked, tags=tags)


def unlock_and_verify_tags(translated_masked: str, tags: List[str], fallback_source: str = "") -> str:
    """Restores locked engine tags and enforces strict tag/delimiter integrity."""
    if not tags:
        return _ensure_even_tildes(translated_masked)

    used_indices = set()

    def _restore(match: re.Match) -> str:
        raw_digits = match.group(1).upper().replace("O", "0")
        idx = int(raw_digits)
        if 0 <= idx < len(tags):
            used_indices.add(idx)
            return tags[idx]
        return ""

    restored = _TOKEN_RE.sub(_restore, translated_masked)
    # Also clean any stray malformed brackets if neural translator split [[T0]] into [T0]
    for idx, tag in enumerate(tags):
        if idx not in used_indices:
            alt_pat = re.compile(rf"(?<!\[)\[\s*T{idx}\s*\](?!\])", re.IGNORECASE)
            if alt_pat.search(restored):
                restored = alt_pat.sub(lambda _: tag, restored, count=1)
                used_indices.add(idx)

    # Verify every original tag survived; if any critical closing/control tag was dropped by MT, re-attach safely
    missing = [tags[i] for i in range(len(tags)) if i not in used_indices]
    if missing:
        # Preserve leading tags at start and trailing/closing tags at end
        prefix_missing = []
        suffix_missing = []
        for idx in range(len(tags)):
            if idx in used_indices:
                continue
            tag = tags[idx]
            if idx == 0 and fallback_source.startswith(tag):
                prefix_missing.append(tag)
            else:
                suffix_missing.append(tag)
        if prefix_missing:
            restored = "".join(prefix_missing) + restored
        if suffix_missing:
            restored = restored + "".join(suffix_missing)

    return _ensure_even_tildes(restored)


def _ensure_even_tildes(text: str) -> str:
    """GTA 5 / RDR 2 requires balanced '~' characters; stray single '~' breaks Scaleform HUD text."""
    if text.count("~") % 2 != 0:
        # Remove any isolated tilde that is not part of a valid ~TAG~ pair
        valid_spans = [m.span() for m in re.finditer(r"~[A-Za-z0-9_]+~", text)]
        chars = []
        for i, ch in enumerate(text):
            if ch == "~" and not any(start <= i < end for start, end in valid_spans):
                continue
            chars.append(ch)
        text = "".join(chars)
    return text
