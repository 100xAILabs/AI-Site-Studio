import json
import logging
import re
from typing import Any, Optional

from app.services.ai_service import ai_service

logger = logging.getLogger(__name__)

ANALYSIS_PROVIDER_ORDER = ["groq", "gemini", "openrouter", "cline"]


class TextAgent:
    """
    Text & Copywriting Agent:
    Generates rich, authentic, domain-specific copywriting dictionaries for every page
    before HTML generation begins. Prevents repetitive placeholder text and ensures
    subpages have substantive, unique content tailored to the user's prompt and brand.
    """

    async def generate_content_dictionary(
        self,
        prompt: str,
        category: str,
        genre: str,
        plan: dict[str, Any],
        answers: dict[str, Any],
        manifest: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Generates structured page-by-page copywriting dictionaries.
        """
        pages = manifest.get("pages", plan.get("pages", []))
        brand_name = str(
            answers.get("business_name")
            or answers.get("author")
            or answers.get("brand")
            or plan.get("title")
            or genre.title()
        ).strip()

        copy_prompt = f"""You are the Lead Website Copywriter & Domain Content Agent.
Write rich, compelling, authentic website copy for each planned page.
DO NOT use generic lorem ipsum or repetitive boilerplate text. Craft authentic, realistic, high-converting copy tailored to the user's brief.

PROJECT BRIEF:
- Brief: {prompt[:3000]}
- Category: {category} | Genre: {genre}
- Brand / Creator: {brand_name}
- Owner Answers: {json.dumps(answers, ensure_ascii=False)[:1200]}
- Sitemap & Page Roles: {json.dumps([{'filename': p.get('filename'), 'name': p.get('name'), 'role': p.get('role')} for p in pages], ensure_ascii=False)}

MANDATORY RULES:
1. Every planned page MUST have its own dedicated entry under "pages".
2. NO DUPLICATE HEADLINES OR ITEMS: Each page must have unique headlines, subheadlines, and item lists.
3. Never fabricate clients, project histories, dates, metrics, awards, credentials, prices, availability, response guarantees, testimonials, addresses, phone numbers, or email addresses. Include these only when the brief or owner answers explicitly supplies them.
4. For portfolios, use supplied projects only. When none are supplied, provide an elegant empty-state message inviting the owner to add real work; do not invent case studies.
5. For about pages, use only supplied biography and milestones. For contact pages, use only confirmed contact details and policies; otherwise provide a contact form or clearly labeled owner-configuration field without promising delivery.
6. Provide exact SEO meta tags (page_title and meta_description) for every page.

Return JSON ONLY matching this structure:
{{
  "brand": {{
    "name": "{brand_name}",
    "tagline": "A concise brand introduction based only on the supplied brief",
    "phone": "{answers.get('phone') or answers.get('mobile') or ''}",
    "email": "{answers.get('email') or ''}",
    "location": "{answers.get('address') or ''}"
  }},
  "pages": {{
    "index.html": {{
      "hero_badge": "",
      "hero_title": "Primary Headline",
      "hero_subtitle": "Compelling 2-sentence mission statement.",
      "teaser_highlights": [
        {{"title": "Highlight 1", "description": "Brief teaser...", "link": "projects.html"}},
        {{"title": "Highlight 2", "description": "Brief teaser...", "link": "projects.html"}}
      ],
      "bio_teaser": "Brief 3-sentence introduction with link to full story.",
      "seo_title": "Site Title - Core Offering",
      "seo_description": "Search engine snippet (150 chars max)."
    }}
  }}
}}"""

        try:
            raw = await ai_service._generate_content(
                copy_prompt,
                response_mime_type="application/json",
                feature_name="text_agent",
                preferred_provider="groq",
                provider_order_override=ANALYSIS_PROVIDER_ORDER,
                request_timeout_seconds=60.0,
                max_local_model_attempts=1,
            )
            dictionary = self._parse_json(raw)
            if dictionary and isinstance(dictionary.get("pages"), dict) and len(dictionary["pages"]) > 0:
                logger.info("Text Agent generated content dictionary for %d pages.", len(dictionary["pages"]))
                return self._normalize_dictionary(dictionary, pages, brand_name, genre, prompt, answers)
        except Exception as e:
            logger.warning("Text Agent LLM generation failed: %s. Building deterministic copy dictionary.", e)

        return self._build_fallback_dictionary(pages, brand_name, genre, prompt, answers)

    def _normalize_dictionary(
        self,
        dictionary: dict[str, Any],
        pages: list[dict[str, Any]],
        brand_name: str,
        genre: str,
        prompt: str,
        answers: dict[str, Any],
    ) -> dict[str, Any]:
        """Ensures every page has complete copy fields."""
        pages_dict = dictionary.setdefault("pages", {})
        for p in pages:
            fname = p.get("filename", "")
            pname = p.get("name", fname.rsplit(".", 1)[0].title())
            if fname not in pages_dict or not isinstance(pages_dict[fname], dict):
                pages_dict[fname] = self._create_page_fallback_copy(fname, pname, brand_name, genre, prompt, answers)
            else:
                entry = pages_dict[fname]
                if not entry.get("seo_title"):
                    entry["seo_title"] = f"{pname} | {brand_name}"
                if not entry.get("seo_description"):
                    entry["seo_description"] = f"Explore {pname} and the information provided by {brand_name}."

        return dictionary

    def _build_fallback_dictionary(
        self,
        pages: list[dict[str, Any]],
        brand_name: str,
        genre: str,
        prompt: str,
        answers: dict[str, Any],
    ) -> dict[str, Any]:
        """Deterministic copy builder tailored to the genre and prompt."""
        phone = str(answers.get("phone") or answers.get("mobile") or "").strip()
        email = str(answers.get("email") or "").strip()
        location = str(answers.get("address") or "").strip()

        pages_dict = {}
        for p in pages:
            fname = p.get("filename", "")
            pname = p.get("name", fname.rsplit(".", 1)[0].title())
            pages_dict[fname] = self._create_page_fallback_copy(fname, pname, brand_name, genre, prompt, answers)

        return {
            "brand": {
                "name": brand_name,
                "tagline": f"{genre.replace('-', ' ').title()} by {brand_name}",
                "phone": phone,
                "email": email,
                "location": location,
            },
            "pages": pages_dict,
        }

    def _create_page_fallback_copy(
        self,
        filename: str,
        page_name: str,
        brand_name: str,
        genre: str,
        prompt: str,
        answers: dict[str, Any],
    ) -> dict[str, Any]:
        fname_lower = filename.lower()
        pname_lower = page_name.lower()

        if fname_lower == "index.html":
            return {
                "hero_badge": "",
                "hero_title": f"{brand_name}",
                "hero_subtitle": f"Explore {brand_name} and learn more about its {genre.replace('-', ' ')} offering.",
                "teaser_highlights": [
                    {"title": "Explore the work", "description": "Browse the projects and details shared on this site.", "link": "projects.html"},
                    {"title": "Learn about the brand", "description": f"Read more about {brand_name}.", "link": "about.html"},
                    {"title": "Get in touch", "description": "Use the contact options provided on this site.", "link": "contact.html"},
                ],
                "bio_teaser": f"Discover the story and approach behind {brand_name}.",
                "seo_title": f"{brand_name} | {genre.title()} Portfolio & Studio",
                "seo_description": f"Explore {brand_name} and information provided about its {genre.replace('-', ' ')} offering.",
            }
        elif any(k in fname_lower or k in pname_lower for k in ("project", "work", "portfolio", "gallery")):
            return {
                "page_subheadline": "A space for the projects and case studies supplied by the site owner.",
                "filter_categories": [],
                "rich_items": [],
                "empty_state": "Project details will appear here when the owner adds them.",
                "seo_title": f"Projects & Works | {brand_name}",
                "seo_description": f"Explore selected works and commercial projects by {brand_name}.",
            }
        elif any(k in fname_lower or k in pname_lower for k in ("about", "bio", "story")):
            return {
                "page_headline": f"About {brand_name}",
                "page_subheadline": f"Learn more about {brand_name} and information shared by its owner.",
                "story_paragraphs": [f"Learn about {brand_name}, its work, and the details shared by the owner."],
                "milestones": [],
                "tools_stack": [],
                "seo_title": f"About | {brand_name}",
                "seo_description": f"Learn about the creative journey, philosophy, and milestones of {brand_name}.",
            }
        elif any(k in fname_lower or k in pname_lower for k in ("contact", "hire", "touch")):
            return {
                "page_headline": "Contact",
                "page_subheadline": "Send a message using the contact options shown here.",
                "availability": "",
                "response_time": "",
                "faqs": [],
                "contact_note": "Use the contact form or confirmed contact details shown here.",
                "seo_title": f"Contact & Booking | {brand_name}",
                "seo_description": f"Get in touch with {brand_name} for commissions, studio bookings, and collaborations.",
            }
        elif any(k in fname_lower or k in pname_lower for k in ("service", "pricing")):
            return {
                "page_headline": "Services",
                "page_subheadline": f"Services and details provided by {brand_name}.",
                "services": [],
                "services_empty_state": "Service details and pricing can be added by the site owner.",
                "seo_title": f"Services & Packages | {brand_name}",
                "seo_description": f"Review the services and details provided by {brand_name}.",
            }
        else:
            return {
                "page_headline": page_name,
                "page_subheadline": f"Discover comprehensive details and insights regarding {page_name}.",
                "rich_items": [
                    {"title": f"{page_name} Overview", "description": f"Information and details about {page_name}."},
                    {"title": "Details", "description": "More information will be added by the site owner."},
                    {"title": "Next Steps", "description": "Use the available contact options to ask a question."},
                ],
                "seo_title": f"{page_name} | {brand_name}",
                "seo_description": f"Explore {page_name} by {brand_name}.",
            }

    def _parse_json(self, raw: str) -> dict[str, Any]:
        if not raw:
            return {}
        text = raw.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        try:
            res = json.loads(text)
            if isinstance(res, dict):
                return res
        except Exception:
            pass
        try:
            from app.services.ai_service import robust_json_loads
            res = robust_json_loads(text)
            if isinstance(res, dict):
                return res
        except Exception:
            pass
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            try:
                res = json.loads(m.group(0))
                if isinstance(res, dict):
                    return res
            except Exception:
                pass
        return {}


text_agent = TextAgent()

