"""
Auth routes — OAuth with Google and GitHub.
"""

from typing import Optional
import secrets
import time
import logging
import hmac
import hashlib
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from authlib.integrations.starlette_client import OAuth, OAuthError

from pydantic import BaseModel
from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user, require_seller_or_admin
from app.core.security import create_access_token, create_refresh_token, authenticate_token, decode_token
from app.models.user import User
from app.repositories.user_repo import UserRepository
from app.schemas.user import UserResponse, PayoutSetupRequest
from app.services.gateway_provisioning import (
    is_placeholder_value,
    validate_bank_details,
    validate_real_upi_vpa,
)

router = APIRouter()
logger = logging.getLogger(__name__)


def _mask_email_for_log(email: Optional[str]) -> str:
    """Avoid placing full email addresses in application logs."""
    if not isinstance(email, str) or "@" not in email:
        return "[redacted]"
    local_part, domain = email.rsplit("@", 1)
    safe_domain = "".join(char for char in domain.lower() if char.isalnum() or char in ".-")[:253]
    return f"{local_part[:1]}***@{safe_domain}" if local_part else f"***@{safe_domain}"

# In-memory fallback for OAuth authorization codes if Redis is temporarily unreachable
_oauth_codes: dict[str, tuple[str, float]] = {}

class VerifyOTPRequest(BaseModel):
    email: str
    otp: str
    creator_slug: Optional[str] = None


def is_company_email(email: str) -> bool:
    if "@" not in email:
        return False
    domain = email.split("@")[-1].lower()
    public_domains = {
        "gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com",
        "aol.com", "zoho.com", "protonmail.com", "proton.me", "mail.com",
        "yandex.com", "gmx.com", "live.com", "msn.com"
    }
    return domain not in public_domains

def is_strong_password(password: str) -> bool:
    if len(password) < 8:
        return False
    if not any(c.isupper() for c in password):
        return False
    if not any(c.islower() for c in password):
        return False
    if not any(c.isdigit() for c in password):
        return False
    if not any(not c.isalnum() for c in password):
        return False
    return True

import random

import os
import asyncio
import smtplib
from email.mime.text import MIMEText
DUMMY_EMAIL_DOMAINS = {
    "example.com", "example.org", "example.net", "test.com", "dummy.com",
    "company.com", "sample.com", "invalid", "localhost", "mailinator.com"
}

def is_dummy_or_test_email(email: str) -> bool:
    if not email or "@" not in email:
        return True
    domain = email.split("@")[-1].lower().strip()
    return (
        domain in DUMMY_EMAIL_DOMAINS
        or domain.endswith(".example")
        or domain.endswith(".test")
        or domain.endswith(".invalid")
        or domain.endswith(".local")
    )

def send_smtp_email_sync(to_email: str, subject: str, body: str) -> bool:
    # 1. Skip if test environment or email delivery explicitly disabled
    is_test_env = (
        getattr(settings, "ENVIRONMENT", "").lower() in ("test", "testing")
        or os.getenv("ENVIRONMENT", "").lower() in ("test", "testing")
        or not getattr(settings, "ENABLE_EMAIL_DELIVERY", True)
    )
    if is_test_env:
        print(f"\n[TEST SIMULATION] Real SMTP skipped for {_mask_email_for_log(to_email)} (Test/Disabled Mode). Subject: {subject}\n")
        return False

    # 2. Skip placeholder / dummy domains to prevent delivery delay & bounce notices from mail providers
    if is_dummy_or_test_email(to_email):
        print(f"\n[SIMULATION] Email to placeholder domain ({_mask_email_for_log(to_email)}) skipped to prevent delivery bounce. Subject: {subject}\n")
        return False

    # 3. Check credentials
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        print(f"\n[EMAIL NOT SENT] SMTP credentials are not configured; verification email was not delivered to {_mask_email_for_log(to_email)}.\n")
        return False

    msg = MIMEText(body, "html")
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
    msg["To"] = to_email

    try:
        if settings.SMTP_USE_TLS:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.sendmail(msg["From"], [to_email], msg.as_string())
        else:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.sendmail(msg["From"], [to_email], msg.as_string())
        logger.info("[EMAIL SENT] OTP successfully sent to %s", _mask_email_for_log(to_email))
        return True
    except Exception as e:
        logger.error("[EMAIL ERROR] Failed to send email via SMTP to %s (%s)", _mask_email_for_log(to_email), type(e).__name__)
        return False

async def send_otp_email(to_email: str, otp: str) -> bool:
    if not to_email or "@" not in to_email or is_dummy_or_test_email(to_email):
        logger.info("[SIMULATION/SKIP] Email to %s skipped.", _mask_email_for_log(to_email))
        return False

    subject = f"Your OTP Verification Code - Site Studio"
    body = f"""
    <html>
      <body style="font-family: sans-serif; line-height: 1.5; color: #333;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #eee; border-radius: 10px;">
          <h2 style="color: #6366f1;">Verify Your Email Address</h2>
          <p>Thank you for using Site Studio. Please use the following One-Time Passcode (OTP) to complete your verification. This code is valid for 5 minutes:</p>
          <div style="font-size: 24px; font-weight: bold; color: #4f46e5; letter-spacing: 2px; text-align: center; margin: 30px 0; padding: 15px; background-color: #f5f3ff; border-radius: 6px;">
            {otp}
          </div>
          <p style="font-size: 12px; color: #777;">If you did not request this code, you can safely ignore this email.</p>
        </div>
      </body>
    </html>
    """

    # 1. If BREVO_API_KEY is configured, send via Brevo REST API (HTTPS port 443 — free 300 emails/day to ANY email worldwide)
    if getattr(settings, "BREVO_API_KEY", ""):
        try:
            import httpx
            sender_email = settings.SMTP_FROM or settings.SMTP_USER or "noreply@aisitestudio.com"
            headers = {
                "api-key": settings.BREVO_API_KEY,
                "Content-Type": "application/json",
                "Accept": "application/json"
            }
            payload = {
                "sender": {"name": "Site Studio", "email": sender_email},
                "to": [{"email": to_email}],
                "subject": subject,
                "htmlContent": body,
            }
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post("https://api.brevo.com/v3/smtp/email", headers=headers, json=payload)
                if resp.status_code in (200, 201):
                    logger.info("[EMAIL SENT] OTP successfully sent via Brevo API to %s", _mask_email_for_log(to_email))
                    return True
                else:
                    logger.warning("[EMAIL ERROR] Brevo API returned status %s", resp.status_code)
        except Exception as err:
            logger.error("[EMAIL ERROR] Brevo API exception (%s)", type(err).__name__)

    # 2. If RESEND_API_KEY is configured, send via Resend REST API (HTTPS port 443 — never blocked on Render)
    if getattr(settings, "RESEND_API_KEY", ""):
        try:
            import httpx
            headers = {
                "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                "Content-Type": "application/json"
            }
            payload = {
                "from": settings.RESEND_FROM or "Site Studio <onboarding@resend.dev>",
                "to": [to_email],
                "subject": subject,
                "html": body,
            }
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post("https://api.resend.com/emails", headers=headers, json=payload)
                if resp.status_code in (200, 201):
                    logger.info("[EMAIL SENT] OTP successfully sent via Resend API to %s", _mask_email_for_log(to_email))
                    return True
                else:
                    logger.warning("[EMAIL ERROR] Resend API returned status %s", resp.status_code)
        except Exception as err:
            logger.error("[EMAIL ERROR] Resend API exception (%s)", type(err).__name__)

    # 3. Fallback to standard SMTP
    try:
        loop = asyncio.get_running_loop()
        sent = await loop.run_in_executor(None, send_smtp_email_sync, to_email, subject, body)
        return bool(sent)
    except Exception as e:
        logger.error("Error sending email in executor (%s)", type(e).__name__)
        return False

import hashlib
from app.core.redis import get_redis

_active_background_tasks = set()
_login_attempts: dict[str, list[float]] = {}
_refresh_tokens_used: dict[str, tuple[float, str]] = {}
_REFRESH_GRACE_SECONDS = 15.0


def _is_local_auth_environment() -> bool:
    return str(settings.ENVIRONMENT or "").strip().lower() in {"development", "local", "test", "testing"}


def _refresh_token_replay_key(token: str, payload: dict) -> tuple[str, int]:
    now = int(time.time())
    expires_at = int(payload.get("exp", now + 1))
    ttl = max(1, min(expires_at - now, int(settings.REFRESH_TOKEN_EXPIRE_DAYS) * 86400))
    token_id = str(payload.get("jti") or hashlib.sha256(token.encode("utf-8")).hexdigest())
    key_hash = hashlib.sha256(token_id.encode("utf-8")).hexdigest()
    return f"auth:refresh:used:{key_hash}", ttl


