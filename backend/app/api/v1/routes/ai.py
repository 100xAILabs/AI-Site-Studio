"""
AI routes — content generation, SEO, color palettes, template recommendations.
"""

from typing import List, Optional
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.request_limits import enforce_user_limit
from app.models.user import User
from app.services.ai_service import ai_service
from app.services.entitlement_service import EntitlementService

router = APIRouter()
logger = logging.getLogger(__name__)


async def _reserve_ai_credits(db: AsyncSession, user: User, operation: str, metadata: Optional[dict] = None):
    """Atomically reserve credits before a paid provider call starts."""
    entitlements = EntitlementService(db)
    allowed, reason, cost = await entitlements.check_ai_generation_entitlement(user, operation)
    if not allowed:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail=reason)
    deducted, message, _, _ = await entitlements.deduct_ai_credits(
        user=user,
        operation=operation,
        provider="gemini",
        model_name="gemini-1.5-flash",
        metadata=metadata,
    )
    if not deducted:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail=message)
    allocation = dict(getattr(user, "_last_ai_credit_allocation", {}))
    await db.commit()
    return entitlements, cost, allocation


async def _refund_failed_ai_call(db: AsyncSession, entitlements: EntitlementService, user: User, operation: str, cost: int, allocation: dict) -> None:
    """Restore the reservation when the provider call fails before returning output."""
    try:
        await entitlements.refund_ai_credits(
            user=user,
            operation=operation,
            credits=cost,
            allocation=allocation,
            metadata={"reason": "provider_call_failed"},
        )
        await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("Failed to refund AI credit reservation for user %s (%s)", user.id, operation)


class ContentGenerateRequest(BaseModel):
    business_name: str = Field(min_length=1, max_length=200)
    industry: str = Field(min_length=1, max_length=200)
    template_type: str = Field(default="business", max_length=100)
    additional_context: Optional[str] = Field(default=None, max_length=4000)


class SEORequest(BaseModel):
    business_name: str = Field(min_length=1, max_length=200)
    industry: str = Field(min_length=1, max_length=200)
    services: List[str] = Field(default_factory=list, max_length=20)
    location: Optional[str] = Field(default=None, max_length=200)


class ColorPaletteRequest(BaseModel):
    industry: str = Field(min_length=1, max_length=200)
    mood: str = Field(default="professional", max_length=100)


class RecommendRequest(BaseModel):
    description: str = Field(min_length=1, max_length=4000)
    available_categories: List[str] = Field(default_factory=list, max_length=50)


