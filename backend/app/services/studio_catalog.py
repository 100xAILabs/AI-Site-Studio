"""Generated-project provenance is verified from builds and owned ancestry."""
from sqlalchemy import select

from app.models.template import Template, TemplateStatus
from app.models.studio_build import StudioBuild


async def generated_project_kind(db, template, user_id):
    current = template
    visited = set()
    while current and current.id not in visited and len(visited) < 100:
        if current.seller_id != user_id:
            return None
        visited.add(current.id)
        build = await db.scalar(select(StudioBuild.id).where(
            StudioBuild.template_id == current.id,
            StudioBuild.user_id == user_id,
            StudioBuild.status.in_(["completed", "needs_attention"]),
        ).limit(1))
        if build or getattr(current, "template_origin", None) == "studio":
            return "edited" if template.forked_from_template_id else "raw"
        if not current.forked_from_template_id:
            return None
        current = await db.get(Template, current.forked_from_template_id)
    return None


def can_list_project(template):
    return (not template.is_deleted and not template.is_marketplace
            and template.status in (TemplateStatus.DRAFT, TemplateStatus.REJECTED))