async def _mark_refresh_token_used(token: str, payload: dict, *, once: bool) -> Optional[bool]:
    """Atomically consume/revoke a refresh token; None means shared storage is unavailable."""
    key, ttl = _refresh_token_replay_key(token, payload)
    now = time.time()
    try:
        redis_client = await get_redis()
        if redis_client:
            if once:
                created = bool(await redis_client.set(key, f"rotated:{now:.3f}", ex=ttl, nx=True))
                if created:
                    return True
                existing = await redis_client.get(key)
                if isinstance(existing, bytes):
                    existing = existing.decode("utf-8", errors="ignore")
                if isinstance(existing, str) and existing.startswith("rotated:"):
                    try:
                        rotated_at = float(existing.split(":", 1)[1])
                        if 0 <= (now - rotated_at) <= _REFRESH_GRACE_SECONDS:
                            return True
                    except ValueError:
                        pass
                return False
            await redis_client.set(key, "revoked", ex=ttl)
            return True
    except Exception as exc:
        logger.warning("Refresh-token revocation store unavailable: %s", type(exc).__name__)

    if not _is_local_auth_environment():
        return None

    expired = [used_key for used_key, entry in _refresh_tokens_used.items() if entry[0] <= now]
    for used_key in expired:
        _refresh_tokens_used.pop(used_key, None)
    if once:
        existing = _refresh_tokens_used.get(key)
        if existing is not None:
            marker = existing[1]
            if marker.startswith("rotated:"):
                try:
                    rotated_at = float(marker.split(":", 1)[1])
                    if 0 <= (now - rotated_at) <= _REFRESH_GRACE_SECONDS:
                        return True
                except ValueError:
                    pass
            return False
        _refresh_tokens_used[key] = (now + ttl, f"rotated:{now:.3f}")
        return True

    _refresh_tokens_used[key] = (now + ttl, "revoked")
    return True

async def enforce_login_rate_limit(request: Request, email: str) -> None:
    """Limit attempts per account and network so IP rotation cannot reset the account budget."""
    client_ip = request.client.host if request.client else "unknown"
    normalized_email = email.strip().lower()[:254]
    account_fingerprint = hmac.new(
        settings.SECRET_KEY.encode("utf-8"), normalized_email.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    ip_fingerprint = hashlib.sha256(str(client_ip).encode("utf-8")).hexdigest()
    limits = (
        (f"auth:login:pair:{ip_fingerprint}:{account_fingerprint}", 10),
        (f"auth:login:account:{account_fingerprint}", 30),
        (f"auth:login:ip:{ip_fingerprint}", 100),
    )

    try:
        redis_client = await get_redis()
    except Exception as exc:
        logger.warning("Shared login rate-limit store unavailable: %s", type(exc).__name__)
        redis_client = None
    if redis_client:
        try:
            counts = []
            for key, _limit in limits:
                count = await redis_client.incr(key)
                if count == 1:
                    await redis_client.expire(key, 900)
                counts.append(count)
            if any(count > limit for count, (_key, limit) in zip(counts, limits)):
                raise HTTPException(status_code=429, detail="Too many sign-in attempts. Try again later.")
            return
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("Shared login rate-limit store unavailable: %s", type(exc).__name__)

    if not _is_local_auth_environment():
        raise HTTPException(status_code=503, detail="Sign-in is temporarily unavailable. Please try again shortly.")

    now = time.monotonic()
    if len(_login_attempts) > 10000:
        stale = [key for key, stamps in _login_attempts.items() if not stamps or now - stamps[-1] >= 900]
        for key in stale:
            _login_attempts.pop(key, None)
    for key, limit in limits:
        attempts = [stamp for stamp in _login_attempts.get(key, []) if now - stamp < 900]
        if len(attempts) >= limit:
            raise HTTPException(status_code=429, detail="Too many sign-in attempts. Try again later.")
        attempts.append(now)
        _login_attempts[key] = attempts


async def _enforce_ip_otp_limit(
    request: Request,
    action: str,
    max_requests: int = 25,
    window_seconds: int = 900,
) -> None:
    """Rate-limit OTP and password-reset endpoints by client IP across accounts."""
    client_ip = request.client.host if request and request.client else "unknown"
    ip_fp = hashlib.sha256(str(client_ip).encode("utf-8")).hexdigest()
    key = f"auth:otp_ip:{action}:{ip_fp}"

    try:
        redis_client = await get_redis()
    except Exception:
        redis_client = None

    if redis_client:
        try:
            count = await redis_client.incr(key)
            if count == 1:
                await redis_client.expire(key, window_seconds)
            if count > max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests from this network. Please wait before trying again.",
                )
            return
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("Shared OTP IP rate-limit store unavailable: %s", type(exc).__name__)

    if not _is_local_auth_environment():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification is temporarily unavailable. Please try again shortly.",
        )

    now = time.monotonic()
    attempts = [stamp for stamp in _login_attempts.get(key, []) if now - stamp < window_seconds]
    if len(attempts) >= max_requests:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests from this network. Please wait before trying again.",
        )
    attempts.append(now)
    _login_attempts[key] = attempts

async def _get_required_redis():
    """Fail with a controlled service error when OTP state cannot be kept safely."""
    try:
        redis_client = await get_redis()
        if redis_client is None:
            raise RuntimeError("Redis is not configured")
        await redis_client.ping()
        return redis_client
    except Exception as exc:
        logger.warning("OTP service unavailable: Redis check failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification is temporarily unavailable. Please try again shortly.",
        ) from exc


async def generate_otp(email: str, purpose: str) -> tuple[str, bool]:
    email_key = email.lower().strip()
    redis_client = await _get_required_redis()
    
    # 1a. Daily send cap: max 10 OTP requests per email per 24 hours to prevent quota exhaustion
    daily_key = f"otp:daily:{purpose}:{email_key}"
    daily_count = await redis_client.incr(daily_key)
    if daily_count == 1:
        await redis_client.expire(daily_key, 86400)
    elif daily_count > 10:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily OTP limit exceeded for this email address. Please try again tomorrow."
        )

    # 1b. Rate limiting: Check if an OTP was generated within the last 60 seconds
    rate_key = f"otp:rate:{purpose}:{email_key}"
    if await redis_client.get(rate_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many OTP requests. Please wait 60 seconds before trying again."
        )

    # 2. Generate random 6-digit code
    otp = f"{secrets.randbelow(900000) + 100000}"
    hashed_otp = hashlib.sha256(otp.encode("utf-8")).hexdigest()

    # 3. Store hashed OTP with 5 minute expiration, and verification attempts counter (max 3)
    db_key = f"otp:code:{purpose}:{email_key}"
    await redis_client.set(db_key, hashed_otp, ex=300)
    
    attempts_key = f"otp:attempts:{purpose}:{email_key}"
    await redis_client.set(attempts_key, "0", ex=300)

    # Set rate limiter for 60 seconds
    await redis_client.set(rate_key, "1", ex=60)
    
    # Dispatch email and wait for delivery result
    sent = await send_otp_email(email, otp)
    logger.info("OTP dispatched for %s (purpose=%s, delivered=%s)", _mask_email_for_log(email), purpose, sent)
    
    return otp, sent


oauth = OAuth()
if settings.GOOGLE_CLIENT_ID:
    oauth.register(
        name='google',
        server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        client_kwargs={'scope': 'openid email profile'},
    )

if settings.GITHUB_CLIENT_ID:
    oauth.register(
        name='github',
        client_id=settings.GITHUB_CLIENT_ID,
        client_secret=settings.GITHUB_CLIENT_SECRET,
        access_token_url='https://github.com/login/oauth/access_token',
        authorize_url='https://github.com/login/oauth/authorize',
        api_base_url='https://api.github.com/',
        client_kwargs={
            'scope': 'read:user user:email',
            'headers': {'User-Agent': 'AI-Site-Studio'}
        },
    )


@router.get("/{provider}/login")
async def login(
    provider: str,
    request: Request,
    role: str = "buyer",
    redirect: Optional[str] = None,
    origin: Optional[str] = None,
):
    """Redirects to the OAuth provider."""
    # github is allowed only when 'auth_current_user_id' is already in session (connect-to-existing-user flow)
    # It should NOT be a standalone login method — the sign-in page only shows Google.
    if provider not in ["google", "github"]:
        raise HTTPException(status_code=404, detail="Provider not supported")
    if provider == "github":
        if not request.session.get("auth_current_user_id"):
            raise HTTPException(
                status_code=403,
                detail="GitHub OAuth is only available for connecting to an existing account. Please sign in with Google first."
            )
    
    client = oauth.create_client(provider)
    if not client:
        raise HTTPException(status_code=500, detail=f"{provider} OAuth is not configured")
        
    redirect_uri = request.url_for('auth_callback', provider=provider)
    
    request.session['auth_role'] = role
    if redirect and redirect.startswith('/') and not redirect.startswith('//') and '://' not in redirect:
        request.session['auth_redirect'] = redirect
        
    candidate_origin = origin or request.headers.get("referer")
    if candidate_origin:
        try:
            from urllib.parse import urlparse
            cand_p = urlparse(candidate_origin)
            cand_origin = f"{cand_p.scheme}://{cand_p.netloc}".rstrip("/")
            if any(cand_origin == allowed.rstrip("/") for allowed in settings.ALLOWED_ORIGINS_LIST):
                request.session['auth_frontend_url'] = cand_origin
        except Exception:
            pass
            
    return await client.authorize_redirect(request, redirect_uri)