@router.post("/generate-content")
async def generate_content(
    request: ContentGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate website content for a business using AI."""
    await enforce_user_limit(str(current_user.id), "ai-content-generate")
    ent_svc, cost, allocation = await _reserve_ai_credits(
        db, current_user, "content_generation", {"business": request.business_name}
    )

    try:
        result = await ai_service.generate_business_content(
            business_name=request.business_name,
            industry=request.industry,
            template_type=request.template_type,
            additional_context=request.additional_context,
        )
        return result
    except HTTPException:
        await _refund_failed_ai_call(db, ent_svc, current_user, "content_generation", cost, allocation)
        raise
    except (RuntimeError, ValueError) as e:
        await _refund_failed_ai_call(db, ent_svc, current_user, "content_generation", cost, allocation)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        await _refund_failed_ai_call(db, ent_svc, current_user, "content_generation", cost, allocation)
        raise HTTPException(status_code=500, detail=f"AI Service error: {str(e)}")


@router.post("/generate-seo")
async def generate_seo(
    request: SEORequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate SEO meta tags and keywords."""
    await enforce_user_limit(str(current_user.id), "ai-seo-generate")
    ent_svc, cost, allocation = await _reserve_ai_credits(db, current_user, "seo_generation", {"business": request.business_name})

    try:
        res = await ai_service.generate_seo(
            business_name=request.business_name,
            industry=request.industry,
            services=request.services,
            location=request.location,
        )
        return res
    except HTTPException:
        await _refund_failed_ai_call(db, ent_svc, current_user, "seo_generation", cost, allocation)
        raise
    except (RuntimeError, ValueError) as e:
        await _refund_failed_ai_call(db, ent_svc, current_user, "seo_generation", cost, allocation)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        await _refund_failed_ai_call(db, ent_svc, current_user, "seo_generation", cost, allocation)
        raise HTTPException(status_code=500, detail=f"AI Service error: {str(e)}")


@router.post("/color-palette")
async def generate_color_palette(
    request: ColorPaletteRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate a color palette for a business."""
    await enforce_user_limit(str(current_user.id), "ai-palette-generate")
    ent_svc, cost, allocation = await _reserve_ai_credits(db, current_user, "color_palette")

    try:
        res = await ai_service.generate_color_palette(
            industry=request.industry,
            mood=request.mood,
        )
        return res
    except HTTPException:
        await _refund_failed_ai_call(db, ent_svc, current_user, "color_palette", cost, allocation)
        raise
    except (RuntimeError, ValueError) as e:
        await _refund_failed_ai_call(db, ent_svc, current_user, "color_palette", cost, allocation)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        await _refund_failed_ai_call(db, ent_svc, current_user, "color_palette", cost, allocation)
        raise HTTPException(status_code=500, detail=f"AI Service error: {str(e)}")


@router.post("/recommend")
async def recommend_templates(
    request: RecommendRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get AI-powered template category recommendations based on business description."""
    await enforce_user_limit(str(current_user.id), "ai-recommend")
    ent_svc, cost, allocation = await _reserve_ai_credits(
        db, current_user, "template_recommendation", {"description_len": len(request.description)}
    )
    try:
        return await ai_service.recommend_templates(
            user_description=request.description,
            available_categories=request.available_categories,
        )
    except HTTPException:
        await _refund_failed_ai_call(db, ent_svc, current_user, "template_recommendation", cost, allocation)
        raise
    except (RuntimeError, ValueError) as e:
        await _refund_failed_ai_call(db, ent_svc, current_user, "template_recommendation", cost, allocation)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        await _refund_failed_ai_call(db, ent_svc, current_user, "template_recommendation", cost, allocation)
        raise HTTPException(status_code=500, detail=f"AI Service error: {str(e)}")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


@router.post("/chat")
async def chat_assistant(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Chat with the AI Site Studio assistant."""
    await enforce_user_limit(str(current_user.id), "ai-chat")
    ent_svc, cost, allocation = await _reserve_ai_credits(
        db, current_user, "conversational_edit", {"message_len": len(request.message)}
    )

    try:
        res = await ai_service.chat_with_assistant(
            message=request.message,
        )
        
        # Generate audio for the reply in the same request to optimize latency
        tts_reservation = None
        try:
            tts_reservation = await _reserve_ai_credits(
                db, current_user, "text_to_speech", {"source": "chat_reply"}
            )
            audio_data = await ai_service.generate_speech(text=res["reply"])
            import base64
            res["audio"] = base64.b64encode(audio_data).decode("utf-8")
        except HTTPException:
            # The text reply is already available; audio is optional and separately metered.
            if tts_reservation:
                await _refund_failed_ai_call(db, tts_reservation[0], current_user, "text_to_speech", tts_reservation[1], tts_reservation[2])
            res["audio"] = None
        except ValueError as ve:
            if tts_reservation:
                await _refund_failed_ai_call(db, tts_reservation[0], current_user, "text_to_speech", tts_reservation[1], tts_reservation[2])
            print(f"TTS Warning during chat: {ve}")
            res["audio"] = None
        except Exception as e:
            if tts_reservation:
                await _refund_failed_ai_call(db, tts_reservation[0], current_user, "text_to_speech", tts_reservation[1], tts_reservation[2])
            import traceback
            print("Failed to generate TTS audio during chat response:")
            traceback.print_exc()
            res["audio"] = None
            
        return res
    except HTTPException:
        await _refund_failed_ai_call(db, ent_svc, current_user, "conversational_edit", cost, allocation)
        raise
    except Exception as e:
        await _refund_failed_ai_call(db, ent_svc, current_user, "conversational_edit", cost, allocation)
        import traceback
        print("Error in /chat endpoint:")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    voice: str = Field(default="Puck", max_length=40)


@router.post("/text-to-speech")
async def text_to_speech(
    request: TTSRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Convert text to speech using Gemini."""
    await enforce_user_limit(str(current_user.id), "ai-tts")
    ent_svc, cost, allocation = await _reserve_ai_credits(db, current_user, "text_to_speech", {"text_len": len(request.text)})
    try:
        audio_data = await ai_service.generate_speech(
            text=request.text,
            voice=request.voice
        )
        return Response(content=audio_data, media_type="audio/wav")
    except ValueError as ve:
        await _refund_failed_ai_call(db, ent_svc, current_user, "text_to_speech", cost, allocation)
        print(f"TTS Warning: {ve}")
        raise HTTPException(status_code=429, detail=str(ve))
    except Exception as e:
        await _refund_failed_ai_call(db, ent_svc, current_user, "text_to_speech", cost, allocation)
        import traceback
        print("Error in /text-to-speech endpoint:")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


class StreamAIRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=8000)
    feature_name: Optional[str] = Field(default="website_content_generation", max_length=100)


@router.post("/stream")
async def stream_ai_generation(
    request: StreamAIRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Stream AI generated content token-by-token using Server-Sent Events (SSE).
    """
    if not request.prompt or len(request.prompt.strip()) < 3:
        raise HTTPException(status_code=400, detail="Prompt must be at least 3 characters long.")
    await enforce_user_limit(str(current_user.id), "ai-stream")
    ent_svc, cost, allocation = await _reserve_ai_credits(
        db, current_user, "ai_stream", {"feature_name": request.feature_name}
    )

    from fastapi.responses import StreamingResponse
    async def metered_stream():
        yielded_output = False
        try:
            async for chunk in ai_service.stream_ai_content(
                prompt=request.prompt,
                feature_name=request.feature_name or "website_content_generation",
            ):
                yielded_output = True
                yield chunk
        except Exception:
            if not yielded_output:
                await _refund_failed_ai_call(db, ent_svc, current_user, "ai_stream", cost, allocation)
            raise

    return StreamingResponse(metered_stream(), media_type="text/event-stream")
