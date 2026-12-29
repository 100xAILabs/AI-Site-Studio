"""Resource bounds for live editor archive processing and text replacement."""

import io
import re
import zipfile
import html

MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_UNPACKED_BYTES = 256 * 1024 * 1024
MAX_SOURCE_BYTES = 16 * 1024 * 1024
SOURCE_SUFFIXES = (".html", ".htm", ".jsx", ".js", ".css", ".tsx", ".ts", ".vue", ".svelte")
BACKEND_DATA_SUFFIXES = (
    ".mjs", ".cjs", ".json", ".py", ".php", ".rb", ".java", ".kt", ".rs", ".go", ".cs",
    ".sql", ".yaml", ".yml", ".toml", ".env", ".md",
)
IGNORED_DIRS = {"node_modules", ".git", "dist", "build", "out", ".output", ".next"}
LOCKFILE_NAMES = {
    "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "composer.lock",
    "cargo.lock", "poetry.lock", "pipfile.lock",
}
_PHONE_CHAR_RE = re.compile(r"^[+\d\s().\-\u00a0]+$")
_EMAIL_VALUE_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def is_phone_like(value: str) -> bool:
    """Return True when value looks strictly like a phone/mobile number (7-15 digits)."""
    s = str(value or "").strip()
    if not s or not _PHONE_CHAR_RE.fullmatch(s):
        return False
    digits = re.sub(r"\D", "", s)
    return 7 <= len(digits) <= 15


def is_email_like(value: str) -> bool:
    """Return True when value is a single email address."""
    return bool(_EMAIL_VALUE_RE.fullmatch(str(value or "").strip()))


def _phone_digits(value: str) -> str:
    return re.sub(r"\D", "", str(value or ""))


def replace_phone_in_code(code: str, old_phone: str, new_phone: str) -> tuple[str, int]:
    """
    Replace a phone/mobile number across HTML, JS/TS, JSON, URLs (tel:/sms:/wa.me/),
    and backend source/config files while preserving link/digit formatting.
    """
    old_digits = _phone_digits(old_phone)
    new_display = " ".join(str(new_phone or "").split()).strip()
    new_digits = _phone_digits(new_display)
    if len(old_digits) < 7 or len(new_digits) < 7 or old_digits == new_digits:
        return code, 0

    new_tel = re.sub(r"[^\d+]", "", new_display)
    new_has_plus = new_display.startswith("+")
    if new_has_plus and not new_tel.startswith("+"):
        new_tel = "+" + new_digits
    new_local = new_digits[-10:] if len(new_digits) >= 10 else new_digits

    sep = r"(?:[\s.\-()\u00a0]|&nbsp;|&#160;){0,3}"
    full_pattern_body = r"\+?" + sep.join(re.escape(ch) for ch in old_digits)
    branches = [full_pattern_body]

    old_local = ""
    if len(old_digits) >= 11 and len(old_digits) <= 13:
        old_local = old_digits[-10:]
        if old_local != old_digits:
            local_pattern_body = sep.join(re.escape(ch) for ch in old_local)
            branches.append(local_pattern_body)

    pattern = re.compile(rf"(?<![0-9A-Za-z])(?:{'|'.join(branches)})(?![0-9A-Za-z])", re.IGNORECASE)

    def _repl(match: re.Match[str]) -> str:
        raw = match.group(0)
        start = match.start()
        prefix = code[max(0, start - 36):start].lower()
        raw_digits = _phone_digits(raw)
        is_local_match = bool(old_local and raw_digits == old_local and raw_digits != old_digits)

        # WhatsApp links require digits only without '+'
        if "wa.me/" in prefix[-12:] or "whatsapp.com/send" in prefix and "phone=" in prefix[-16:]:
            return new_digits
        # tel:/sms: URIs keep compact digits (and '+' when present)
        if prefix.endswith("tel:") or prefix.endswith("sms:"):
            return new_local if (is_local_match and not raw.startswith("+") and not new_has_plus) else (new_tel if raw.startswith("+") or new_has_plus else new_digits)
        # Compact/unformatted digit literals (JS constants, JSON fields, backend strings)
        if re.fullmatch(r"\+?\d+", raw):
            if raw.startswith("+"):
                return new_tel if new_tel.startswith("+") else new_digits
            if is_local_match:
                return new_local
            return new_digits
        # Formatted display strings (HTML text, JS/Python/SQL/env quoted values)
        if is_local_match and not new_display.startswith("+") and len(new_digits) == 10:
            return new_display
        return new_display

    updated, count = pattern.subn(_repl, code)
    if count > 0 and updated != code:
        return updated, count
    return code, 0


def replace_email_in_code(code: str, old_email: str, new_email: str) -> tuple[str, int]:
    """Case-insensitive single-pass replacement for an email address across code and config files."""
    old_clean = str(old_email or "").strip()
    new_clean = str(new_email or "").strip()
    if not old_clean or not new_clean or old_clean.lower() == new_clean.lower():
        return code, 0
    pattern = re.compile(rf"(?<![A-Za-z0-9._%+\-]){re.escape(old_clean)}(?![A-Za-z0-9.\-])", re.IGNORECASE)
    updated, count = pattern.subn(lambda _m: new_clean, code)
    if count > 0 and updated != code:
        return updated, count
    return code, 0