@router.post("/github/connect-start")
async def github_connect_start(
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """
    Initiates GitHub OAuth account connection by setting session context.
    Prevents CSRF and token leakage in URL.
    """
    request.session["auth_current_user_id"] = str(current_user.id)
    return {"url": "/api/v1/auth/github/login"}


@router.get("/{provider}/callback")
async def auth_callback(provider: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Handles OAuth callback and creates/updates the user."""
    if provider not in ["google", "github"]:
        raise HTTPException(status_code=404, detail="Provider not supported")
        
    client = oauth.create_client(provider)
    if not client:
        raise HTTPException(status_code=500, detail=f"{provider} OAuth is not configured")
    try:
        token = await client.authorize_access_token(request)
    except OAuthError as error:
        logger.warning("OAuth token exchange failed for provider %s (%s)", provider, type(error).__name__)
        raise HTTPException(status_code=400, detail=f"OAuth error: {error.error}")
        
    if provider == "google":
        user_info = token.get('userinfo')
        if not user_info:
            user_info = await client.parse_id_token(request, token)
        if not user_info.get("email_verified"):
            raise HTTPException(status_code=400, detail="Google account email is not verified.")
        email = user_info.get("email")
        provider_id = user_info.get("sub")
        full_name = user_info.get("name")
        avatar_url = user_info.get("picture")
    elif provider == "github":
        access_token_val = token.get("access_token")
        resp = await client.get('user', token=token)
        user_info = resp.json()
        email_resp = await client.get('user/emails', token=token)
        emails = email_resp.json()
        email = None
        if isinstance(emails, list):
            for em in emails:
                if em.get("verified") and (em.get("primary") or not email):
                    email = em.get("email")
                    if em.get("primary"):
                        break
        # Reject unverified emails: only accept emails verified by GitHub
        if not email:
            raise HTTPException(
                status_code=400,
                detail="GitHub account has no verified email address. Please verify your email on GitHub before signing in."
            )
            
        provider_id = str(user_info.get("id"))
        full_name = user_info.get("name") or user_info.get("login")
        avatar_url = user_info.get("avatar_url")

    if not email or not provider_id:
        raise HTTPException(status_code=400, detail="Could not retrieve email or ID from provider")

    current_user_id = request.session.pop('auth_current_user_id', None)
    if provider == "github" and not current_user_id:
        raise HTTPException(status_code=403, detail="GitHub OAuth is only available for connecting to an existing account.")

    repo = UserRepository(db)
    if current_user_id:
        from uuid import UUID
        user = await repo.get_by_id(UUID(current_user_id))
        if not user:
            raise HTTPException(status_code=404, detail="Logged in user not found")
        
        # Link GitHub details
        if provider == "github":
            existing_gh_user = await repo.get_by_github_id(provider_id)
            if existing_gh_user and existing_gh_user.id != user.id:
                raise HTTPException(status_code=409, detail="This GitHub account is already linked to another user.")
            user.github_id = provider_id
            user.github_access_token = access_token_val
        elif provider == "google":
            user.google_id = provider_id
            
        await db.flush()
        await db.refresh(user)
    else:
        role_str = request.session.get('auth_role', 'buyer')
        masked_em = f"{email[:2]}***@{email.split('@')[-1]}" if "@" in email else "user"
        logger.info("[OAUTH AUTH] Provider: %s | User: %s | Requested Role: %s", provider.upper(), masked_em, role_str)

        user = await repo.upsert_oauth_user(
            provider=provider,
            provider_id=provider_id,
            email=email,
            full_name=full_name,
            avatar_url=avatar_url,
            role=role_str
        )

        
        if provider == "github" and access_token_val:
            user.github_access_token = access_token_val
            await db.flush()
            await db.refresh(user)

    from app.services.location_service import update_user_location
    try:
        await update_user_location(user, db, request=request)
    except Exception as err:
        print(f"Location update notice on OAuth callback: {err}")

    redirect_path = request.session.pop('auth_redirect', None)
    # If this was a GitHub connect operation, send the user back to the upload tab
    if not redirect_path and current_user_id and provider == "github":
        redirect_path = "/dashboard?tab=seller-upload"
    elif not redirect_path:
        user_role_str = user.role.value if hasattr(user.role, "value") else str(user.role)
        redirect_path = "/dashboard" if user_role_str.lower() == "seller" else "/"

    from urllib.parse import quote_plus
    from app.core.redis import get_redis
    frontend_base = request.session.pop('auth_frontend_url', None) or settings.FRONTEND_URL
    code = secrets.token_urlsafe(32)
    redis_client = await get_redis()
    if redis_client:
        await redis_client.set(f"oauth_code:{code}", str(user.id), ex=60)
    else:
        _oauth_codes[code] = (str(user.id), time.time() + 60.0)
    request.session["oauth_code"] = code
    redirect_url = f"{str(frontend_base).rstrip('/')}/auth/complete?code={code}&redirect={quote_plus(redirect_path)}"
    return RedirectResponse(url=redirect_url)


class OAuthExchangeRequest(BaseModel):
    code: str


@router.post("/exchange")
async def exchange_oauth_code(
    request_data: OAuthExchangeRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """
    Exchange single-use OAuth authorization code for session JWT.
    Enforces browser session binding and immediately burns code to prevent replay/brute-force.
    """
    code = request_data.code.strip()
    if not code:
        raise HTTPException(status_code=400, detail="Authorization code is required")

    from app.core.redis import get_redis
    redis_client = await get_redis()
    stored_user_id = None
    if redis_client:
        # Consume atomically across workers, even when the browser session is missing.
        stored_user_id = await redis_client.getdel(f"oauth_code:{code}")
    else:
        entry = _oauth_codes.pop(code, None)
        if entry and entry[1] > time.time():
            stored_user_id = entry[0]

    session_code = request.session.pop("oauth_code", None)
    if not stored_user_id or session_code != code:
        raise HTTPException(status_code=400, detail="Invalid authorization code or session expired")

    from uuid import UUID
    try:
        user_uuid = UUID(str(stored_user_id))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user reference in authorization code")

    repo = UserRepository(db)
    user = await repo.get_by_id(user_uuid)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User account not found or deactivated")

    user_role_str = user.role.value if hasattr(user.role, "value") else str(user.role)
    tv = getattr(user, "token_version", 0)
    access_token = create_access_token(subject=str(user.id), role=user_role_str, tv=tv)
    refresh_token = create_refresh_token(subject=str(user.id), tv=tv)

    is_secure = request.url.scheme == "https" or str(settings.ENVIRONMENT).lower() in ("production", "prod")
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=is_secure,
        samesite="none" if is_secure else "lax",
        path="/api/v1/auth",
        max_age=30 * 86400,
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": str(user.id),
            "email": user.email,
            "username": user.username,
            "role": user_role_str,
            "full_name": user.full_name,
            "avatar_url": user.avatar_url,
        },
    }


@router.post("/refresh")
async def refresh_access_token(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """
    Refresh access token using httpOnly refresh cookie.
    Validates token version against user model to respect global revocation.
    """
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        auth_hdr = request.headers.get("authorization", "")
        if auth_hdr.lower().startswith("bearer "):
            refresh_token = auth_hdr[7:].strip()

    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh token missing")

    from app.core.security import authenticate_token
    user = await authenticate_token(db, refresh_token, expected_type="refresh")
    refresh_payload = decode_token(refresh_token)
    consumed = await _mark_refresh_token_used(refresh_token, refresh_payload, once=True)
    if consumed is None:
        raise HTTPException(status_code=503, detail="Session refresh is temporarily unavailable.")
    if not consumed:
        raise HTTPException(status_code=401, detail="This refresh token has already been used.")

    user_role_str = user.role.value if hasattr(user.role, "value") else str(user.role)
    tv = getattr(user, "token_version", 0)
    new_access_token = create_access_token(subject=str(user.id), role=user_role_str, tv=tv)
    new_refresh_token = create_refresh_token(subject=str(user.id), tv=tv)

    is_secure = request.url.scheme == "https" or str(settings.ENVIRONMENT).lower() in ("production", "prod")
    response.set_cookie(
        key="refresh_token",
        value=new_refresh_token,
        httponly=True,
        secure=is_secure,
        samesite="none" if is_secure else "lax",
        path="/api/v1/auth",
        max_age=30 * 86400,
    )

    return {
        "access_token": new_access_token,
        "token_type": "bearer",
    }


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Revoke this refresh token and clear its browser cookie."""
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            refresh_token = auth_header[7:].strip()

    if refresh_token:
        try:
            payload = decode_token(refresh_token)
            if payload.get("type") == "refresh":
                revoked = await _mark_refresh_token_used(refresh_token, payload, once=False)
                if revoked is None:
                    user = await authenticate_token(db, refresh_token, expected_type="refresh")
                    user.token_version = (getattr(user, "token_version", 0) or 0) + 1
                    await db.commit()
        except Exception as exc:
            logger.debug("Logout token revocation skipped: %s", type(exc).__name__)
    response.delete_cookie(key="refresh_token", path="/api/v1/auth")
    return {"message": "Logged out successfully"}


@router.post("/logout-all")
async def logout_all(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Revoke all active sessions and refresh tokens across all devices
    by incrementing user's token version in PostgreSQL.
    """
    current_user.token_version = (getattr(current_user, "token_version", 0) or 0) + 1
    await db.flush()
    await db.commit()
    response.delete_cookie(key="refresh_token", path="/api/v1/auth")
    return {"message": "All sessions revoked successfully"}


class ConnectGithubRequest(BaseModel):
    token: str


@router.post("/connect-github")
async def connect_github(
    request_data: ConnectGithubRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Connect a GitHub Personal Access Token to the logged-in user account.
    Validates the token against GitHub API and stores it.
    """
    token = request_data.token.strip()
    if not token:
        raise HTTPException(status_code=400, detail="Token cannot be empty")
        
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"token {token}"
    }
    
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get("https://api.github.com/user", headers=headers, timeout=10.0)
            if resp.status_code != 200:
                raise HTTPException(status_code=400, detail="Invalid GitHub token or expired permissions.")
            
            user_data = resp.json()
            github_id = str(user_data.get("id"))
            github_username = user_data.get("login")

            repo = UserRepository(db)
            existing_user = await repo.get_by_github_id(github_id)
            if existing_user and existing_user.id != current_user.id:
                raise HTTPException(status_code=409, detail="This GitHub account is already linked to another user.")
            
            # Save the token and username to the user profile
            current_user.github_id = github_id
            current_user.github_access_token = token
            if not current_user.username:
                current_user.username = github_username
                
            await db.flush()
            await db.refresh(current_user)
            
            return {
                "success": True,
                "message": "GitHub account connected successfully!",
                "github_username": github_username,
            }
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=f"Error connecting to GitHub: {str(e)}")


@router.post("/disconnect-github")
async def disconnect_github(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Disconnect/Unlink GitHub account from the logged-in user.
    """
    current_user.github_id = None
    current_user.github_access_token = None
    await db.flush()
    await db.refresh(current_user)
    return {"success": True, "message": "GitHub account disconnected successfully!"}


@router.post("/register")
async def register(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Register a new user with email and password."""
    data = await request.json()
    email = data.get("email")
    email = email.strip().lower() if isinstance(email, str) else ""
    password = data.get("password")
    role = data.get("role", "buyer")
    
    if not email or not password:
        raise HTTPException(status_code=400, detail="Email and password required")
        
    role = "seller" if str(role).lower() == "seller" else "buyer"
    print(f"\n[USER REGISTER] Email: {_mask_email_for_log(email)} | Role: {role}\n", flush=True)
        
    if not is_strong_password(password):
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 8 characters long and contain at least one uppercase letter, one lowercase letter, one number, and one special character."
        )
        
    repo = UserRepository(db)
    existing = await repo.get_by_email(email)
    if existing:
        if existing.google_id:
            raise HTTPException(
                status_code=409,
                detail="This email is already registered using Google Sign-In. You cannot create a manual password account with this email. Please sign in using 'Continue with Google'."
            )
        existing_role_str = existing.role.value if hasattr(existing.role, "value") else str(existing.role)
        if existing.is_email_verified:
            raise HTTPException(
                status_code=409,
                detail=f"An account with this email already exists. Please sign in instead."
            )
        sent = False
        try:
            _, sent = await generate_otp(email, "verify_email")
        except HTTPException as exc:
            if exc.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
                raise
            sent = False
        return {
            "status": "otp_required",
            "email": email,
            "sent": sent,
            "message": "OTP verification code sent to your email." if sent else "Could not deliver email. Please check that your email address is correct."
        }
        
    from app.core.security import hash_password
    from app.models.user import UserRole
    base_username = email.split("@")[0]
    unique_username = await repo.get_unique_username(base_username)
    # Auto-upgrade role to SELLER when registering with a corporate/business email domain
    effective_role = role
    if effective_role != "seller" and is_company_email(email):
        effective_role = "seller"

    creator_slug = data.get("creator_slug") or data.get("creator")
    extra_meta = {}
    c_obj = None
    if creator_slug:
        c_slug = str(creator_slug).strip().lower()
        c_stmt = select(User).where(func.lower(User.creator_store_slug) == c_slug)
        c_res = await db.execute(c_stmt)
        c_obj = c_res.scalar_one_or_none()
        if c_obj:
            extra_meta = {
                "client_of_creator_id": str(c_obj.id),
                "client_of_creator_slug": c_obj.creator_store_slug,
                "client_of_brand": c_obj.creator_brand_name or c_obj.username,
            }

    user = User(
        email=email,
        username=unique_username,
        hashed_password=hash_password(password),
        role=UserRole.SELLER if effective_role == "seller" else UserRole.BUYER,
        is_email_verified=False,
        client_of_creator_id=c_obj.id if c_obj else None,
        client_of_creator_slug=c_obj.creator_store_slug if c_obj else None,
        client_of_brand=(c_obj.creator_brand_name or c_obj.username) if c_obj else None,
        extra_metadata=extra_meta if extra_meta else None
    )
    db.add(user)
    await db.flush()
    await db.commit()
    
    sent = False
    try:
        _, sent = await generate_otp(email, "verify_email")
    except HTTPException as exc:
        if exc.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
            raise
        sent = False
    return {
        "status": "otp_required",
        "email": email,
        "sent": sent,
        "message": "OTP verification code sent to your email." if sent else "Could not deliver email. Please check that your email address is correct."
    }


@router.post("/login")
async def login_email(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db)
):
    """Login with email and password."""
    try:
        data = await request.json()
        email = data.get("email")
        password = data.get("password")
        requested_role = data.get("role")
        
        if not email or not password:
            raise HTTPException(status_code=400, detail="Email and password required")

        if not isinstance(email, str) or not isinstance(password, str) or len(email) > 254 or len(password) > 1024:
            raise HTTPException(status_code=400, detail="Invalid sign-in request")
        await enforce_login_rate_limit(request, email)

        repo = UserRepository(db)
        user = await repo.get_by_email(email)
        if not user:
            raise HTTPException(status_code=401, detail="Invalid email or password")

        # Security check: If the account was registered via Google Sign-In, block manual password login
        if user.google_id:
            raise HTTPException(
                status_code=400,
                detail="This account was registered using Google Sign-In. For security reasons, manual password login is disabled for this account. Please sign in using 'Continue with Google'."
            )

        if not user.hashed_password:
            raise HTTPException(status_code=401, detail="Invalid email or password")
            
        from app.core.security import verify_password
        if not verify_password(password, user.hashed_password):
            raise HTTPException(status_code=401, detail="Invalid email or password")

        user_role_str = user.role.value if hasattr(user.role, "value") else str(user.role)
            
        if not user.is_email_verified:
            sent = False
            try:
                _, sent = await generate_otp(user.email, "verify_email")
            except HTTPException as exc:
                if exc.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
                    raise
                sent = False
            return {
                "status": "otp_required",
                "email": user.email,
                "sent": sent,
                "message": "Your email is not verified yet. An OTP has been sent to your email." if sent else "Could not deliver email. Please check that your email address is correct."
            }

        user_role_str = user.role.value if hasattr(user.role, "value") else str(user.role)
        print(f"\n[USER LOGIN] Email: {_mask_email_for_log(user.email)} | Active Role: {user_role_str}\n", flush=True)

        from app.services.location_service import update_user_location
        try:
            await update_user_location(user, db, request=request)
        except Exception as err:
            print(f"Location update notice on login: {err}")

        # Attribute user to creator if logging in via creator's portal
        creator_param = data.get("creator_slug") or data.get("creator")
        if creator_param and not user.client_of_creator_id:
            try:
                c_slug = str(creator_param).strip().lower()
                c_stmt = select(User).where(func.lower(User.creator_store_slug) == c_slug)
                c_res = await db.execute(c_stmt)
                c_obj = c_res.scalar_one_or_none()
                if c_obj and c_obj.id != user.id:
                    user.client_of_creator_id = c_obj.id
                    user.client_of_creator_slug = c_obj.creator_store_slug
                    user.client_of_brand = c_obj.creator_brand_name or c_obj.username
                    meta = dict(user.extra_metadata or {})
                    meta["client_of_creator_id"] = str(c_obj.id)
                    meta["client_of_creator_slug"] = c_obj.creator_store_slug
                    meta["client_of_brand"] = c_obj.creator_brand_name or c_obj.username
                    user.extra_metadata = meta
                    await db.commit()
            except Exception as e_meta:
                print(f"Creator client linking notice on login: {e_meta}")

        user_role_for_token = user.role.value if hasattr(user.role, "value") else str(user.role)
        tv = getattr(user, "token_version", 0)
        access_token = create_access_token(subject=str(user.id), role=user_role_for_token, tv=tv)
        refresh_token = create_refresh_token(subject=str(user.id), tv=tv)

        is_secure = request.url.scheme == "https" or str(settings.ENVIRONMENT).lower() in ("production", "prod")
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=is_secure,
            samesite="none" if is_secure else "lax",
            path="/api/v1/auth",
            max_age=30 * 86400,
        )
        return {"access_token": access_token, "token_type": "bearer"}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Unexpected email login failure")
        raise HTTPException(status_code=500, detail="Unable to sign in right now.") from exc


