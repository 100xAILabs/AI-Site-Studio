import pytest

from app.services.studio_service import _allows_stock_images, _image_generation_guidance


@pytest.mark.parametrize("brief", [
    "Use CSS illustrations instead of external images.",
    "A tea website with no stock photos.",
    "Build a SaaS landing page without remote images.",
    "Use SVG illustrations only.",
    "Do not use photographs.",
])
def test_explicit_image_opt_out_survives_generation_guidance(brief):
    assert not _allows_stock_images(brief)
    guidance = _image_generation_guidance(brief)
    assert "do not source remote photographs" in guidance
    assert "external image fallbacks" in guidance


@pytest.mark.parametrize("brief", [
    "Build a tea cafe with relevant stock photos.",
    "Use the uploaded images, without a payment gateway.",
    "A SaaS website with no customer testimonials.",
    "No photos supplied. Use relevant stock images.",
])
def test_unrelated_negations_keep_optional_stock_support(brief):
    assert _allows_stock_images(brief)
    assert "not every card requires an image" in _image_generation_guidance(brief)
