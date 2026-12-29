"""Isolated Docker runtime for generated JavaScript projects.

The API controls containers through Docker, but generated code only ever sees
its own project volume. Build containers have no network, capabilities,
credentials, or access to the Docker socket. Dependency installation can
download registry packages with lifecycle scripts disabled; the generated
build runs offline. Only the project workspace and installation cache are mounted.
"""

import asyncio
import io
import json
import logging
import os
import re
import shutil
import tarfile
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID, uuid4

from app.core.config import settings

logger = logging.getLogger(__name__)


class StudioRuntimeError(RuntimeError):
    pass


@dataclass
class RuntimeResult:
    exit_code: int
    logs: str


class StudioRuntime:
    IMAGE = "node:22-alpine"
    HELPER_IMAGE = "alpine:3.20"

    @staticmethod
    def _client():
        try:
            import docker
            client = docker.from_env(timeout=20)
            client.ping()
            return client
        except Exception as exc:
            details = str(exc).lower()
            if isinstance(exc, PermissionError) or "permission denied" in details or "access is denied" in details:
                message = (
                    "The configured isolated Docker runtime denied access. Configure DOCKER_HOST and its credentials for a "
                    "dedicated rootless runtime; host Docker sockets are intentionally not mounted into the API. No demo session was created."
                )
            else:
                message = (
                    "The isolated Docker runtime is unavailable. Configure DOCKER_HOST for a dedicated rootless runtime or "
                    "configure a remote sandbox provider. Host Docker sockets are intentionally not mounted into the API. "
                    "No demo session was created."
                )
            raise StudioRuntimeError(
                message
            ) from exc

    @staticmethod
    def volume_name(build_id: UUID | str) -> str:
        clean = re.sub(r"[^a-f0-9]", "", str(build_id).lower())[:32]
        if len(clean) < 16:
            raise StudioRuntimeError("Invalid Studio build identifier for runtime workspace.")
        return f"studio-build-{clean}"

    def _ensure_volume(self, volume_name: str) -> Any:
        client = self._client()
        try:
            volume = client.volumes.get(volume_name)
        except Exception:
            kind = "npm-cache" if volume_name == str(getattr(settings, "STUDIO_NPM_CACHE_VOLUME", "") or "").strip() else "generated-project"
            volume = client.volumes.create(name=volume_name, labels={"app": "ai-site-studio", "kind": kind})
            return volume
        else:
            return volume
        finally:
            client.close()

    @staticmethod
    def _api_container(client: Any) -> Any | None:
        """Find this API container when running under Docker Compose."""
        container_name = str(
            getattr(settings, "STUDIO_DEMO_DOCKER_CLIENT_CONTAINER", "")
            or os.environ.get("HOSTNAME", "")
        ).strip()
        if not container_name:
            return None
        try:
            return client.containers.get(container_name)
        except Exception:
            return None

    def create_workspace(self, build_id: UUID | str) -> str:
        volume_name = self.volume_name(build_id)
        self._ensure_volume(volume_name)
        return volume_name

    def ensure_demo_runtime_image(self) -> None:
        """Ensure the isolated Node image is available before a demo's timer starts."""
        client = self._client()
        try:
            try:
                client.images.get(self.IMAGE)
            except Exception as exc:
                if type(exc).__name__ != "ImageNotFound":
                    raise
                client.images.pull(self.IMAGE)
        except StudioRuntimeError:
            raise
        except Exception as exc:
            raise StudioRuntimeError(
                "The isolated demo image could not be prepared. Ensure Docker Engine is reachable and the node:22-alpine image is available."
            ) from exc
        finally:
            client.close()

    def _safe_archive(self, files: dict[str, str]) -> bytes:
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as archive:
            for path, content in files.items():
                normalized = path.replace("\\", "/").lstrip("/")
                if not normalized or any(part in {"", ".", ".."} for part in normalized.split("/")):
                    raise StudioRuntimeError(f"Unsafe generated file path: {path}")
                data = content.encode("utf-8")
                info = tarfile.TarInfo(normalized)
                info.size = len(data)
                info.mode = 0o644
                archive.addfile(info, io.BytesIO(data))
        return buffer.getvalue()

    def write_files(self, volume_name: str, files: dict[str, str]) -> None:
        client = self._client()
        helper = None
        try:
            volume = client.volumes.get(volume_name)
            helper = client.containers.run(
                self.HELPER_IMAGE,
                command=["sh", "-lc", "mkdir -p /workspace && sleep 1800"],
                volumes={volume.name: {"bind": "/workspace", "mode": "rw"}},
                network_disabled=True,
                read_only=True,
                tmpfs={"/tmp": "rw,noexec,nosuid,size=16m"},
                cap_drop=["ALL"],
                cap_add=["CHOWN"],
                security_opt=["no-new-privileges:true"],
                mem_limit="128m",
                pids_limit=32,
                detach=True,
            )
            if not helper.put_archive("/workspace", self._safe_archive(files)):
                raise StudioRuntimeError("Could not write generated source files to the project volume.")
            result = helper.exec_run(["sh", "-lc", "chown -R 1000:1000 /workspace"], user="0:0")
            if result.exit_code != 0:
                raise StudioRuntimeError("Could not set safe ownership on generated source files.")
        finally:
            if helper is not None:
                try:
                    helper.remove(force=True)
                except Exception:
                    pass
            client.close()

    def _directory_archive(self, source_dir: str | Path) -> bytes:
        """Pack project source without symlinks, caches, or prior build output."""
        root = Path(source_dir).resolve()
        if not root.is_dir():
            raise StudioRuntimeError("Project source directory is unavailable.")
        skipped = {".git", "node_modules", ".venv", "dist", "build", "out", ".next", ".output"}
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as archive:
            for path in root.rglob("*"):
                relative = path.relative_to(root)
                if any(part in skipped for part in relative.parts):
                    continue
                if path.is_symlink() or not path.is_file():
                    continue
                safe_name = PurePosixPath(*relative.parts).as_posix()
                info = tarfile.TarInfo(safe_name)
                info.size = path.stat().st_size
                info.mode = 0o644
                with path.open("rb") as source_file:
                    archive.addfile(info, source_file)
        return buffer.getvalue()

    def write_directory(self, volume_name: str, source_dir: str | Path) -> None:
        """Copy a source tree into an isolated project volume using a helper container."""
        client = self._client()
        helper = None
        try:
            volume = client.volumes.get(volume_name)
            helper = client.containers.run(
                self.HELPER_IMAGE,
                command=["sh", "-lc", "mkdir -p /workspace && sleep 1800"],
                volumes={volume.name: {"bind": "/workspace", "mode": "rw"}},
                network_disabled=True,
                read_only=True,
                tmpfs={"/tmp": "rw,noexec,nosuid,size=16m"},
                cap_drop=["ALL"],
                cap_add=["CHOWN"],
                security_opt=["no-new-privileges:true"],
                mem_limit="128m",
                pids_limit=32,
                detach=True,
            )
            if not helper.put_archive("/workspace", self._directory_archive(source_dir)):
                raise StudioRuntimeError("Could not copy project source into the isolated build workspace.")
            result = helper.exec_run(["sh", "-lc", "chown -R 1000:1000 /workspace"], user="0:0")
            if result.exit_code != 0:
                raise StudioRuntimeError("Could not set safe ownership on the isolated build workspace.")
        finally:
            if helper is not None:
                try:
                    helper.remove(force=True)
                except Exception:
                    pass
            client.close()

    def read_directory(self, volume_name: str, relative_path: str, destination: str | Path) -> None:
        """Copy a generated artifact directory out while rejecting unsafe tar entries."""
        normalized = PurePosixPath(relative_path.replace("\\", "/"))
        if normalized.is_absolute() or not normalized.parts or any(part in {"", ".", ".."} for part in normalized.parts):
            raise StudioRuntimeError("Build output path must remain inside the isolated project workspace.")

        client = self._client()
        helper = None
        target_root = Path(destination).resolve()
        target_root.mkdir(parents=True, exist_ok=True)
        try:
            volume = client.volumes.get(volume_name)
            helper = client.containers.run(
                self.HELPER_IMAGE,
                command=["sh", "-lc", "sleep 60"],
                volumes={volume.name: {"bind": "/workspace", "mode": "ro"}},
                network_disabled=True,
                read_only=True,
                tmpfs={"/tmp": "rw,noexec,nosuid,size=16m"},
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                mem_limit="128m",
                pids_limit=32,
                detach=True,
            )
            archive_parts, _ = helper.get_archive(f"/workspace/{normalized.as_posix()}")
            archive_bytes = b"".join(archive_parts)
            with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:*") as archive:
                for member in archive.getmembers():
                    if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
                        continue
                    parts = PurePosixPath(member.name).parts
                    if parts[:len(normalized.parts)] == normalized.parts:
                        parts = parts[len(normalized.parts):]
                    elif parts and parts[0] == normalized.name:
                        parts = parts[1:]
                    if not parts or any(part in {"", ".", ".."} for part in parts):
                        continue
                    output_path = target_root.joinpath(*parts).resolve()
                    if not output_path.is_relative_to(target_root):
                        raise StudioRuntimeError("Sandbox produced an unsafe build artifact path.")
                    if member.isdir():
                        output_path.mkdir(parents=True, exist_ok=True)
                        continue
                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    extracted = archive.extractfile(member)
                    if extracted is None:
                        continue
                    with extracted, output_path.open("wb") as output_file:
                        shutil.copyfileobj(extracted, output_file)
        except StudioRuntimeError:
            raise
        except Exception as exc:
            raise StudioRuntimeError(f"Could not retrieve isolated build artifacts: {type(exc).__name__}: {exc}") from exc
        finally:
            if helper is not None:
                try:
                    helper.remove(force=True)
                except Exception:
                    pass
            client.close()

    def remove_workspace(self, volume_name: str) -> None:
        client = self._client()
        try:
            volume = client.volumes.get(volume_name)
            if (volume.attrs.get("Labels") or {}).get("app") == "ai-site-studio":
                volume.remove(force=True)
        except Exception as exc:
            if type(exc).__name__ != "NotFound":
                logger.warning("Could not clean isolated Studio workspace %s: %s", volume_name, type(exc).__name__)
        finally:
            client.close()

    def run_project_build_sync(
        self,
        source_dir: str | Path,
        *,
        script_name: str = "build",
        timeout_seconds: int = 240,
        output_dir: str | None = None,
        env_vars: dict[str, str] | None = None,
    ) -> RuntimeResult:
        """Install dependencies without scripts, then build offline in a disposable sandbox."""
        if not re.fullmatch(r"[A-Za-z0-9:_-]{1,50}", script_name) or script_name.startswith("-"):
            raise StudioRuntimeError("Unsupported project build script name.")
        build_id = uuid4()
        volume_name = self.create_workspace(build_id)
        try:
            self.write_directory(volume_name, source_dir)
            logger.info("Build %s: starting npm install (lifecycle scripts disabled, timeout=%ss)", build_id, timeout_seconds)
            install_result = self.run_command(
                volume_name,
                ["npm", "install", "--prefer-offline", "--ignore-scripts", "--include=dev", "--no-audit", "--no-fund", "--progress=false"],
                timeout_seconds=timeout_seconds,
                # A cold cache must be able to fetch public registry packages; build scripts stay disabled.
                # The generated project still builds with network access disabled below.
                network_enabled=True,
                npm_cache=True,
            )
            if install_result.exit_code != 0:
                logger.warning("Build %s: npm install failed, exit_code=%s", build_id, install_result.exit_code)
                return install_result

            logger.info("Build %s: npm install passed; starting npm run %s offline", build_id, script_name)
            build_result = self.run_command(
                volume_name,
                ["npm", "run", script_name],
                timeout_seconds=timeout_seconds,
                network_enabled=False,
                extra_environment=env_vars,
            )
            combined_logs = "\n".join(part for part in (install_result.logs, build_result.logs) if part)
            result = RuntimeResult(exit_code=build_result.exit_code, logs=combined_logs)
            logger.info("Build %s: npm run %s finished, exit_code=%s", build_id, script_name, result.exit_code)
            if result.exit_code == 0 and output_dir:
                normalized_output = PurePosixPath(output_dir.replace("\\", "/"))
                source_root = Path(source_dir).resolve()
                if (
                    normalized_output.is_absolute()
                    or bool(re.match(r"^[A-Za-z]:", output_dir))
                    or not normalized_output.parts
                    or any(part in {"", ".", ".."} for part in normalized_output.parts)
                ):
                    raise StudioRuntimeError("Build output path must remain inside the project source directory.")
                output_target = source_root.joinpath(*normalized_output.parts).resolve()
                if not output_target.is_relative_to(source_root) or output_target == source_root:
                    raise StudioRuntimeError("Build output path must remain inside the project source directory.")
                shutil.rmtree(output_target, ignore_errors=True)
                self.read_directory(volume_name, normalized_output.as_posix(), output_target)
            return result
        finally:
            self.remove_workspace(volume_name)

    def run_command(
        self,
        volume_name: str,
        command: list[str],
        *,
        timeout_seconds: int,
        network_enabled: bool,
        extra_environment: dict[str, str] | None = None,
        npm_cache: bool = False,
    ) -> RuntimeResult:
        client = self._client()
        container = None
        try:
            volume = client.volumes.get(volume_name)
            command_environment = {"HOME": "/tmp", "npm_config_cache": "/tmp/npm-cache", "CI": "1"}
            mounts = {volume.name: {"bind": "/workspace", "mode": "rw"}}
            if npm_cache:
                configured_volume = str(getattr(settings, "STUDIO_NPM_CACHE_VOLUME", "") or "").strip()
                if configured_volume:
                    cache_volume = self._ensure_volume(configured_volume)
                    # Named volumes start root-owned. Only this trusted helper
                    # receives CHOWN; generated install/build commands stay uid 1000.
                    client.containers.run(
                        self.IMAGE, command=["chown", "-R", "1000:1000", "/npm-cache"],
                        user="0:0", volumes={cache_volume.name: {"bind": "/npm-cache", "mode": "rw"}},
                        network_disabled=True, read_only=True, cap_drop=["ALL"],
                        cap_add=["CHOWN", "DAC_OVERRIDE"], security_opt=["no-new-privileges:true"],
                        remove=True,
                    )
                    mounts[cache_volume.name] = {"bind": "/npm-cache", "mode": "rw"}
                else:
                    cache_path = Path(settings.NPM_CACHE_DIR).expanduser().resolve()
                    cache_path.mkdir(parents=True, exist_ok=True)
                    mounts[str(cache_path)] = {"bind": "/npm-cache", "mode": "rw"}
                command_environment["npm_config_cache"] = "/npm-cache"
            for name, value in (extra_environment or {}).items():
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(name)) and isinstance(value, str):
                    command_environment[str(name)] = value

            container = client.containers.run(
                self.IMAGE,
                command=command,
                working_dir="/workspace",
                user="1000:1000",
                environment=command_environment,
                volumes=mounts,
                network_mode="bridge" if network_enabled else None,
                network_disabled=not network_enabled,
                read_only=True,
                tmpfs={"/tmp": "rw,noexec,nosuid,size=512m"},
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                mem_limit="1536m",
                nano_cpus=1_500_000_000,
                pids_limit=128,
                detach=True,
            )
            deadline = time.monotonic() + timeout_seconds
            while time.monotonic() < deadline:
                container.reload()
                if container.status in {"exited", "dead"}:
                    break
                time.sleep(0.25)
            else:
                container.kill()
                logs = container.logs(stdout=True, stderr=True, tail=300).decode("utf-8", errors="replace")[-24000:]
                return RuntimeResult(exit_code=124, logs=f"Command timed out after {timeout_seconds}s.\n{logs}")
            result = container.wait()
            logs = container.logs(stdout=True, stderr=True, tail=300).decode("utf-8", errors="replace")[-24000:]
            return RuntimeResult(exit_code=int(result.get("StatusCode", 1)), logs=logs)
        except StudioRuntimeError:
            raise
        except Exception as exc:
            raise StudioRuntimeError(f"Sandbox command could not run: {type(exc).__name__}: {exc}") from exc
        finally:
            if container is not None:
                try:
                    container.remove(force=True)
                except Exception:
                    pass
            client.close()

    async def install_and_build(self, volume_name: str) -> RuntimeResult:
        install = await asyncio.to_thread(
            self.run_command,
            volume_name,
            ["npm", "install", "--prefer-offline", "--ignore-scripts", "--include=dev", "--no-audit", "--no-fund"],
            timeout_seconds=int(getattr(settings, "STUDIO_BUILD_TIMEOUT_SECONDS", 240)),
            network_enabled=False,
            npm_cache=True,
        )
        if install.exit_code != 0:
            return install
        build = await asyncio.to_thread(
            self.run_command,
            volume_name,
            ["npm", "run", "build"],
            timeout_seconds=int(getattr(settings, "STUDIO_BUILD_TIMEOUT_SECONDS", 240)),
            network_enabled=False,
        )
        return RuntimeResult(exit_code=build.exit_code, logs="\n".join(part for part in (install.logs, build.logs) if part))

    async def start_preview(self, volume_name: str, stack: str) -> tuple[str, int]:
        return await asyncio.to_thread(self._start_preview, volume_name, stack)

    def _start_preview(self, volume_name: str, stack: str) -> tuple[str, int]:
        client = self._client()
        try:
            volume = client.volumes.get(volume_name)
            container = client.containers.run(
                self.IMAGE,
                command=["sh", "-lc", "npm run dev"],
                working_dir="/workspace",
                user="1000:1000",
                environment={"HOME": "/tmp", "npm_config_cache": "/tmp/npm-cache", "CI": "1"},
                volumes={volume.name: {"bind": "/workspace", "mode": "rw" if stack == "fullstack-node" else "ro"}},
                ports={"5173/tcp": ("127.0.0.1", None)},
                network_mode="bridge",
                read_only=True,
                tmpfs={"/tmp": "rw,noexec,nosuid,size=512m"},
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                mem_limit="1536m",
                nano_cpus=1_000_000_000,
                pids_limit=128,
                detach=True,
                labels={"app": "ai-site-studio", "build-volume": volume.name},
            )
            container.reload()
            port_info = container.attrs.get("NetworkSettings", {}).get("Ports", {}).get("5173/tcp") or []
            if not port_info or not port_info[0].get("HostPort"):
                container.remove(force=True)
                raise StudioRuntimeError("Preview container started without a published web port.")
            return container.id, int(port_info[0]["HostPort"])
        except StudioRuntimeError:
            raise
        except Exception as exc:
            raise StudioRuntimeError(f"Could not start the private app preview: {type(exc).__name__}: {exc}") from exc
        finally:
            client.close()

    async def start_demo_preview(
        self,
        volume_name: str,
        session_token: str,
        template_id: str,
        expires_at: int,
        command: list[str],
        port: int = 5173,
        environment: dict[str, str] | None = None,
    ) -> tuple[str, int]:
        """Run one template's demo in a short-lived, isolated container."""
        return await asyncio.to_thread(
            self._start_demo_preview,
            volume_name,
            session_token,
            template_id,
            expires_at,
            command,
            port,
            environment or {},
        )

    def _start_demo_preview(
        self,
        volume_name: str,
        session_token: str,
        template_id: str,
        expires_at: int,
        command: list[str],
        port: int,
        environment: dict[str, str],
    ) -> tuple[str, int]:
        if not re.fullmatch(r"[a-f0-9]{32}", session_token) or not 1 <= int(port) <= 65535:
            raise StudioRuntimeError("Invalid demo runtime session configuration.")
        if not command or any(not isinstance(part, str) or "\x00" in part for part in command):
            raise StudioRuntimeError("Invalid demo runtime command.")

        client = self._client()
        network = None
        try:
            volume = client.volumes.get(volume_name)
            active_demos = client.containers.list(
                filters={"label": ["app=ai-site-studio", "kind=demo-preview"]},
            )
            max_concurrent = max(1, int(getattr(settings, "STUDIO_DEMO_MAX_CONCURRENT", 4)))
            if len(active_demos) >= max_concurrent:
                raise StudioRuntimeError("The live demo service has reached its concurrent session limit.")
            labels = {
                "app": "ai-site-studio",
                "kind": "demo-preview",
                "demo-session": session_token,
                "demo-template": str(template_id),
                "demo-expires": str(int(expires_at)),
                "demo-volume": volume.name,
            }
            network = client.networks.create(
                name=f"studio-demo-{session_token[:20]}",
                driver="bridge",
                internal=True,
                labels={**labels, "kind": "demo-preview-network"},
            )
            runtime_environment = {
                "HOME": "/tmp",
                "CI": "1",
                "HOST": "0.0.0.0",
                "HOSTNAME": "0.0.0.0",
                "PORT": str(port),
                **environment,
            }
            supervisor = (
                "const{spawn}=require('child_process');"
                "const command=JSON.parse(process.argv[1]);"
                "const lifetime=Number(process.argv[2])*1000;"
                "const child=spawn(command[0],command.slice(1),{stdio:'inherit',env:process.env});"
                "let stopping=false;"
                "const timer=setTimeout(()=>{stopping=true;child.kill('SIGTERM');"
                "setTimeout(()=>{try{child.kill('SIGKILL')}catch{};process.exit(0)},5000).unref()},lifetime);"
                "child.on('error',()=>process.exit(1));"
                "child.on('exit',(code)=>{clearTimeout(timer);process.exit(stopping?0:(code||0))});"
                "process.on('SIGTERM',()=>{stopping=true;child.kill('SIGTERM')});"
            )
            remaining_seconds = max(1, int(expires_at - time.time()))
            container = client.containers.run(
                self.IMAGE,
                command=["node", "-e", supervisor, json.dumps(command), str(remaining_seconds)],
                working_dir="/workspace",
                user="1000:1000",
                environment=runtime_environment,
                volumes={volume.name: {"bind": "/workspace", "mode": "rw"}},
                ports={f"{port}/tcp": ("127.0.0.1", None)},
                network=network.name,
                read_only=True,
                tmpfs={"/tmp": "rw,noexec,nosuid,size=512m"},
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                mem_limit="1536m",
                nano_cpus=1_500_000_000,
                pids_limit=96,
                detach=True,
                labels=labels,
            )
            container.reload()
            port_info = container.attrs.get("NetworkSettings", {}).get("Ports", {}).get(f"{port}/tcp") or []
            if not port_info or not port_info[0].get("HostPort"):
                container.remove(force=True)
                raise StudioRuntimeError("Demo container started without a private web port.")
            api_container = self._api_container(client)
            if api_container is not None:
                try:
                    api_container.reload()
                    connected_networks = (api_container.attrs.get("NetworkSettings", {}).get("Networks") or {})
                    if network.name not in connected_networks:
                        network.connect(api_container)
                except Exception as exc:
                    container.remove(force=True)
                    raise StudioRuntimeError("The API could not connect to the private demo network.") from exc
            return container.id, int(port_info[0]["HostPort"])
        except StudioRuntimeError:
            if network is not None:
                try:
                    network.remove()
                except Exception:
                    pass
            raise
        except Exception as exc:
            if network is not None:
                try:
                    network.remove()
                except Exception:
                    pass
            raise StudioRuntimeError(f"Could not start the isolated template demo: {type(exc).__name__}: {exc}") from exc
        finally:
            client.close()

    def demo_preview_port(self, session_token: str) -> tuple[str, int, int] | None:
        """Return a private container address, app port, and expiry for a demo token."""
        if not re.fullmatch(r"[a-f0-9]{32}", session_token or ""):
            return None
        client = self._client()
        try:
            containers = client.containers.list(
                filters={"label": ["app=ai-site-studio", "kind=demo-preview", f"demo-session={session_token}"]}
            )
            if not containers:
                return None
            container = containers[0]
            container.reload()
            if container.status != "running":
                return None
            port_info = (container.attrs.get("NetworkSettings", {}).get("Ports") or {}).get("5173/tcp") or []
            if not port_info or not port_info[0].get("HostPort"):
                return None
            network_names = (container.attrs.get("NetworkSettings", {}).get("Networks") or {})
            demo_network_name = next((name for name in network_names if name.startswith("studio-demo-")), None)
            if not demo_network_name:
                return None
            api_container = self._api_container(client)
            if api_container is not None:
                try:
                    api_container.reload()
                    api_networks = api_container.attrs.get("NetworkSettings", {}).get("Networks") or {}
                    if demo_network_name not in api_networks:
                        client.networks.get(demo_network_name).connect(api_container)
                    api_container.reload()
                    api_networks = api_container.attrs.get("NetworkSettings", {}).get("Networks") or {}
                    if not api_networks.get(demo_network_name, {}).get("IPAddress"):
                        return None
                    demo_address = network_names[demo_network_name].get("IPAddress")
                    if not demo_address:
                        return None
                    return demo_address, 5173, int(container.labels.get("demo-expires", "0"))
                except Exception:
                    return None
            return "127.0.0.1", int(port_info[0]["HostPort"]), int(container.labels.get("demo-expires", "0"))
        except Exception as exc:
            if type(exc).__name__ != "NotFound":
                logger.info("Could not locate demo runtime %s: %s", session_token[:10], type(exc).__name__)
            return None
        finally:
            client.close()

    async def stop_demo_preview(self, session_token: str) -> None:
        if not re.fullmatch(r"[a-f0-9]{32}", session_token or ""):
            return
        await asyncio.to_thread(self._stop_demo_preview, session_token)

    def _stop_demo_preview(self, session_token: str) -> None:
        client = self._client()
        try:
            filters = {"label": ["app=ai-site-studio", "kind=demo-preview", f"demo-session={session_token}"]}
            containers = client.containers.list(all=True, filters=filters)
            volume_names = set()
            for container in containers:
                labels = container.labels or {}
                if labels.get("app") == "ai-site-studio" and labels.get("demo-session") == session_token:
                    if labels.get("demo-volume"):
                        volume_names.add(labels["demo-volume"])
                    container.remove(force=True)

            networks = client.networks.list(
                filters={"label": ["app=ai-site-studio", "kind=demo-preview-network", f"demo-session={session_token}"]}
            )
            for network in networks:
                if (network.attrs.get("Labels") or {}).get("demo-session") == session_token:
                    try:
                        network.reload()
                        for container_id in list((network.attrs.get("Containers") or {}).keys()):
                            try:
                                network.disconnect(client.containers.get(container_id), force=True)
                            except Exception:
                                pass
                        network.remove()
                    except Exception:
                        pass

            for volume_name in volume_names:
                try:
                    volume = client.volumes.get(volume_name)
                    if (volume.attrs.get("Labels") or {}).get("app") == "ai-site-studio":
                        volume.remove(force=True)
                except Exception:
                    pass
        finally:
            client.close()

    def stop_all_demo_previews(self) -> int:
        """Stop labeled demo containers left behind by an API restart."""
        client = self._client()
        try:
            containers = client.containers.list(
                all=True,
                filters={"label": ["app=ai-site-studio", "kind=demo-preview"]},
            )
            tokens = {
                (container.labels or {}).get("demo-session")
                for container in containers
                if (container.labels or {}).get("demo-session")
            }
        finally:
            client.close()
        for token in tokens:
            self._stop_demo_preview(token)
        return len(tokens)

    def stop_expired_demo_previews(self) -> int:
        """Reap containers and workspaces whose five-minute demo lifetime elapsed."""
        client = self._client()
        now = int(time.time())
        try:
            containers = client.containers.list(
                all=True,
                filters={"label": ["app=ai-site-studio", "kind=demo-preview"]},
            )
            tokens = set()
            for container in containers:
                labels = container.labels or {}
                token = labels.get("demo-session")
                try:
                    expires_at = int(labels.get("demo-expires", "0"))
                except (TypeError, ValueError):
                    continue
                if token and expires_at <= now:
                    tokens.add(token)
        finally:
            client.close()
        for token in tokens:
            self._stop_demo_preview(token)
        return len(tokens)

    async def stop_preview(self, container_id: str) -> None:
        if not container_id:
            return
        await asyncio.to_thread(self._stop_preview, container_id)

    def _stop_preview(self, container_id: str) -> None:
        client = self._client()
        try:
            container = client.containers.get(container_id)
            labels = container.labels or {}
            if labels.get("app") != "ai-site-studio":
                raise StudioRuntimeError("Refusing to stop a container not created by Studio.")
            container.remove(force=True)
        except Exception as exc:
            if type(exc).__name__ != "NotFound":
                logger.info("Could not stop Studio preview container %s: %s", container_id[:12], type(exc).__name__)
        finally:
            client.close()


studio_runtime = StudioRuntime()