@router.post("/verify-otp")
async def verify_otp(
    request: Request,
    response: Response,
    request_data: VerifyOTPRequest,
    db: AsyncSession = Depends(get_db)
):
    await _enforce_ip_otp_limit(request, "verify_otp")
    email = request_data.email.strip().lower()
    otp = request_data.otp.strip()
    
    redis_client = await _get_required_redis()
    db_key = f"otp:code:verify_email:{email}"
    attempts_key = f"otp:attempts:verify_email:{email}"

    # Get hashed OTP from Redis
    stored_hash = await redis_client.get(db_key)
    if not stored_hash:
        raise HTTPException(status_code=400, detail="OTP expired or no active request found.")

    # Atomic attempt counter increment to prevent parallel brute-force race conditions
    current_attempts = await redis_client.incr(attempts_key)
    if current_attempts > 3:
        await redis_client.delete(db_key)
        await redis_client.delete(attempts_key)
        raise HTTPException(status_code=400, detail="Max verification attempts exceeded. Please request a new OTP.")

    # Constant-time comparison of hashed code
    provided_hash = hashlib.sha256(otp.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(stored_hash, provided_hash):
        raise HTTPException(status_code=400, detail="Invalid OTP code.")
    
    # Successful verification clears OTP keys
    await redis_client.delete(db_key)
    await redis_client.delete(attempts_key)
        
    repo = UserRepository(db)
    user = await repo.get_by_email(email)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
        
    user.is_email_verified = True
    user.token_version = (getattr(user, "token_version", 0) or 0) + 1

    # Link user to creator if verifying OTP from a creator portal
    creator_param = request_data.creator_slug
    if creator_param and not user.client_of_creator_id:
        try:
            c_slug = str(creator_param).strip().lower()
            c_stmt = select(User).where(func.lower(User.creator_store_slug) == c_slug)
            c_res = await db.execute(c_stmt)
            c_obj = c_res.scalar_one_or_none()
            if c_obj and c_obj.id != user.id:
                user.client_of_creator_id = c_obj.id
                user.client_of_creator_slug = c_obj.creator_store_slug
                user.client_of_brand = c_obj.creator_brand_name or c_obj.username
                meta = dict(user.extra_metadata or {})
                meta["client_of_creator_id"] = str(c_obj.id)
                meta["client_of_creator_slug"] = c_obj.creator_store_slug
                meta["client_of_brand"] = c_obj.creator_brand_name or c_obj.username
                user.extra_metadata = meta
        except Exception as e_c:
            logger.info("Creator attribution notice on OTP verify: %s", e_c)

    await db.flush()
    await db.commit()
    await db.refresh(user)
    
    # Delete OTP records on success
    await redis_client.delete(db_key)
    await redis_client.delete(attempts_key)

    from app.services.location_service import update_user_location
    try:
        await update_user_location(user, db, request=request)
    except Exception as err:
        logger.info("Location update notice on OTP verify: %s", err)
    
    user_role_for_token = user.role.value if hasattr(user.role, "value") else str(user.role)
    tv = getattr(user, "token_version", 0)
    access_token = create_access_token(subject=str(user.id), role=user_role_for_token, tv=tv)
    refresh_token = create_refresh_token(subject=str(user.id), tv=tv)

    is_secure = request.url.scheme == "https" or str(settings.ENVIRONMENT).lower() in ("production", "prod")
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=is_secure,
        samesite="none" if is_secure else "lax",
        path="/api/v1/auth",
        max_age=30 * 86400,
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "message": "Email verified successfully!"
    }


