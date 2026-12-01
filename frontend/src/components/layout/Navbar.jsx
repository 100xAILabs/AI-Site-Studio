"use client";

/**
 * Navbar — Unified segmented editorial navbar used across all AI Site Studio pages,
 * matching the landing page card-pill design.
 */

import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Crown, LogOut, ShoppingBag, ShoppingCart, Sparkles } from "lucide-react";
import { useAppUser, useSignOut } from "@/lib/auth";
import { useCartStore } from "@/store";
import { SiteStudioLogoIcon } from "./SiteStudioLogo";
import "./Navbar.css";

const NAV_ITEMS = [
  { label: "Marketplace", to: "/marketplace", match: (p) => p.startsWith("/marketplace") },
  { label: "Features", hash: "#features", match: () => false },
  { label: "Studio", to: "/studio", match: (p) => p.startsWith("/studio") },
  { label: "Pricing", to: "/pricing", match: (p) => p === "/pricing" || p === "/subscribe" },
  { label: "About", to: "/about", match: (p) => p === "/about" },
];

export default function Navbar({ onScrollTarget }) {
  const { isSignedIn, user } = useAppUser();
  const signOut = useSignOut();
  const location = useLocation();
  const navigate = useNavigate();
  const pathname = location.pathname || "/";
  const cartItems = useCartStore((s) => s.items);

  const [blurred, setBlurred] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const isLandingPage = pathname === "/" || pathname === "/wild";

  const isExtreme =
    isSignedIn &&
    (user?.can_retail_templates ||
      user?.is_extreme_subscriber ||
      ["extreme", "agency", "enterprise"].includes(String(user?.subscription_tier || "").toLowerCase()) ||
      user?.role === "admin" ||
      user?.role === "super_admin");
  const subTier = String(user?.subscription_tier || "free").toLowerCase();

  const sellRoute =
    isExtreme && user?.is_creator_onboarding_completed
      ? "/dashboard?tab=creator-studio"
      : "/creator/setup";

  useEffect(() => {
    const onScroll = () => setBlurred(window.scrollY > 28);
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // Close mobile menu on route change
  useEffect(() => {
    setMobileOpen(false);
  }, [pathname, location.hash]);

  const handleHashClick = (e, hash) => {
    e.preventDefault();
    setMobileOpen(false);
    if (isLandingPage) {
      if (onScrollTarget) {
        onScrollTarget(e, hash);
      } else {
        document.querySelector(hash)?.scrollIntoView({ behavior: "smooth" });
      }
      return;
    }
    navigate(`/${hash}`);
  };

  const displayName =
    user?.name || user?.full_name || (user?.email ? user.email.split("@")[0] : "Creator");

  return (
    <header className="studio-nav-fixed" role="banner">
      <div className={`studio-nav-bg${blurred || !isLandingPage ? " is-visible" : ""}`} aria-hidden="true" />
      <div
        className={`studio-nav-overlay${mobileOpen ? " is-open" : ""}`}
        onClick={() => setMobileOpen(false)}
        aria-hidden="true"
      />

      <div className="studio-nav-container">
        {/* Desktop Segmented Editorial Bar */}
        <nav className="studio-nav-grid" aria-label="Primary navigation">
          <Link to="/" className="studio-nav-brand">
            <SiteStudioLogoIcon className="studio-nav-logo" />
            <span className="studio-nav-brand-text">Site Studio</span>
          </Link>

          {NAV_ITEMS.map((item) => {
            const isActive = item.match(pathname);
            if (item.hash) {
              return (
                <a
                  key={item.label}
                  href={`/${item.hash}`}
                  onClick={(e) => handleHashClick(e, item.hash)}
                  className="studio-nav-card"
                >
                  <span>{item.label}</span>
                </a>
              );
            }
            return (
              <Link
                key={item.label}
                to={item.to}
                className={`studio-nav-card${isActive ? " is-active" : ""}`}
              >
                <span>{item.label}</span>
              </Link>
            );
          })}

          <div className="studio-nav-right">
            {cartItems.length > 0 && (
              <Link
                to="/checkout"
                className="studio-nav-icon-card"
                aria-label={`Cart (${cartItems.length} items)`}
                title="View Cart"
              >
                <ShoppingCart size={16} />
                <span className="studio-nav-cart-badge">{cartItems.length}</span>
              </Link>
            )}

            {isSignedIn ? (
              <>
                <Link
                  to="/dashboard"
                  className={`studio-nav-user-card${pathname.startsWith("/dashboard") ? " is-active" : ""}`}
                  title="Open Dashboard"
                >
                  <span className="studio-nav-avatar">
                    {user?.avatar_url || user?.picture ? (
                      <img src={user.avatar_url || user.picture} alt="" />
                    ) : (
                      displayName[0].toUpperCase()
                    )}
                  </span>
                  <span className="studio-nav-user-meta">
                    <span className="studio-nav-user-name">{displayName}</span>
                    <span
                      className={`studio-nav-tier ${
                        isExtreme ? "is-extreme" : subTier === "pro" ? "is-pro" : "is-free"
                      }`}
                    >
                      {isExtreme ? (
                        <>
                          <Crown size={10} /> Extreme
                        </>
                      ) : subTier === "pro" ? (
                        <>
                          <Sparkles size={10} /> Pro
                        </>
                      ) : (
                        "Free"
                      )}
                    </span>
                  </span>
                </Link>
                <button
                  type="button"
                  onClick={() => signOut()}
                  className="studio-nav-icon-card"
                  title="Log Out"
                  aria-label="Log Out"
                >
                  <LogOut size={15} />
                </button>
              </>
            ) : (
              <Link
                to="/sign-in"
                className={`studio-nav-auth-card${pathname === "/sign-in" ? " is-active" : ""}`}
              >
                <span>Sign In</span>
              </Link>
            )}

            <Link to="/contact" className="studio-nav-cta">
              <span className="studio-nav-cta-wrap">
                <span className="studio-nav-cta-text">Contact Us</span>
                <span aria-hidden="true" className="studio-nav-cta-text is-abs">
                  Contact Us
                </span>
              </span>
            </Link>
          </div>
        </nav>

        {/* Mobile Segmented Bar + Dropdown */}
        <div className="studio-nav-mobile">
          <div className="studio-nav-mobile-bar">
            <Link to="/" className="studio-nav-mobile-brand">
              <SiteStudioLogoIcon className="studio-nav-logo" />
              <span className="studio-nav-brand-text">Site Studio</span>
            </Link>

            <div className="studio-nav-mobile-actions">
              {cartItems.length > 0 && (
                <Link
                  to="/checkout"
                  className="studio-nav-mobile-cart"
                  aria-label={`Cart (${cartItems.length} items)`}
                >
                  <ShoppingCart size={16} />
                  <span className="studio-nav-cart-badge">{cartItems.length}</span>
                </Link>
              )}
              <button
                type="button"
                aria-label="Toggle navigation menu"
                aria-expanded={mobileOpen}
                className={`studio-nav-toggle${mobileOpen ? " is-open" : ""}`}
                onClick={() => setMobileOpen((prev) => !prev)}
              >
                <span className="studio-nav-toggle-line is-top" />
                <span className="studio-nav-toggle-line is-bottom" />
              </button>
            </div>
          </div>

          <div className={`studio-nav-mobile-menu${mobileOpen ? " is-open" : ""}`}>
            <div className="studio-nav-mobile-links">
              <Link to="/" className={`studio-nav-mobile-link${isLandingPage ? " is-active" : ""}`}>
                Home
              </Link>
              {NAV_ITEMS.map((item) =>
                item.hash ? (
                  <a
                    key={item.label}
                    href={`/${item.hash}`}
                    onClick={(e) => handleHashClick(e, item.hash)}
                    className="studio-nav-mobile-link"
                  >
                    {item.label}
                  </a>
                ) : (
                  <Link
                    key={item.label}
                    to={item.to}
                    className={`studio-nav-mobile-link${item.match(pathname) ? " is-active" : ""}`}
                  >
                    {item.label}
                  </Link>
                )
              )}
              <Link
                to={sellRoute}
                className="studio-nav-mobile-link is-highlight"
              >
                <ShoppingBag size={15} />
                <span>Sell a Template · Extreme</span>
              </Link>
              <Link
                to="/contact"
                className={`studio-nav-mobile-link${pathname === "/contact" ? " is-active" : ""}`}
              >
                Contact Us
              </Link>

              <div className="studio-nav-mobile-footer">
                {isSignedIn ? (
                  <>
                    <Link to="/dashboard" className="studio-nav-mobile-btn is-dark">
                      Dashboard ({displayName})
                    </Link>
                    <button
                      type="button"
                      onClick={() => signOut()}
                      className="studio-nav-mobile-btn is-outline"
                    >
                      Log Out
                    </button>
                  </>
                ) : (
                  <>
                    <Link to="/sign-in" className="studio-nav-mobile-btn is-outline">
                      Sign In
                    </Link>
                    <Link to="/get-started" className="studio-nav-mobile-btn is-dark">
                      Get Started Free
                    </Link>
                  </>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}
