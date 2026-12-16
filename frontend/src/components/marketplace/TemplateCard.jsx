"use client";

/**
 * TemplateCard — premium card for marketplace grid (React JSX).
 */

import { useState } from "react";
import Image from "@/components/Image";
import Link from "@/components/Link";
import { motion } from "framer-motion";
import {
  Heart,
  Bookmark,
  Eye,
  ShoppingCart,
  Star,
  Download,
  Zap,
  Moon,
  Check,
} from "lucide-react";
import { cn, formatPrice, formatConvertedPrice, formatNumber, discountPercent } from "@/lib/utils";
import { useCartStore } from "@/store";
import { useCurrencyStore } from "@/store/currencyStore";
import { useAppUser } from "@/lib/auth";
import { usePurchasedTemplateIds } from "@/hooks/usePurchasedTemplateIds";
import "./TemplateCard.css";

const StarRating = ({ rating, count }) => (
  <div className="star-rating-wrapper">
    <div className="star-rating-stars">
      {[1, 2, 3, 4, 5].map((s) => (
        <Star
          key={s}
          className={cn(
            "star-rating-star",
            s <= Math.round(rating) && "active"
          )}
        />
      ))}
    </div>
    <span className="text-xs text-muted-foreground">({formatNumber(count)})</span>
  </div>
);