class ResendOTPRequest(BaseModel):
    email: str


@router.post("/resend-otp")
async def resend_otp(
    request: Request,
    request_data: ResendOTPRequest,
    db: AsyncSession = Depends(get_db)
):
    await _enforce_ip_otp_limit(request, "resend_otp")
    email = request_data.email.strip().lower()
    
    repo = UserRepository(db)
    user = await repo.get_by_email(email)
    sent = False
    if user and not user.is_email_verified:
        try:
            _, sent = await generate_otp(email, "verify_email")
        except HTTPException as exc:
            if exc.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
                raise
            raise HTTPException(
                status_code=429,
                detail="Too many OTP requests. Please wait 60 seconds before trying again."
            )
    return {
        "status": "otp_required",
        "email": email,
        "sent": sent,
        "message": "A new verification code has been sent." if sent else "Could not deliver verification email. Please check that your email address is correct."
    }


class ForgotPasswordRequest(BaseModel):
    email: str


@router.post("/forgot-password")
async def forgot_password(
    request: Request,
    request_data: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db)
):
    """Send a password reset OTP to the user's email without disclosing account existence or auth type."""
    await _enforce_ip_otp_limit(request, "forgot_password")
    email = request_data.email.strip().lower()

    repo = UserRepository(db)
    user = await repo.get_by_email(email)
    sent = False
    if user and user.hashed_password:
        try:
            _, sent = await generate_otp(email, "reset_password")
        except HTTPException as exc:
            if exc.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
                raise
            sent = False
    return {
        "status": "otp_required",
        "email": email,
        "sent": sent,
        "message": "If an account with password sign-in exists for this email, a reset code has been sent.",
    }


class ResetPasswordRequest(BaseModel):
    email: str
    otp: str
    new_password: str


@router.post("/reset-password")
async def reset_password(
    request: Request,
    request_data: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db)
):
    """Reset user's password using OTP verification."""
    await _enforce_ip_otp_limit(request, "reset_password")
    email = request_data.email.strip().lower()
    otp = request_data.otp.strip()
    new_password = request_data.new_password
    
    redis_client = await _get_required_redis()
    db_key = f"otp:code:reset_password:{email}"
    attempts_key = f"otp:attempts:reset_password:{email}"

    # Verify OTP
    stored_hash = await redis_client.get(db_key)
    if not stored_hash:
        raise HTTPException(status_code=400, detail="OTP expired or no active reset request found.")
        
    # Atomic increment to prevent parallel brute-force race conditions
    current_attempts = await redis_client.incr(attempts_key)
    if current_attempts > 3:
        await redis_client.delete(db_key)
        await redis_client.delete(attempts_key)
        raise HTTPException(status_code=400, detail="Max reset attempts exceeded. Please request a new code.")

    provided_hash = hashlib.sha256(otp.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(stored_hash, provided_hash):
        raise HTTPException(status_code=400, detail="Invalid reset code.")
    
    await redis_client.delete(db_key)
    await redis_client.delete(attempts_key)
    
    # Validate new password strength
    if not is_strong_password(new_password):
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 8 characters long and contain at least one uppercase letter, one lowercase letter, one number, and one special character."
        )
    
    # Find user and update password
    repo = UserRepository(db)
    user = await repo.get_by_email(email)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if user.google_id and not user.hashed_password:
        raise HTTPException(
            status_code=400,
            detail="This account was registered using Google Sign-In and cannot have a manual password set. Please sign in with Google."
        )
    
    from app.core.security import hash_password
    user.hashed_password = hash_password(new_password)
    user.is_email_verified = True  # Implicitly verify email since they proved ownership via OTP
    user.token_version = (getattr(user, "token_version", 0) or 0) + 1
    await db.flush()
    await db.commit()
    await db.refresh(user)
    
    # Clean up OTP keys in redis
    await redis_client.delete(db_key)
    await redis_client.delete(attempts_key)

    # Invalidate all prior active JWT sessions across devices for this account
    try:
        from datetime import timezone
        revocation_ts = int(datetime.now(timezone.utc).timestamp())
        await redis_client.set(f"auth:revoked_before:{user.id}", str(revocation_ts), ex=30 * 86400)
    except Exception as e_rev:
        logger.warning(f"Failed to record token revocation in Redis: {e_rev}")
    
    return {"message": "Password has been reset successfully. You can now sign in with your new password."}


