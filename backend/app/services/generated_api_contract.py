"""Read literal FastAPI router contracts without importing generated code."""
import ast
import re


def _model_name_key(name: str) -> str:
    """Normalize simple singular/plural model names, preserving schema suffixes."""
    match = re.fullmatch(r"(.+?)(Create|Update|Response|Read|Base)?", name)
    stem, suffix = match.group(1), match.group(2) or ""
    if stem.endswith("ies"):
        stem = stem[:-3] + "y"
    elif stem.endswith("s") and not stem.endswith(("ss", "us", "is")):
        stem = stem[:-1]
    return stem + suffix


def reconcile_model_imports(files: dict[str, str]):
    """Repair only unique singular/plural imports from generated models and schemas."""
    exports = {}
    for path, code in files.items():
        normalized = path.replace("\\", "/")
        module = next((m for m in ("models", "schemas") if normalized.endswith(f"app/{m}.py")), None)
        if not module:
            continue
        try:
            tree = ast.parse(code)
        except SyntaxError:
            continue
        names = set()
        for node in tree.body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                names.add(node.name)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update(alias.asname or alias.name for alias in node.names)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names.update(target.id for target in targets if isinstance(target, ast.Name))
        exports[f"app.{module}"] = names

    repaired, fixes, issues = dict(files), [], []
    for path, code in files.items():
        if not path.endswith(".py"):
            continue
        try:
            tree = ast.parse(code)
        except SyntaxError:
            continue
        raw = code.encode("utf-8")
        lines = raw.splitlines(keepends=True)
        starts = [0]
        for line in lines:
            starts.append(starts[-1] + len(line))
        edits = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or node.level or node.module not in exports:
                continue
            available = exports[node.module]
            if "*" in available:
                continue
            for alias in node.names:
                if alias.name == "*" or alias.name in available:
                    continue
                matches = [name for name in available if _model_name_key(name) == _model_name_key(alias.name)]
                if len(matches) != 1:
                    issues.append({"file": path, "message": f"{node.module} does not export {alias.name}."})
                    continue
                target = matches[0]
                replacement = f"{target} as {alias.asname or alias.name}".encode("utf-8")
                start = starts[alias.lineno - 1] + alias.col_offset
                end = starts[alias.end_lineno - 1] + alias.end_col_offset
                edits.append((start, end, replacement))
                fixes.append({"file": path, "fix": f"Imported {target} as {alias.asname or alias.name}."})
        for start, end, replacement in sorted(edits, reverse=True):
            raw = raw[:start] + replacement + raw[end:]
        if edits:
            repaired[path] = raw.decode("utf-8")
    return repaired, fixes, issues


def backend_dependency_issues(files: dict[str, str]):
    """Check common runtime imports against the generated requirements file."""
    req = next((code for path, code in files.items()
                if path.replace("\\", "/").endswith("requirements.txt")), None)
    if req is None:
        return [{"file": "requirements.txt", "message": "Backend requirements.txt is missing."}]
    normalize = lambda name: re.sub(r"[-_.]+", "-", name.lower())
    declared = set()
    for line in req.splitlines():
        match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9_.-]*)", line)
        if match:
            declared.add(normalize(match.group(1)))
    packages = {
        "fastapi": "fastapi", "sqlalchemy": "sqlalchemy", "pydantic": "pydantic",
        "pydantic_settings": "pydantic-settings", "jwt": "pyjwt", "jose": "python-jose",
        "passlib": "passlib", "asyncpg": "asyncpg", "aiosqlite": "aiosqlite",
        "httpx": "httpx", "dotenv": "python-dotenv", "multipart": "python-multipart",
        "stripe": "stripe",
    }
    issues = []
    for path, code in files.items():
        if not path.endswith(".py") or any(p in ("tests", "test") for p in path.replace("\\", "/").split("/")):
            continue
        try:
            tree = ast.parse(code)
        except SyntaxError:
            continue
        required = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                required.update(packages.get(a.name.split(".")[0]) for a in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                required.add(packages.get(node.module.split(".")[0]))
            elif isinstance(node, ast.Name) and node.id == "EmailStr":
                required.add("email-validator")
        for package in sorted(p for p in required if p and normalize(p) not in declared):
            issues.append({"file": path, "message": f"Runtime dependency {package} is missing from requirements.txt."})
    return issues


def backend_security_issues(files: dict[str, str]):
    """Flag obvious hardcoded signing keys and placeholder login responses."""
    issues = []
    for path, code in files.items():
        if not path.endswith(".py"):
            continue
        try:
            tree = ast.parse(code)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(isinstance(t, ast.Name) and t.id.upper() in {"SECRET_KEY", "JWT_SECRET", "JWT_SECRET_KEY"}
                       for t in targets) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    issues.append({"file": path, "message": "Signing key is hardcoded. Load it from secure configuration."})
            if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
                for key, value in zip(node.value.keys, node.value.values):
                    if (isinstance(key, ast.Constant) and key.value == "access_token"
                            and isinstance(value, ast.Constant) and value.value in ("token", "test", "dummy")):
                        issues.append({"file": path, "message": "Login returns a placeholder access token."})
    return issues


def fastapi_routes(files):
    modules = {}
    for path, code in files.items():
        if not path.endswith(".py"):
            continue
        name = path.replace("\\", "/").removeprefix("backend/")[:-3].replace("/", ".")
        try:
            modules[name] = ast.parse(code)
        except (SyntaxError, TypeError):
            continue
    nodes, mounts, applications = {}, [], set()
    for module, tree in modules.items():
        imports = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    imports[alias.asname or alias.name] = f"{node.module}.{alias.name}"

        def ref(expr):
            if isinstance(expr, ast.Name):
                return imports.get(expr.id, f"{module}.{expr.id}")
            if isinstance(expr, ast.Attribute):
                return f"{ref(expr.value)}.{expr.attr}"
            return ""

        def literal(expr):
            return expr.value if isinstance(expr, ast.Constant) and isinstance(expr.value, str) else ""

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                kind = ref(node.value.func).split(".")[-1]
                if kind in ("FastAPI", "APIRouter"):
                    prefix = next((literal(k.value) for k in node.value.keywords if k.arg == "prefix"), "")
                    for target in node.targets:
                        key = ref(target)
                        nodes[key] = (prefix, [])
                        if kind == "FastAPI":
                            applications.add(key)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or not node.args:
                continue
            owner, method = ref(node.func.value), node.func.attr
            if method == "include_router":
                prefix = next((literal(k.value) for k in node.keywords if k.arg == "prefix"), "")
                mounts.append((owner, ref(node.args[0]), prefix))
            elif method in {"get", "post", "put", "patch", "delete", "head", "options"} and owner in nodes:
                nodes[owner][1].append((method.upper(), literal(node.args[0])))
    result = set()

    def visit(key, prefix="", seen=frozenset()):
        if key in seen or key not in nodes:
            return
        local, routes = nodes[key]
        base = prefix + local
        result.update((method, (base + path).rstrip("/") or "/") for method, path in routes)
        for owner, child, mount in mounts:
            if owner == key:
                visit(child, base + mount, seen | {key})
    for app in applications:
        visit(app)
    return result