export default function TemplateCard({
  template,
  onFavorite,
  onWishlist,
  index = 0,
  creatorSlug,
}) {
  const [isHovered, setIsHovered] = useState(false);
  const [imgError, setImgError] = useState(false);
  const { isSignedIn, user } = useAppUser();
  const addToCart = useCartStore((s) => s.addItem);
  const isInCart = useCartStore((s) => s.isInCart(template.id));
  const { userCurrency, rates } = useCurrencyStore();
  const { isPurchased: checkPurchased } = usePurchasedTemplateIds();

  const isPurchased = Boolean(
    template.is_purchased ||
    checkPurchased(template.id) ||
    checkPurchased(template.slug)
  );

  const effectivePrice = Number(template.price) > 0 ? Number(template.price) : 49;
  const templateSlug = template.slug || template.id;
  const effectiveCreatorSlug = creatorSlug;
  const targetLink = effectiveCreatorSlug
    ? `/creator/${effectiveCreatorSlug}/template/${templateSlug}`
    : `/marketplace/${templateSlug}`;

  const handleAddToCart = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (isPurchased) {
      window.location.href = targetLink;
      return;
    }
    addToCart({
      templateId: template.id || template.slug,
      title: template.title || template.displayName,
      price: effectivePrice > 0 ? effectivePrice : 49,
      price_currency: template.price_currency || "USD",
      thumbnail: template.thumbnail_url || template.thumbnail,
      framework: template.framework || "React 19 + Tailwind",
      licenseType: "regular",
      seller_id: template.seller_id,
      creator_slug: creatorSlug,
      creator_brand_name: template.seller?.creator_brand_name || template.developer_name,
    });
  };

  const discount = template.original_price
    ? discountPercent(template.original_price, template.price)
    : 0;

  return (
    <motion.div
      initial={{ opacity: 0, y: 18 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.7, delay: Math.min(index, 11) * 0.07, ease: [0.22, 1, 0.36, 1] }}
      className="group card-outer-wrapper"
      onMouseEnter={() => {
        if (typeof window !== "undefined" && window.matchMedia("(hover: hover) and (min-width: 1024px)").matches) {
          setIsHovered(true);
        }
      }}
      onMouseLeave={() => setIsHovered(false)}
    >
      <Link href={targetLink} className="card-main-link">
        <div className="template-card card-hover">
          {/* Thumbnail / Video Preview */}
          <div className="card-thumbnail-container">
            {!imgError ? (
              <Image
                src={template.thumbnail_url}
                alt={template.title}
                fill
                className="card-thumbnail-img"
                onError={() => setImgError(true)}
                sizes="(max-width: 768px) 100vw, (max-width: 1200px) 50vw, 33vw"
              />
            ) : (
              <div className="card-thumbnail-fallback">
                <span className="fallback-emoji">🎨</span>
              </div>
            )}

            {/* Overlay on hover */}
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: isHovered ? 1 : 0 }}
              transition={{ duration: 0.2 }}
              className="card-hover-overlay"
            >
              <button
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  const demoUrl = effectiveCreatorSlug
                    ? `/creator/${encodeURIComponent(effectiveCreatorSlug)}/demo/${encodeURIComponent(templateSlug || template.id)}`
                    : `/demo/${encodeURIComponent(templateSlug || template.id)}`;
                  window.open(demoUrl, '_blank');
                }}
                className="overlay-btn-preview"
              >
                <Eye className="overlay-icon" />
                Live Demo ↗
              </button>
              {isPurchased ? (
                <button
                  onClick={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    window.location.href = targetLink;
                  }}
                  className="overlay-btn-cart purchased"
                  title="You own this template — View details & download"
                >
                  <Check className="overlay-icon" />
                  Purchased ✓
                </button>
              ) : (
                <button
                  onClick={handleAddToCart}
                  className={cn(
                    "overlay-btn-cart",
                    isInCart ? "in-cart" : "add-to-cart"
                  )}
                >
                  {isInCart ? (
                    <><Check className="overlay-icon" /> Added</>
                  ) : (
                    <><ShoppingCart className="overlay-icon" /> Add to Cart</>
                  )}
                </button>
              )}
            </motion.div>

            {/* Badges */}
            <div className="card-badge-list">
              {template.studio_kind && <span className="card-badge-item">{template.studio_kind === "edited" ? "Edited" : "Raw template"}</span>}
              {isPurchased && (
                <span className="card-badge-item purchased">
                  ✓ Purchased
                </span>
              )}
              {template.is_bestseller && (
                <span className="card-badge-item bestseller">
                  Bestseller
                </span>
              )}
              {template.is_new && (
                <span className="card-badge-item new">
                  New
                </span>
              )}
              {template.is_on_sale && discount > 0 && (
                <span className="card-badge-item onsale">
                  -{discount}%
                </span>
              )}
              {template.is_featured && (
                <span className="card-badge-item featured">
                  Featured
                </span>
              )}
            </div>

            {/* Action buttons */}
            <div className="card-action-list">
              <motion.button
                whileHover={{ scale: 1.1 }}
                whileTap={{ scale: 0.95 }}
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  onFavorite?.(template.id);
                }}
                className={cn(
                  "card-action-btn",
                  template.is_favorited && "favorited"
                )}
                aria-label={template.is_favorited ? "Unfavorite" : "Favorite"}
              >
                <Heart
                  className="card-action-icon"
                />
              </motion.button>
              <motion.button
                whileHover={{ scale: 1.1 }}
                whileTap={{ scale: 0.95 }}
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  onWishlist?.(template.id);
                }}
                className={cn(
                  "card-action-btn",
                  template.is_wishlisted && "wishlisted"
                )}
                aria-label={template.is_wishlisted ? "Remove from wishlist" : "Add to wishlist"}
              >
                <Bookmark
                  className="card-action-icon"
                />
              </motion.button>
            </div>
          </div>

          {/* Card Body */}
          <div className="card-body">
            {/* Title & Meta */}
            <div>
              <div className="card-title-row">
                <h3 className="card-title">
                  {template.title}
                </h3>
                <div className="card-title-badges">
                  {template.has_dark_mode && (
                    <span title="Dark mode">
                      <Moon className="card-meta-icon" />
                    </span>
                  )}
                  {template.is_ai_ready && (
                    <span title="Live Customizable">
                      <Zap className="card-meta-icon ai-ready" />
                    </span>
                  )}
                </div>
              </div>
              <p className="card-desc">
                {template.short_description}
              </p>
            </div>

            {/* Rating */}
            <StarRating rating={template.rating_avg} count={template.rating_count} />

            {/* Stats */}
            <div className="card-meta-row">
              <span className="card-meta-download-span">
                <Download className="card-meta-icon" />
                {formatNumber(template.downloads_count)}
              </span>
              {template.framework && (
                <span className="framework-tag">
                  {template.framework}
                </span>
              )}
              <span>{Math.max(template.included_pages?.length || 0, template.pages_count || 1)} pages</span>
            </div>

            {/* Price Row */}
            <div className="card-price-row">
              <div className="price-val-container">
                {isPurchased ? (
                  <span className="card-purchased-pill">
                    <Check className="w-3 h-3 text-emerald-400" />
                    <span>In Library</span>
                  </span>
                ) : (
                  <>
                    <span className="price-val">
                      {formatPrice(effectivePrice, "USD")}
                    </span>
                    {template.original_price && template.original_price > effectivePrice && (
                      <span className="original-price-val">
                        {formatPrice(template.original_price, "USD")}
                      </span>
                    )}
                  </>
                )}
              </div>
              <span className="card-developer-name" title={template.developer_name || "Site Studio"}>
                {template.developer_name || "Site Studio"}
              </span>
            </div>

            {/* Action Bar (Mobile & Tablet) */}
            <div className="card-mobile-action-bar">
              {isPurchased ? (
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    window.location.href = targetLink;
                  }}
                  className="card-mobile-cart-btn purchased"
                  aria-label="View purchased template in library"
                >
                  <Check className="card-cart-icon text-emerald-400" /> In Library
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleAddToCart}
                  className={cn(
                    "card-mobile-cart-btn",
                    isInCart && "in-cart"
                  )}
                  aria-label={isInCart ? "Item added to cart" : "Add item to cart"}
                >
                  {isInCart ? (
                    <><Check className="card-cart-icon" /> Added</>
                  ) : (
                    <><ShoppingCart className="card-cart-icon" /> Add to Cart</>
                  )}
                </button>
              )}
            </div>
          </div>
        </div>
      </Link>
    </motion.div>
  );
}