@router.get("/me", response_model=UserResponse)
async def get_me(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> UserResponse:
    """Return the currently authenticated user's profile."""
    from datetime import datetime, timezone
    from app.models.user import UserRole
    user_role_val = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)

    # Subscription expiration removes unused subscription credits but preserves
    # remaining credits the user purchased as standalone top-up packs.
    now_utc = datetime.now(timezone.utc)
    tier = (current_user.subscription_tier or "free").lower()
    user_updated = False

    if tier != "free" and current_user.subscription_expires_at:
        expires = (
            current_user.subscription_expires_at
            if current_user.subscription_expires_at.tzinfo
            else current_user.subscription_expires_at.replace(tzinfo=timezone.utc)
        )
        if expires < now_utc:
            current_user.subscription_tier = "free"
            current_user.subscription_status = "expired"
            current_user.ai_credits = max(0, current_user.purchased_ai_credits or 0)
            user_updated = True
    elif tier == "free" and getattr(current_user, "subscription_status", "") in ("expired", "canceled"):
        paid_credits = max(0, current_user.purchased_ai_credits or 0)
        if (current_user.ai_credits or 0) != paid_credits:
            current_user.ai_credits = paid_credits
            user_updated = True

    if user_updated:
        try:
            from app.services.entitlement_service import (
                EntitlementService,
                sync_extreme_seller_templates,
            )
            ent_svc = EntitlementService(db)
            sub = await ent_svc.get_or_create_user_subscription(current_user)
            sub.plan_id = "free"
            sub.status = "expired"
            db.add(sub)
            await sync_extreme_seller_templates(db, current_user)
        except Exception as e_sub:
            logger.warning(f"Failed to sync subscription record in /me: {e_sub}")
        db.add(current_user)
        await db.commit()
        await db.refresh(current_user)

    # Auto-detect location & currency if missing
    if not current_user.country or not current_user.currency or not current_user.country_code:
        from app.services.location_service import update_user_location
        try:
            await update_user_location(current_user, db, request=request)
        except Exception as err:
            print(f"Location detection notice in /me: {err}")

    masked_user_em = f"{current_user.email[:2]}***@{current_user.email.split('@')[-1]}" if "@" in current_user.email else "user"
    logger.info("[PROFILE FETCH] User: %s | Role: %s | Location: %s (%s)", masked_user_em, user_role_val.upper(), current_user.country, current_user.currency)
    return UserResponse.model_validate(current_user)