def replace_key_text_in_code(code: str, old_text: str, new_text: str, *, word_boundary: bool = False) -> tuple[str, int]:
    """Single-pass safe replacement for key brand/address text across code and config files."""
    old_clean = str(old_text or "").strip()
    new_clean = str(new_text or "").strip()
    if not old_clean or not new_clean or old_clean == new_clean:
        return code, 0
    if word_boundary:
        pattern = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(old_clean)}(?![A-Za-z0-9_])")
    else:
        pattern = re.compile(re.escape(old_clean))
    updated, count = pattern.subn(lambda _m: new_clean, code)
    if count > 0 and updated != code:
        return updated, count
    return code, 0


def validate_editor_archive(data: bytes) -> None:
    if len(data) > MAX_ARCHIVE_BYTES:
        raise ValueError("Project archive exceeds the 64 MB editor limit.")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 3000 or sum(entry.file_size for entry in entries) > MAX_UNPACKED_BYTES:
            raise ValueError("Project archive exceeds the editor's unpacked size or file count limit.")
        source_size = 0
        for entry in entries:
            parts = entry.filename.replace("\\", "/").lower().split("/")
            if entry.flag_bits & 1:
                raise ValueError("Encrypted project archives cannot be edited.")
            if not any(part in IGNORED_DIRS for part in parts[:-1]) and parts[-1].endswith(SOURCE_SUFFIXES):
                source_size += entry.file_size
        if source_size > MAX_SOURCE_BYTES:
            raise ValueError("Project source exceeds the 16 MB editor limit.")


def replace_editor_text(code: str, old_text: str, new_text: str) -> tuple[str, bool]:
    old, new = str(old_text or "").strip(), str(new_text or "").strip()
    if not old or old == new:
        return code, False
    for before, after in ((old, new), (old.upper(), new.upper()),
                          (old.lower(), new.lower()), (old.title(), new.title())):
        if before in code:
            if not after and "<" in code and ">" in code:
                # Avoid deleting inside HTML tag names/attributes when clearing text.
                pat = re.compile(rf"(>[^<]*?){re.escape(before)}([^<]*?<)")
                updated, n_hits = pat.subn(r"\1\2", code, count=1)
                if n_hits > 0:
                    return updated, True
                continue
            return code.replace(before, after, 1), True
    if len(old.split()) < 2 or len(old) > 8000:
        return code, False
    # Normalize entities and whitespace while retaining source offsets. A plain
    # search avoids the nested regex repetitions that can stall the API.
    needle = " ".join(html.unescape(old).split())
    if not needle:
        return code, False
    for attempt, anchor in enumerate(re.finditer(re.escape(needle.split()[0]), code, re.I)):
        if attempt >= 64:
            break
        base = anchor.start()
        fragment = code[base:base + min(48000, len(needle) * 6 + 512)]
        parts, offsets, pos = [], [], 0
        tokens = re.finditer(r"<[^<>]*>|&(?:#[0-9]+|#x[0-9a-fA-F]+|[a-zA-Z][a-zA-Z0-9]+);|\s+|[^<\s&]+|.", fragment)
        for token in tokens:
            raw = token.group()
            if raw.startswith("<") and raw.endswith(">"):
                continue
            value = " " if raw.isspace() else html.unescape(raw)
            if value == " " and parts and parts[-1] == " ":
                continue
            parts.append(value)
            offsets.append((pos, pos + len(value), base + token.start(), base + token.end()))
            pos += len(value)
        match = re.search(re.escape(needle), "".join(parts), re.I)
        if not match:
            continue
        first = next((x for x in offsets if x[0] <= match.start() < x[1]), None)
        last = next((x for x in offsets if x[0] < match.end() <= x[1]), None)
        if first and last:
            start = first[2] + (match.start() - first[0] if first[1] - first[0] == first[3] - first[2] else 0)
            end = last[2] + (match.end() - last[0] if last[1] - last[0] == last[3] - last[2] else last[3] - last[2])
            inner_tags = re.findall(r"<[^<>]*>", code[start:end])
            if all(re.match(r"</?(?:strong|em|b|i|span|small|br|a)\b", tag, re.I) for tag in inner_tags):
                stack, paired = [], set()
                for index, tag in enumerate(inner_tags):
                    name = re.match(r"</?([a-z]+)", tag, re.I).group(1).lower()
                    if name == "br" or tag.endswith("/>"):
                        paired.add(index)
                    elif tag.startswith("</") and stack and stack[-1][0] == name:
                        _, opening = stack.pop()
                        paired.update((opening, index))
                    elif not tag.startswith("</"):
                        stack.append((name, index))
                boundary_tags = "".join(tag for index, tag in enumerate(inner_tags) if index not in paired)
                return code[:start] + new + boundary_tags + code[end:], True
    return code, False
