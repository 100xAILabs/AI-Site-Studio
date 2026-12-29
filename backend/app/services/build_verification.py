"""Fail closed before publishing a generated framework artifact."""


def require_verified_framework_build(
    audit: dict,
    *,
    has_frontend: bool,
    has_backend: bool,
    require_runtime_probe: bool = True,
) -> None:
    missing = []
    if has_frontend and audit.get("final_frontend_build_verified") is not True:
        missing.append("final frontend production build")
    if has_backend:
        if audit.get("final_backend_build_verified") is not True:
            missing.append("final backend build")
        if require_runtime_probe and audit.get("backend_runtime_verified") is not True:
            missing.append("backend startup and health probe")
    if not missing and audit.get("passed") is not True:
        missing.append("final release checks")
    if missing:
        raise RuntimeError(
            "Generated project is not ready: " + ", ".join(missing)
            + " did not pass. No project was published. Repair the reported errors or restore the build runtime and retry."
        )
