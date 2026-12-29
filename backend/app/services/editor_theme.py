"""Semantic design tokens used by both saved source and transient canvas updates."""
import re

DEFAULTS = {"--bg-canvas": "#ffffff", "--bg-surface": "#f8fafc", "--text-main": "#0f172a",
            "--text-muted": "#64748b", "--btn-primary-bg": "#4f46e5", "--btn-primary-fg": "#ffffff",
            "--btn-secondary-bg": "#f1f5f9", "--accent": "#4f46e5", "--navbar-bg": "#ffffff", "--footer-bg": "#0f172a"}
ALIASES = {"--c-primary": "--btn-primary-bg", "--color-primary": "--btn-primary-bg", "--primary": "--btn-primary-bg",
           "--primary-color": "--btn-primary-bg", "--theme-color": "--btn-primary-bg", "--cta-bg": "--btn-primary-bg",
           "--ss-cta-bg": "--btn-primary-bg", "--ss-cta-fg": "--btn-primary-fg", "--ss-header-bg": "--navbar-bg",
           "--ss-footer-bg": "--footer-bg", "--text": "--text-main", "--text-primary": "--text-main", "--muted": "--text-muted"}
MARKER = "/* Studio semantic tokens */"
_TOKEN_BLOCK_RE = re.compile(r"/\* Studio semantic tokens \*/\s*:root\s*\{[^}]*\}\s*", re.S)


def _norm_hex(value: str) -> str:
    return ("#" + "".join(c * 2 for c in value[1:]) if len(value) == 4 else value).lower()


def validate_tokens(tokens):
    result = {}
    for name, value in tokens.items():
        if name not in DEFAULTS or not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?", value):
            raise ValueError("Use a supported design role and a hexadecimal color")
        result[name] = _norm_hex(value)
    return result


def extract_theme_tokens(files: dict[str, str]) -> dict[str, str]:
    """Read current canonical semantic tokens from CSS/:root definitions in project sources."""
    current = dict(DEFAULTS)
    css_sources = sorted(
        ((p, c) for p, c in (files or {}).items()
         if isinstance(c, str) and p.lower().endswith((".css", ".html", ".htm"))),
        key=lambda item: (0 if item[0].endswith(("shell.css", "index.css")) else 1 if item[0].endswith("theme.css") else 2, item[0]),
    )
    for _, source in css_sources:
        for name, value in re.findall(r"(--[a-z-]+)\s*:\s*(#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?)", source):
            hex_val = _norm_hex(value)
            if name in current:
                current[name] = hex_val
            elif name in ALIASES:
                current[ALIASES[name]] = hex_val
    return current


def apply_theme_tokens(files: dict[str, str], updates: dict[str, str]):
    updates = validate_tokens(updates)
    result = dict(files)
    frontend = next((p.split("src/")[0] for p in files if "src/" in p and p.endswith((".jsx", ".tsx"))), None)
    token_path = frontend + "src/styles/theme.css" if frontend is not None else "assets/css/theme.css"
    current = extract_theme_tokens(files)
    existing_token_css = files.get(token_path, "")
    tracked = set(updates)
    for name in re.findall(r"(--[a-z-]+)\s*:\s*#[0-9a-fA-F]{3,6}", existing_token_css):
        if name in DEFAULTS:
            tracked.add(name)
        elif name in ALIASES:
            tracked.add(ALIASES[name])
    current.update(updates)
    declarations = [f"  {key}: {value};" for key, value in current.items()]
    declarations.extend(f"  {alias}: var({target});" for alias, target in ALIASES.items() if target in tracked)
    root_block = MARKER + "\n:root {\n" + "\n".join(declarations) + "\n}\n"
    if _TOKEN_BLOCK_RE.search(existing_token_css):
        result[token_path] = _TOKEN_BLOCK_RE.sub(lambda _m: root_block, existing_token_css, count=1)
    elif existing_token_css.strip():
        # Preserve existing keyframes, utility surfaces, and rules in theme.css instead of overwriting them.
        stripped = re.sub(r":root\s*\{[^}]*\}\s*", "", existing_token_css, count=1, flags=re.S).lstrip()
        result[token_path] = root_block + ("\n" + stripped if stripped else "")
    else:
        result[token_path] = root_block
    # Replace existing token declarations in source, not an overriding runtime patch.
    for path, source in files.items():
        if path == token_path:
            continue
        if path.endswith((".css", ".html", ".htm")):
            for alias, token in {**ALIASES, **{k: k for k in DEFAULTS}}.items():
                if token not in updates:
                    continue
                source = re.sub(re.escape(alias) + r"\s*:\s*[^;}]+", lambda m: alias + ": " + updates[token], source)
            # Migrate common literal role rules in-place while preserving specificity.
            def block(match):
                selector, body = match.group(1), match.group(2)
                low = selector.lower()
                role = ("--navbar-bg" if re.search(r"nav|header|ss-header", low) else
                        "--footer-bg" if "footer" in low else
                        "--btn-secondary-bg" if re.search(r"secondary|outline", low) else
                        "--btn-primary-bg" if re.search(r"button|\.btn|cta", low) else
                        "--bg-canvas" if re.search(r"\bbody\b|\bhtml\b", low) else
                        "--bg-surface" if re.search(r"card|panel|surface", low) else None)
                if role in updates:
                    body = re.sub(r"(?<![-\w])(background(?:-color)?)\s*:\s*[^;}]+", lambda m: m.group(1) + ": var(" + role + ")", body)
                fg = "--btn-primary-fg" if role == "--btn-primary-bg" else "--text-muted" if "muted" in low else "--text-main"
                if fg in updates and (role or re.search(r"\bh[1-6]\b|\bp\b|text|heading", low)):
                    body = re.sub(r"(?<![-\w])color\s*:\s*[^;}]+", "color: var(" + fg + ")", body)
                return selector + "{" + body + "}"
            if path.endswith(".css"):
                source = re.sub(r"([^{}]+)\{([^{}]*)\}", block, source)
            else:
                source = re.sub(r"(<style\b[^>]*>)(.*?)(</style>)", lambda m: m[1] + re.sub(r"([^{}]+)\{([^{}]*)\}", block, m[2]) + m[3], source, flags=re.S | re.I)
            result[path] = source
    if frontend is not None:
        entries = [p for p in files if p.startswith(frontend + "src/") and p.rsplit("/", 1)[-1] in ("main.jsx", "main.tsx", "index.jsx", "index.tsx", "index.js")]
        for entry in entries:
            if "./styles/theme.css" not in result[entry]:
                result[entry] = "import './styles/theme.css';\n" + result[entry]
    else:
        import posixpath
        for path in list(result):
            if path.endswith((".html", ".htm")) and "<head" in result[path].lower():
                href = posixpath.relpath(token_path, posixpath.dirname(path) or ".")
                if f'href="{href}"' not in result[path]:
                    result[path] = re.sub(r"</head>", '<link rel="stylesheet" href="' + href + '">\n</head>', result[path], count=1, flags=re.I)
    return result, current
