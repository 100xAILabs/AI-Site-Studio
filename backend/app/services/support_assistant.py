"""
Context-aware AI Support Concierge service for AI Site Studio.

Combines real marketplace & account read-only context with LLM generation and a
deterministic Site Studio knowledge fallback so buyers, creators, and visitors
always get fast, accurate, actionable help with zero downtime.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from sqlalchemy import select, func, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.deployment import Deployment, Domain
from app.models.order import Order
from app.models.template import Template, TemplateStatus
from app.models.user import User
from app.services.ai_service import robust_json_loads

logger = logging.getLogger(__name__)

_SAFE_ROUTE_PREFIXES = (
    "/",
    "/marketplace",
    "/studio",
    "/pricing",
    "/purchases",
    "/dashboard",
    "/creator",
    "/domains",
    "/deployments",
    "/about",
    "/contact",
    "/sign-in",
)

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "best", "build", "buy", "can",
    "could", "do", "does", "find", "for", "from", "get", "have", "help", "how",
    "i", "in", "is", "it", "looking", "me", "my", "need", "of", "on", "or",
    "please", "recommend", "search", "show", "site", "some", "studio", "template",
    "templates", "that", "the", "this", "to", "want", "website", "what", "where",
    "which", "with", "would", "you", "your",
}

_ROUTE_LABELS = (
    ("/creator/setup", "Creator Storefront & Payout Setup"),
    ("/creator/", "Creator Storefront"),
    ("/marketplace/", "Template Details"),
    ("/marketplace", "Template Marketplace"),
    ("/studio/deploy", "Cloud Deployment Setup"),
    ("/studio", "AI Website Studio"),
    ("/dashboard", "Account & Hosting Dashboard"),
    ("/purchases", "Purchased Templates & Licenses"),
    ("/domains/buy", "Custom Domain Registration"),
    ("/deployments", "Website Deployments"),
    ("/pricing", "Plans & Pricing"),
    ("/checkout", "Checkout"),
    ("/contact", "Contact Support"),
)


def _describe_route(path: Optional[str]) -> str:
    clean = str(path or "/").strip()
    for prefix, label in _ROUTE_LABELS:
        if clean.startswith(prefix):
            return f"{label} ({clean})"
    return f"Site Studio ({clean})"


def _sanitize_actions(actions: Any) -> List[Dict[str, str]]:
    if not isinstance(actions, list):
        return []
    cleaned: List[Dict[str, str]] = []
    seen_hrefs: set[str] = set()
    for item in actions:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()[:48]
        href = str(item.get("href") or "").strip()
        if not label or not href or not href.startswith("/"):
            continue
        if not any(href == p or href.startswith(p) for p in _SAFE_ROUTE_PREFIXES):
            continue
        if href in seen_hrefs:
            continue
        seen_hrefs.add(href)
        cleaned.append({"label": label, "href": href})
        if len(cleaned) >= 3:
            break
    return cleaned


def _extract_keywords(message: str) -> List[str]:
    tokens = re.findall(r"[a-z0-9]+", message.lower())
    return [t for t in tokens if len(t) >= 3 and t not in _STOPWORDS][:6]


def _should_search_templates(message: str) -> bool:
    lower = message.lower()
    return any(
        term in lower
        for term in (
            "template", "find", "recommend", "suggest", "theme", "saas",
            "portfolio", "ecommerce", "agency", "landing", "restaurant",
            "react", "next", "vue", "html", "tailwind", "browse", "design",
        )
    )


async def collect_support_context(
    db: AsyncSession,
    current_user: Optional[User],
    message: str,
    current_path: Optional[str],
) -> Dict[str, Any]:
    """Gather safe, read-only user and catalog context for the support prompt."""
    ctx: Dict[str, Any] = {
        "page": _describe_route(current_path),
        "authenticated": bool(current_user),
        "user_summary": None,
        "suggested_templates": [],
    }

    try:
        if _should_search_templates(message):
            keywords = _extract_keywords(message)
            base_filter = (
                Template.status.in_([TemplateStatus.PUBLISHED, TemplateStatus.APPROVED]),
                Template.is_deleted.is_(False),
                Template.is_marketplace.is_(True),
            )
            matched: List[Template] = []
            if keywords:
                kw_clauses = []
                for kw in keywords[:4]:
                    like = f"%{kw}%"
                    kw_clauses.append(
                        or_(
                            Template.title.ilike(like),
                            Template.short_description.ilike(like),
                            Template.industry.ilike(like),
                        )
                    )
                stmt = (
                    select(Template)
                    .where(*base_filter, or_(*kw_clauses))
                    .order_by(Template.is_featured.desc(), Template.downloads_count.desc())
                    .limit(3)
                )
                matched = list((await db.execute(stmt)).scalars().all())

            if not matched:
                stmt = (
                    select(Template)
                    .where(*base_filter)
                    .order_by(Template.is_featured.desc(), Template.downloads_count.desc())
                    .limit(3)
                )
                matched = list((await db.execute(stmt)).scalars().all())

            ctx["suggested_templates"] = [
                {
                    "title": t.title,
                    "slug": t.slug,
                    "price": float(t.price or 0),
                    "framework": t.framework.value if hasattr(t.framework, "value") else (t.framework or "Web"),
                    "thumbnail_url": t.thumbnail_url,
                    "url": f"/marketplace/{t.slug}",
                }
                for t in matched
            ]

        if current_user:
            orders_count = await db.scalar(
                select(func.count()).select_from(Order).where(Order.user_id == current_user.id)
            ) or 0
            latest_order = await db.scalar(
                select(Order).where(Order.user_id == current_user.id).order_by(desc(Order.created_at)).limit(1)
            )
            deployments_count = await db.scalar(
                select(func.count()).select_from(Deployment).where(Deployment.user_id == current_user.id)
            ) or 0
            domains_res = await db.execute(
                select(Domain.domain, Domain.verification_status)
                .where(Domain.user_id == current_user.id)
                .order_by(desc(Domain.created_at))
                .limit(3)
            )
            domains = [{"domain": d, "status": s} for d, s in domains_res.all()]

            ctx["user_summary"] = {
                "name": current_user.full_name or current_user.username or "Member",
                "tier": str(current_user.subscription_tier or "free"),
                "ai_credits": int(getattr(current_user, "ai_credits", 0) or 0),
                "can_sell_templates": bool(current_user.can_retail_templates),
                "creator_store_slug": current_user.creator_store_slug,
                "is_payout_ready": bool(current_user.is_payout_setup_completed),
                "orders_count": int(orders_count),
                "latest_order": (
                    {
                        "order_number": latest_order.order_number,
                        "status": latest_order.status.value if hasattr(latest_order.status, "value") else str(latest_order.status),
                        "total": float(latest_order.total or 0),
                    }
                    if latest_order
                    else None
                ),
                "deployments_count": int(deployments_count),
                "domains": domains,
            }
    except Exception as ctx_exc:
        logger.warning("Support assistant context collection fallback triggered: %s", ctx_exc)

    return ctx


def _build_deterministic_reply(
    message: str,
    context: Dict[str, Any],
    current_path: Optional[str],
) -> Dict[str, Any]:
    """Guaranteed high-quality fallback response when an external LLM is unavailable."""
    lower = message.lower()
    user_info = context.get("user_summary") or {}
    templates = context.get("suggested_templates") or []

    if any(k in lower for k in ("domain", "dns", "txt", "cname", "ssl", "route", "godaddy")):
        domains = user_info.get("domains") or []
        pending = next((d["domain"] for d in domains if d["status"] != "verified"), None)
        domain_note = f" Your domain {pending} is currently waiting for DNS verification." if pending else ""
        return {
            "reply": (
                f"To verify a custom domain in Site Studio, open Dashboard → My Websites → Connect Domain.{domain_note} "
                "Add the TXT record (`_studio-challenge`), an `@` A record pointing to our edge IP (`149.28.243.12`), and a `www` CNAME (`site-studio.live`), then click Verify & Link Domain once DNS propagates."
            ),
            "spoken_summary": "Open My Websites in your Dashboard, add the TXT, A, and CNAME records from Connect Domain, then click Verify and Link Domain.",
            "category": "domains",
            "actions": [
                {"label": "Open My Websites", "href": "/dashboard?tab=websites"},
                {"label": "Buy Custom Domain", "href": "/domains/buy"},
            ],
            "follow_ups": ["Check my DNS records", "Register a new domain"],
        }

    if any(k in lower for k in ("storefront", "creator", "slug", "stripe", "razorpay", "payout", "sell")):
        slug = user_info.get("creator_store_slug")
        payout_state = (
            f"Your storefront is live at /creator/{slug}."
            if slug
            else "You can launch your dedicated storefront under /creator/setup."
        )
        return {
            "reply": (
                f"{payout_state} In Creator Setup, connect Razorpay (Bank + IFSC or UPI VPA) or Stripe Connect (existing acct_... ID or Stripe Payment Link). "
                "Whenever you update your storefront slug to a new URL, the previous link is automatically deactivated right away."
            ),
            "spoken_summary": f"{payout_state} Configure Razorpay or Stripe under Creator Setup to start selling.",
            "category": "storefront",
            "actions": [
                {"label": "Creator Setup", "href": "/creator/setup"},
                {"label": "View Storefront", "href": f"/creator/{slug}"} if slug else {"label": "See Plans", "href": "/pricing"},
            ],
            "follow_ups": ["Connect Razorpay payouts", "How do custom slugs work?"],
        }

    if any(k in lower for k in ("order", "purchase", "download", "zip", "license", "receipt", "refund")):
        latest = user_info.get("latest_order")
        order_note = (
            f" Your latest order is {latest['order_number']} ({latest['status']})."
            if latest
            else ""
        )
        return {
            "reply": (
                f"All completed template orders include instant full source ZIP downloads and commercial license keys.{order_note} "
                "Visit Purchases to download source code packages or open Studio Deploy to launch a template to live cloud hosting."
            ),
            "spoken_summary": f"You can download full source ZIPs and manage licenses inside your Purchases page.{order_note}",
            "category": "billing",
            "actions": [
                {"label": "Open Purchases", "href": "/purchases"},
                {"label": "Orders & Receipts", "href": "/dashboard?tab=orders"},
            ],
            "follow_ups": ["Deploy a purchased template", "Contact human support"],
        }

    if any(k in lower for k in ("price", "pricing", "plan", "extreme", "credit", "pro", "subscribe", "upgrade")):
        tier = user_info.get("tier", "free")
        return {
            "reply": (
                f"Your current plan is {tier.title()}. Site Studio offers AI Website Studio customization, marketplace licensing, and Extreme Creator access ($50/mo) for selling templates on your own branded storefront with multi-gateway checkout."
            ),
            "spoken_summary": f"You are currently on the {tier} plan. Check Pricing to compare AI credits and Extreme Creator storefront benefits.",
            "category": "billing",
            "actions": [
                {"label": "Compare Plans", "href": "/pricing"},
                {"label": "Browse Marketplace", "href": "/marketplace"},
            ],
            "follow_ups": ["What does Extreme include?", "Check my remaining credits"],
        }

    if templates:
        names = ", ".join(t["title"] for t in templates[:3])
        return {
            "reply": (
                f"Here are top templates matching your request: {names}. Click any card below to inspect live responsive previews, stack architecture, and licensing."
            ),
            "spoken_summary": f"I found {len(templates)} matching marketplace templates including {templates[0]['title']}.",
            "category": "marketplace",
            "actions": [{"label": "Browse Marketplace", "href": "/marketplace"}],
            "follow_ups": ["Open AI Studio personalizer", "Compare framework options"],
        }

    default_actions = [{"label": "Browse Marketplace", "href": "/marketplace"}, {"label": "Open AI Studio", "href": "/studio"}]
    if str(current_path or "").startswith("/creator"):
        default_actions = [{"label": "Creator Setup", "href": "/creator/setup"}, {"label": "Browse Marketplace", "href": "/marketplace"}]

    return {
        "reply": (
            "I can help you discover and preview templates, personalize copy & styling in AI Studio, deploy websites, verify custom domains, or configure Creator Storefronts & payouts. What are you working on today?"
        ),
        "spoken_summary": "I can help with templates, AI Studio customization, domains, or Creator Storefronts. How can I assist you?",
        "category": "general",
        "actions": default_actions,
        "follow_ups": ["Recommend a template", "Verify custom domain DNS", "Set up Creator Storefront"],
    }


async def generate_support_response(
    *,
    db: AsyncSession,
    ai_service: Any,
    message: str,
    history: Optional[List[Dict[str, str]]] = None,
    current_path: Optional[str] = None,
    page_title: Optional[str] = None,
    current_user: Optional[User] = None,
) -> Dict[str, Any]:
    """Produce a grounded, structured support response with safe live context."""
    context = await collect_support_context(db, current_user, message, current_path)
    suggested_templates = context.get("suggested_templates") or []

    trimmed_history = []
    for turn in (history or [])[-8:]:
        role = "User" if str(turn.get("role", "")).lower() == "user" else "Concierge"
        content = str(turn.get("content") or "").strip()[:400]
        if content:
            trimmed_history.append(f"{role}: {content}")

    history_block = "\n".join(trimmed_history) if trimmed_history else "(New conversation)"
    user_block = context["user_summary"] or "Visitor (not signed in)"
    tpl_block = (
        [{"title": t["title"], "framework": t["framework"], "price": t["price"], "url": t["url"]} for t in suggested_templates]
        if suggested_templates
        else "None queried"
    )

    prompt = f"""You are the official Support AI Concierge for AI Site Studio — a website template marketplace, live AI Studio customizer, cloud hosting/custom-domain platform, and Extreme Creator storefront platform.