@router.post("/detect-location", response_model=UserResponse)
async def detect_and_update_location(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> UserResponse:
    """Explicitly trigger location & currency detection based on client IP or browser locale/timezone."""
    from app.services.location_service import update_user_location
    body = {}
    try:
        body = await request.json()
        if not isinstance(body, dict):
            body = {}
    except Exception:
        body = {}
    await update_user_location(
        current_user,
        db,
        request=request,
        force=True,
        client_country_code=body.get("country_code"),
        client_timezone=body.get("timezone"),
        client_city=body.get("city"),
    )
    return UserResponse.model_validate(current_user)


@router.put("/me", response_model=UserResponse)
@router.patch("/me", response_model=UserResponse)
async def update_me(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> UserResponse:
    """Update the currently authenticated user's profile."""
    data = await request.json()
    
    from app.models.user import UserRole
    if "role" in data and str(data["role"]).lower() == "seller" and current_user.role == UserRole.BUYER:
        current_user.role = UserRole.SELLER

    if "full_name" in data:
        current_user.full_name = data["full_name"]
    if "username" in data:
        current_user.username = data["username"]
    if "bio" in data:
        current_user.bio = data["bio"]
    if "avatar_url" in data:
        current_user.avatar_url = data["avatar_url"]
    if "country" in data:
        current_user.country = data["country"]
    if "country_code" in data:
        current_user.country_code = data["country_code"]
    if "city" in data:
        current_user.city = data["city"]
    if "currency" in data:
        current_user.currency = data["currency"]

    # ── Payout Settings Updates ──────────────────────────────────────────────
    strict_mode = settings.ENVIRONMENT != "test"
    payout_keys_updated = any(k.startswith("payout_") for k in data)
    if payout_keys_updated and strict_mode:
        for field_name in (
            "payout_bank_name",
            "payout_account_number",
            "payout_ifsc_code",
            "payout_account_holder_name",
            "payout_razorpay_vpa",
            "payout_upi_id",
            "payout_stripe_email",
            "payout_paypal_email",
        ):
            val = data.get(field_name)
            if val and is_placeholder_value(str(val)):
                raise HTTPException(
                    status_code=400,
                    detail=f"Placeholder or demo values are not permitted for {field_name}. Please enter real details."
                )

    if "payout_method" in data and data["payout_method"]:
        current_user.payout_method = str(data["payout_method"]).lower().strip()
    if "payout_bank_name" in data:
        current_user.payout_bank_name = str(data["payout_bank_name"]).strip() if data["payout_bank_name"] else None
    if "payout_account_number" in data:
        current_user.payout_account_number = str(data["payout_account_number"]).strip() if data["payout_account_number"] else None
    if "payout_ifsc_code" in data:
        current_user.payout_ifsc_code = str(data["payout_ifsc_code"]).strip() if data["payout_ifsc_code"] else None
    if "payout_account_holder_name" in data:
        current_user.payout_account_holder_name = str(data["payout_account_holder_name"]).strip() if data["payout_account_holder_name"] else None
    if "payout_razorpay_vpa" in data:
        current_user.payout_razorpay_vpa = str(data["payout_razorpay_vpa"]).strip() if data["payout_razorpay_vpa"] else None
    if "payout_upi_id" in data:
        # payout_upi_id is an alias — save to the same razorpay_vpa column
        new_vpa = str(data["payout_upi_id"]).strip() if data["payout_upi_id"] else None
        if new_vpa:
            current_user.payout_razorpay_vpa = new_vpa
    if "payout_stripe_email" in data:
        current_user.payout_stripe_email = str(data["payout_stripe_email"]).strip() if data["payout_stripe_email"] else None
    if "payout_paypal_email" in data:
        current_user.payout_paypal_email = str(data["payout_paypal_email"]).strip() if data["payout_paypal_email"] else None

    # Sync UPI VPA into creator_payout_details so the storefront picks it up correctly
    if payout_keys_updated and current_user.payout_razorpay_vpa:
        _existing_pd = dict(getattr(current_user, "creator_payout_details", None) or {})
        _existing_pd["upi_id"] = current_user.payout_razorpay_vpa
        _existing_pd["razorpay_vpa"] = current_user.payout_razorpay_vpa
        _enabled = list(_existing_pd.get("enabled_methods") or [])
        if "upi" not in _enabled:
            _enabled.append("upi")
            _existing_pd["enabled_methods"] = _enabled
        current_user.creator_payout_details = _existing_pd

    # Track if payout setup has been configured with genuine verified details
    if payout_keys_updated:
        if not strict_mode:
            current_user.is_payout_setup_completed = True
        else:
            if (
                current_user.payout_bank_name
                or current_user.payout_account_number
                or current_user.payout_ifsc_code
                or current_user.payout_account_holder_name
            ):
                ok_bank, bank_err = validate_bank_details(
                    bank_name=current_user.payout_bank_name,
                    account_holder_name=current_user.payout_account_holder_name,
                    account_number=current_user.payout_account_number,
                    ifsc_or_routing=current_user.payout_ifsc_code,
                    country=current_user.country or "IN",
                )
                if not ok_bank:
                    raise HTTPException(status_code=400, detail=bank_err)

            if current_user.payout_razorpay_vpa:
                ok_upi, upi_err = validate_real_upi_vpa(current_user.payout_razorpay_vpa)
                if not ok_upi:
                    raise HTTPException(status_code=400, detail=upi_err)

            payout_details = getattr(current_user, "creator_payout_details", None) or {}
            has_stripe = bool(
                current_user.stripe_connect_id
                and not is_placeholder_value(current_user.stripe_connect_id)
                and payout_details.get("stripe_charges_enabled")
            )
            has_razorpay = bool(
                (payout_details.get("razorpay_account_id") and not is_placeholder_value(payout_details.get("razorpay_account_id")))
                or (payout_details.get("razorpay_fund_account_id") and not is_placeholder_value(payout_details.get("razorpay_fund_account_id")))
            )
            has_bank = bool(
                current_user.payout_bank_name
                and current_user.payout_account_holder_name
                and current_user.payout_account_number
                and current_user.payout_ifsc_code
            )
            has_upi = bool(current_user.payout_razorpay_vpa)
            primary_method = (current_user.payout_method or "").lower()
            if primary_method == "stripe":
                current_user.is_payout_setup_completed = has_stripe
            elif primary_method == "razorpay":
                current_user.is_payout_setup_completed = has_razorpay
            else:
                current_user.is_payout_setup_completed = bool(has_stripe or has_razorpay or has_bank or has_upi)
        
    if "full_name" in data or "avatar_url" in data:
        from app.models.template import Template
        from sqlalchemy import update
        update_vals = {}
        if "full_name" in data:
            update_vals["developer_name"] = data["full_name"]
        if "avatar_url" in data:
            update_vals["developer_avatar"] = data["avatar_url"]
        if update_vals:
            await db.execute(
                update(Template)
                .where(Template.seller_id == current_user.id)
                .values(**update_vals)
            )
        
    await db.flush()
    await db.commit()
    await db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@router.put("/payout-account", response_model=UserResponse)
async def update_payout_account(
    data: PayoutSetupRequest,
    current_user: User = Depends(require_seller_or_admin),
    db: AsyncSession = Depends(get_db)
) -> UserResponse:
    """Setup or update the seller's payout bank account details."""
    if settings.ENVIRONMENT != "test":
        ok_bank, bank_err = validate_bank_details(
            bank_name=data.payout_bank_name,
            account_holder_name=data.payout_account_holder_name,
            account_number=data.payout_account_number,
            ifsc_or_routing=data.payout_ifsc_code,
            country=current_user.country or "IN",
        )
        if not ok_bank:
            raise HTTPException(status_code=400, detail=bank_err)

    current_user.payout_bank_name = data.payout_bank_name
    current_user.payout_account_number = data.payout_account_number
    current_user.payout_ifsc_code = data.payout_ifsc_code
    current_user.payout_account_holder_name = data.payout_account_holder_name
    current_user.is_payout_setup_completed = True
    
    await db.flush()
    await db.commit()
    await db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@router.get("/me/export")
async def export_my_data(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Return a machine-readable export of the user's profile, purchases, payout
    details, and directly user-linked activity. Credential material is omitted.
    """
    from datetime import date, datetime
    from decimal import Decimal
    from enum import Enum
    from uuid import UUID
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy.orm import selectinload
    from app import models

    def json_safe(value, field_name: str = ""):
        if isinstance(value, dict):
            result = {}
            for key, child in value.items():
                lowered = str(key).lower()
                if any(part in lowered for part in ("password", "secret", "token", "credential", "authorization")):
                    result[str(key)] = "[redacted]"
                else:
                    result[str(key)] = json_safe(child, str(key))
            return result
        if isinstance(value, (list, tuple)):
            return [json_safe(child, field_name) for child in value]
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        if isinstance(value, (UUID, Decimal)):
            return str(value)
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, bytes):
            return "[binary data omitted]"
        return value

    def serialize_row(instance) -> dict:
        result = {}
        for attribute in sa_inspect(type(instance)).column_attrs:
            key = attribute.key
            lowered = key.lower()
            if any(part in lowered for part in ("password", "secret", "token", "credential", "authorization")):
                continue
            result[key] = json_safe(getattr(instance, key), key)
        return result

    from app.models.download import Download
    from app.models.order import Order, OrderItem
    from app.models.preview_session import PreviewSession
    from app.models.studio_build import StudioBuild, StudioBuildEvent, StudioBuildMessage
    from app.models.template import Template
    from app.models.withdrawal_request import WithdrawalRequest

    order_stmt = select(Order).options(
        selectinload(Order.items).selectinload(OrderItem.template),
        selectinload(Order.payment),
    ).where(Order.user_id == current_user.id)
    order_res = await db.execute(order_stmt)
    orders = order_res.scalars().all()

    dl_stmt = select(Download).options(selectinload(Download.template)).where(Download.user_id == current_user.id)
    dl_res = await db.execute(dl_stmt)
    downloads = dl_res.scalars().all()

    withdrawals_res = await db.execute(
        select(WithdrawalRequest).where(WithdrawalRequest.seller_id == current_user.id)
    )
    withdrawals = withdrawals_res.scalars().all()

    templates_res = await db.execute(select(Template).where(Template.seller_id == current_user.id))
    owned_templates = templates_res.scalars().all()
    preview_sessions_res = await db.execute(
        select(PreviewSession).where(PreviewSession.user_email == current_user.email)
    )
    preview_sessions = preview_sessions_res.scalars().all()
    build_ids = select(StudioBuild.id).where(StudioBuild.user_id == current_user.id)
    build_messages_res = await db.execute(
        select(StudioBuildMessage).where(StudioBuildMessage.build_id.in_(build_ids))
    )
    build_events_res = await db.execute(
        select(StudioBuildEvent).where(StudioBuildEvent.build_id.in_(build_ids))
    )
    tamper_alerts_res = await db.execute(
        select(models.TamperAlert).where(models.TamperAlert.buyer_email == current_user.email)
    )
    tamper_alerts = tamper_alerts_res.scalars().all()

    commerce_store_data = {"customers": [], "orders": []}
    from app.core.commerce_database import CommerceSessionLocal
    if CommerceSessionLocal is not None:
        from app.models.commerce import CommerceCustomer, CommerceOrder, CommerceOrderItem
        async with CommerceSessionLocal() as commerce_db:
            customers = (await commerce_db.execute(
                select(CommerceCustomer).where(func.lower(CommerceCustomer.email) == current_user.email.lower())
            )).scalars().all()
            customer_ids = [customer.id for customer in customers]
            commerce_store_data["customers"] = [
                {
                    "id": str(customer.id),
                    "site_id": customer.site_id,
                    "full_name": customer.full_name,
                    "email": customer.email,
                    "phone": customer.phone,
                    "created_at": json_safe(customer.created_at),
                }
                for customer in customers
            ]
            if customer_ids:
                commerce_orders = (await commerce_db.execute(
                    select(CommerceOrder)
                    .options(selectinload(CommerceOrder.items))
                    .where(CommerceOrder.customer_id.in_(customer_ids))
                )).scalars().all()
                commerce_store_data["orders"] = [
                    {
                        "id": str(order.id),
                        "site_id": order.site_id,
                        "status": order.status,
                        "payment_status": order.payment_status,
                        "total": json_safe(order.total),
                        "currency": order.currency,
                        "created_at": json_safe(order.created_at),
                        "items": [
                            {
                                "product_id": str(item.product_id),
                                "product_name": item.product_name,
                                "quantity": item.quantity,
                                "unit_price": json_safe(item.unit_price),
                            }
                            for item in order.items
                        ],
                    }
                    for order in commerce_orders
                ]

    linked_activity = {}
    model_names = (
        "AIHistory", "AnalyticsEvent", "AutoHealRegistration", "DemoSession",
        "Deployment", "DeploymentLog", "DeploymentVersion", "Domain",
        "Favorite", "HostingSubscription", "License", "Project", "PromotionalDomainCredit",
        "Review", "SiteIncident", "StudioBuild", "TemplateAccountView",
        "TrialHistory", "UsageLedger", "UserSubscription", "WishlistItem",
    )
    for model_name in model_names:
        model = getattr(models, model_name, None)
        if model is None or "user_id" not in model.__table__.c:
            continue
        rows_result = await db.execute(select(model).where(model.user_id == current_user.id))
        linked_activity[model.__tablename__] = [serialize_row(row) for row in rows_result.scalars().all()]

    return {
        "export_date": datetime.now(timezone.utc).isoformat(),
        "profile": {
            "id": str(current_user.id),
            "email": current_user.email,
            "username": current_user.username,
            "full_name": current_user.full_name,
            "avatar_url": current_user.avatar_url,
            "bio": current_user.bio,
            "country": current_user.country,
            "country_code": current_user.country_code,
            "city": current_user.city,
            "currency": current_user.currency,
            "detected_ip": current_user.detected_ip,
            "role": current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role),
            "is_email_verified": current_user.is_email_verified,
            "is_active": current_user.is_active,
            "ai_credits": current_user.ai_credits,
            "subscription_tier": current_user.subscription_tier,
            "subscription_status": current_user.subscription_status,
            "subscription_expires_at": json_safe(current_user.subscription_expires_at),
            "subscription_id": current_user.subscription_id,
            "auto_renew": current_user.auto_renew,
            "free_domain_claimed": current_user.free_domain_claimed,
            "pro_auto_heal_deployment_id": json_safe(current_user.pro_auto_heal_deployment_id),
            "pro_auto_heal_expires_at": json_safe(current_user.pro_auto_heal_expires_at),
            "stripe_customer_id": current_user.stripe_customer_id,
            "stripe_connect_account_id": current_user.stripe_connect_account_id,
            "razorpay_customer_id": current_user.razorpay_customer_id,
            "google_id": current_user.google_id,
            "facebook_id": current_user.facebook_id,
            "github_id": current_user.github_id,
            "payout": {
                "bank_name": current_user.payout_bank_name,
                "account_number": current_user.payout_account_number,
                "account_holder_name": current_user.payout_account_holder_name,
                "ifsc_code": current_user.payout_ifsc_code,
                "method": current_user.payout_method,
                "stripe_email": current_user.payout_stripe_email,
                "paypal_email": current_user.payout_paypal_email,
                "razorpay_vpa": current_user.payout_razorpay_vpa,
                "creator_details": json_safe(current_user.creator_payout_details or {}),
            },
            "creator_profile": {
                "brand_name": current_user.creator_brand_name,
                "store_slug": current_user.creator_store_slug,
                "logo_url": current_user.creator_logo_url,
                "banner_url": current_user.creator_banner_url,
                "tagline": current_user.creator_tagline,
                "bio": current_user.creator_bio,
                "support_email": current_user.creator_support_email,
                "website": current_user.creator_website,
                "social_links": json_safe(current_user.creator_social_links or {}),
                "storefront_distribution": current_user.storefront_distribution,
                "onboarding_completed": current_user.is_creator_onboarding_completed,
            },
            "extra_metadata": json_safe(current_user.extra_metadata or {}),
            "created_at": json_safe(current_user.created_at),
        },
        "orders": [
            {
                "id": str(o.id),
                "order_number": o.order_number,
                "status": o.status.value if hasattr(o.status, "value") else str(o.status),
                "total": float(o.total),
                "currency": (o.extra_metadata or {}).get("currency", "USD"),
                "created_at": o.created_at.isoformat() if o.created_at else None,
                "metadata": json_safe(o.extra_metadata or {}),
                "payment": serialize_row(o.payment) if o.payment else None,
                "items": [
                    {
                        "template_id": str(item.template_id),
                        "title": item.template.title if item.template else None,
                        "price": float(item.price),
                        "license_type": getattr(item, "license_type", "regular"),
                    }
                    for item in o.items
                ],
            }
            for o in orders
        ],
        "downloads": [
            {
                "id": str(item.id),
                "template_id": str(item.template_id),
                "template_title": item.template.title if item.template else None,
                "format": item.format,
                "ip_address": item.ip_address,
                "created_at": json_safe(item.created_at),
            }
            for item in downloads
        ],
        "withdrawals": [serialize_row(item) for item in withdrawals],
        "templates": [serialize_row(item) for item in owned_templates],
        "preview_sessions": [serialize_row(item) for item in preview_sessions],
        "tamper_alerts": [serialize_row(item) for item in tamper_alerts],
        "studio_build_history": {
            "messages": [serialize_row(item) for item in build_messages_res.scalars().all()],
            "events": [serialize_row(item) for item in build_events_res.scalars().all()],
        },
        "activity": linked_activity,
        "commerce_store_data": commerce_store_data,
        "export_note": "Credential values such as passwords, bearer tokens, and provider secrets are omitted or redacted.",
    }


@router.delete("/me")
async def delete_my_account(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Close the account and remove its personal/payout profile while preserving
    orders, licenses, and financial records needed for account history.
    """
    user_id_str = str(current_user.id)
    original_email = current_user.email
    anonymized_tag = uuid.uuid4().hex[:12]

    # Anonymize personal profile data
    current_user.email = f"anonymized_{anonymized_tag}@privacy.local"
    current_user.username = f"deleted_user_{anonymized_tag[:8]}"
    current_user.full_name = "Deleted User"
    current_user.avatar_url = None
    current_user.bio = None
    current_user.country = None
    current_user.country_code = None
    current_user.city = None
    current_user.detected_ip = None
    current_user.currency = "USD"
    current_user.ai_credits = 0
    current_user.purchased_ai_credits = 0
    current_user.hashed_password = None
    current_user.github_access_token = None
    current_user.google_id = None
    current_user.github_id = None
    current_user.facebook_id = None
    current_user.stripe_customer_id = None
    current_user.stripe_connect_account_id = None
    current_user.razorpay_customer_id = None
    current_user.subscription_id = None
    current_user.subscription_tier = "free"
    current_user.subscription_status = "cancelled"
    current_user.subscription_expires_at = None
    from app.services.entitlement_service import sync_extreme_seller_templates
    await sync_extreme_seller_templates(db, current_user)
    current_user.auto_renew = False
    current_user.free_domain_claimed = False
    current_user.pro_auto_heal_deployment_id = None
    current_user.pro_auto_heal_expires_at = None
    current_user.is_email_verified = False
    current_user.token_version = (getattr(current_user, "token_version", 0) or 0) + 1
    current_user.payout_account_number = None
    current_user.payout_bank_name = None
    current_user.payout_ifsc_code = None
    current_user.payout_account_holder_name = None
    current_user.payout_method = None
    current_user.payout_stripe_email = None
    current_user.payout_paypal_email = None
    current_user.payout_razorpay_vpa = None
    current_user.is_payout_setup_completed = False
    current_user.creator_support_email = None
    current_user.creator_website = None
    current_user.creator_social_links = {}
    current_user.creator_payout_details = {}
    current_user.creator_brand_name = None
    current_user.creator_store_slug = None
    current_user.creator_logo_url = None
    current_user.creator_banner_url = None
    current_user.creator_tagline = None
    current_user.creator_bio = None
    current_user.storefront_distribution = None
    current_user.is_creator_onboarding_completed = False
    current_user.client_of_creator_id = None
    current_user.client_of_creator_slug = None
    current_user.client_of_brand = None
    current_user.extra_metadata = {}
    current_user.is_active = False

    # These records are keyed by email rather than user_id, so clear their
    # identifying customer fields explicitly while retaining non-personal
    # transaction and security history.
    from app.models.preview_session import PreviewSession
    from app.models.tamper_alert import TamperAlert
    from app.models.download import Download
    from app.models.demo_session import DemoSession
    from app.models.analytics import AnalyticsEvent
    preview_result = await db.execute(
        select(PreviewSession).where(PreviewSession.user_email == original_email)
    )
    for preview in preview_result.scalars().all():
        preview.user_email = None
        preview.business_data = None
        preview.generated_content = None
        preview.preview_image_url = None

    alert_result = await db.execute(
        select(TamperAlert).where(TamperAlert.buyer_email == original_email)
    )
    for alert in alert_result.scalars().all():
        alert.buyer_email = None
        alert.ip_address = None
        alert.user_agent = None

    from app.models.incident import SiteIncident
    incident_result = await db.execute(
        select(SiteIncident).where(SiteIncident.reporter_email == original_email)
    )
    for incident in incident_result.scalars().all():
        incident.reporter_email = None
        incident.reporter_name = None

    downloads_result = await db.execute(select(Download).where(Download.user_id == current_user.id))
    for download in downloads_result.scalars().all():
        download.ip_address = None

    demo_result = await db.execute(select(DemoSession).where(DemoSession.user_id == current_user.id))
    for demo in demo_result.scalars().all():
        demo.is_active = False
        demo.ended_at = demo.ended_at or datetime.now(timezone.utc)
        demo.session_token = uuid.uuid4().hex
        demo.custom_draft_id = None
        demo.wiped_summary = None
        demo.data_wiped = True
        demo.wipe_reason = "account_closed"

    analytics_result = await db.execute(select(AnalyticsEvent).where(AnalyticsEvent.user_id == current_user.id))
    for event in analytics_result.scalars().all():
        event.user_id = None
        event.user_agent = None
        event.ip_address = None
        event.referrer = None

    # Account-view rows remain attached to the pseudonymized account so existing
    # aggregate template metrics and referential integrity remain intact.

    # Keep unsettled withdrawal snapshots until the requested payout is resolved;
    # erase recipient details from completed/rejected records but retain amounts/status.
    from app.models.withdrawal_request import WithdrawalRequest
    withdrawal_result = await db.execute(
        select(WithdrawalRequest).where(WithdrawalRequest.seller_id == current_user.id)
    )
    for withdrawal in withdrawal_result.scalars().all():
        withdrawal_status = str(getattr(withdrawal.status, "value", withdrawal.status)).lower()
        if withdrawal_status in {"paid", "rejected"}:
            withdrawal.bank_name = None
            withdrawal.account_number = None
            withdrawal.ifsc_code = None
            withdrawal.account_holder_name = None

    # Commerce customer data lives in a separate database. Revoke its sessions
    # and pseudonymize customer records while retaining merchant order history.
    from app.core.commerce_database import CommerceSessionLocal
    if CommerceSessionLocal is not None:
        from app.models.commerce import CommerceCustomer, CommerceSession
        from sqlalchemy import delete, func
        try:
            async with CommerceSessionLocal() as commerce_db:
                customers = (await commerce_db.execute(
                    select(CommerceCustomer).where(func.lower(CommerceCustomer.email) == original_email.lower())
                )).scalars().all()
                customer_ids = [customer.id for customer in customers]
                if customer_ids:
                    await commerce_db.execute(delete(CommerceSession).where(CommerceSession.customer_id.in_(customer_ids)))
                    from app.core.security import hash_password
                    for customer in customers:
                        customer.full_name = "Deleted Customer"
                        customer.email = f"deleted+{customer.id.hex}@privacy.local"
                        customer.phone = ""
                        customer.password_hash = hash_password(uuid.uuid4().hex + uuid.uuid4().hex)
                await commerce_db.commit()
        except Exception as commerce_error:
            logger.exception("Commerce account erasure failed; account closure was not committed")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Account closure is temporarily unavailable. Please retry shortly.",
            ) from commerce_error

    await db.flush()
    await db.commit()

    # Invalidate all active tokens immediately in Redis
    try:
        redis_client = await get_redis()
        revocation_ts = int(datetime.now(timezone.utc).timestamp())
        await redis_client.set(f"auth:revoked_before:{user_id_str}", str(revocation_ts), ex=30 * 86400)
    except Exception as e_rev:
        logger.warning(f"Failed to record token revocation on account deletion: {e_rev}")

    return {
        "status": "success",
        "message": "Your account has been closed and personal profile and payout details have been cleared. Order and financial records needed for account history are retained.",
    }


