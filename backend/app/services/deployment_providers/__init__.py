"""
Deployment Providers Package.
"""

from app.services.deployment_providers.base import DeploymentProvider, DeploymentTarget
from app.services.deployment_providers.local_provider import LocalDeploymentProvider, local_deployment_provider
from app.services.deployment_providers.docker_provider import DockerDeploymentProvider, docker_deployment_provider


def get_deployment_provider(provider: str):
    provider = (provider or "local").strip().lower()
    if provider in ("local", "cloudflare", "netlify"):
        return local_deployment_provider
    if provider in ("docker", "container", "fullstack"):
        return docker_deployment_provider
    raise ValueError(f"Unsupported deployment provider '{provider}'. Choose 'local' or 'docker'.")


__all__ = [
    "DeploymentProvider",
    "DeploymentTarget",
    "LocalDeploymentProvider",
    "local_deployment_provider",
    "DockerDeploymentProvider",
    "docker_deployment_provider",
    "get_deployment_provider",
]
