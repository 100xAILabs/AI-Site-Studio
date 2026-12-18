"""Resource bounds for live editor archive processing and text replacement."""

import io
import re
import zipfile
import html

MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_UNPACKED_BYTES = 256 * 1024 * 1024
MAX_SOURCE_BYTES = 16 * 1024 * 1024
SOURCE_SUFFIXES = (".html", ".htm", ".jsx", ".js", ".css", ".tsx", ".ts", ".vue", ".svelte")
IGNORED_DIRS = {"node_modules", ".git", "dist", "build", "out", ".output", ".next"}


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
    if not old or not new or old == new:
        return code, False
    for before, after in ((old, new), (old.upper(), new.upper()),
                          (old.lower(), new.lower()), (old.title(), new.title())):
        if before in code:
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