Active Page: {context['page']} (Title: {page_title or 'AI Site Studio'})
User Account Context: {user_block}
Matching Marketplace Templates: {tpl_block}

Platform Knowledge:
- Marketplace (/marketplace): Semantic search & framework filtering (React, Next.js, Vue, Astro, HTML/Tailwind), live iframe previews, commercial source code ZIP downloads.
- AI Studio (/studio): Personalize templates with AI copywriting, palette/font adjustments, live preview & deployment (/studio/deploy).
- Dashboard (/dashboard): Manage Purchased Templates, Customized Files, Live Websites, Custom Domains (TXT `_studio-challenge`, `@` A `149.28.243.12`, `www` CNAME `site-studio.live`), Deployments, and Orders.
- Domains (/domains/buy): Register domains and auto-configure DNS + instant SSL.
- Creator Storefronts (/creator/setup): Extreme Plan ($50/mo) sellers launch custom `/creator/<slug>` shops with Razorpay or Stripe Connect payouts. Renaming a storefront slug automatically deactivates the old link immediately.
- Purchases (/purchases): Source code ZIP downloads & deployment keys.
- Human Escalation (/contact): Direct support email & contact team for billing disputes or custom requests.

Recent Conversation:
{history_block}

Latest User Message:
"{message}"

Guidelines:
- Answer clearly, warmly, and concisely (max 110 words). Use plain prose or short bullet points; never invent routes, prices, or features not listed above.
- Tailor help to the user's current page and verified account context when relevant.
- Include up to 2 relevant internal navigation actions using ONLY exact Site Studio routes (`/marketplace`, `/studio`, `/studio/deploy`, `/dashboard`, `/purchases`, `/pricing`, `/creator/setup`, `/domains/buy`, `/contact`).
- Include 2-3 short clickable follow-up prompts (`follow_ups`, max 6 words each).
- Provide `spoken_summary` (1-2 clean natural sentences without symbols/markdown, ideal for voice readout).

