"""Execute generated Python only in a disposable, offline Docker sandbox."""
import io
import os
import secrets
import tarfile
from pathlib import PurePosixPath


def verify_python_health(files: dict[str, str], *, probe_script: str | None = None) -> tuple[bool, str]:
    import docker
    client = None
    container = None
    try:
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w") as tar:
            # Set ownership of the staged directory itself. A tmpfs mounted over
            # /workspace would hide files copied before container.start().
            root = tarfile.TarInfo(".")
            root.type = tarfile.DIRTYPE
            root.uid = root.gid = 1000
            root.mode = 0o755
            tar.addfile(root)
            for name, content in files.items():
                name = name.replace("\\", "/")
                if name.startswith("backend/"):
                    name = name[8:]
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts or ":" in name:
                    return False, "Unsafe generated backend path"
                if path.name.startswith(".env"):
                    continue
                data = content.encode("utf-8")
                entry = tarfile.TarInfo(name)
                entry.size = len(data)
                entry.mode = 0o644
                entry.uid = entry.gid = 1000
                tar.addfile(entry, io.BytesIO(data))
        # The trusted runtime image contains dependencies only, never platform source or secrets.
        script = """import asyncio
import httpx
from app.main import app

async def check():
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/health")
            if response.status_code in (307, 308) and response.headers.get("location") in ("/api/health/", "http://test/api/health/"):
                response = await client.get("/api/health/")
            assert response.status_code == 200, f"Health returned {response.status_code}: {response.text}"
    print("HEALTH_OK")

asyncio.run(check())
"""
        if probe_script is not None:
            script = probe_script
        client = docker.from_env(timeout=20)
        container = client.containers.create(
            os.getenv("STUDIO_PYTHON_RUNTIME_IMAGE", "site-studio-python-runtime:latest"),
            command=["python", "-B", "-c", script], working_dir="/workspace",
            network_disabled=True, user="1000:1000",
            tmpfs={"/tmp": "rw,noexec,nosuid,size=128m"},
            cap_drop=["ALL"], security_opt=["no-new-privileges:true"],
            mem_limit="512m", nano_cpus=1_000_000_000, pids_limit=64,
            environment={"DATABASE_URL": "sqlite+aiosqlite:////tmp/test.db", "SECRET_KEY": secrets.token_hex(32), "ENVIRONMENT": "test"},
        )
        container.put_archive("/workspace", archive.getvalue())
        container.start()
        result = container.wait(timeout=45)
        logs = container.logs(tail=60).decode("utf-8", errors="replace")
        return result.get("StatusCode") == 0 and "HEALTH_OK" in logs, logs[-4000:]
    except Exception as exc:
        return False, f"Isolated backend verification unavailable: {type(exc).__name__}: {exc}"
    finally:
        if container is not None:
            try:
                container.remove(force=True)
            except Exception:
                pass
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