Return ONLY valid JSON matching:
{{
  "reply": "string",
  "spoken_summary": "string",
  "category": "marketplace|domains|storefront|payouts|studio|billing|general",
  "actions": [{{"label": "string", "href": "/route"}}],
  "follow_ups": ["string", "string"]
}}"""

    parsed: Optional[Dict[str, Any]] = None
    try:
        raw_text = await ai_service._generate_content(
            prompt,
            response_mime_type="application/json",
            feature_name="ai_chat_assistant",
            request_timeout_seconds=18.0,
            max_local_model_attempts=1,
        )
        candidate = robust_json_loads(raw_text)
        if isinstance(candidate, list) and candidate and isinstance(candidate[0], dict):
            candidate = candidate[0]
        if isinstance(candidate, dict) and str(candidate.get("reply") or "").strip():
            parsed = candidate
    except Exception as exc:
        logger.warning("Support assistant LLM fallback triggered: %s", exc)

    if not parsed:
        parsed = _build_deterministic_reply(message, context, current_path)

    reply_text = str(parsed.get("reply") or "").strip()
    if not reply_text:
        parsed = _build_deterministic_reply(message, context, current_path)
        reply_text = str(parsed.get("reply") or "").strip()

    spoken_text = str(parsed.get("spoken_summary") or reply_text).strip()
    raw_follow_ups = parsed.get("follow_ups")
    if isinstance(raw_follow_ups, str):
        raw_follow_ups = [raw_follow_ups]
    elif not isinstance(raw_follow_ups, list):
        raw_follow_ups = []
    follow_ups = [
        str(q).strip()[:48]
        for q in raw_follow_ups
        if q is not None and str(q).strip()
    ][:3]

    return {
        "reply": reply_text,
        "spoken_summary": spoken_text,
        "category": str(parsed.get("category") or "general"),
        "actions": _sanitize_actions(parsed.get("actions")),
        "suggested_templates": suggested_templates,
        "follow_ups": follow_ups,
    }
