import { Link } from "react-router-dom";
import { Store, ArrowRight } from "lucide-react";
import "./StorefrontUnavailableState.css";

/**
 * Shared empty/404 state shown across /creator/:slug/* routes whenever a slug
 * does not exist or has been deactivated after renaming to a new slug.
 */
export default function StorefrontUnavailableState({ slug }) {
  return (
    <div className="sf-unavailable-page">
      <div className="sf-unavailable-card">
        <div className="sf-unavailable-icon">
          <Store className="w-7 h-7" />
        </div>
        <h2 className="sf-unavailable-title">Storefront Link Unavailable</h2>
        <p className="sf-unavailable-copy">
          The storefront <code>/creator/{slug}</code> does not exist, has not completed
          setup, or was deactivated after switching to a new link.
        </p>
        <div className="sf-unavailable-actions">
          <Link to="/marketplace" className="sf-unavailable-btn-primary">
            <span>Explore Global Marketplace</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
          <Link to="/creator/setup" className="sf-unavailable-btn-secondary">
            Launch Your Storefront
          </Link>
        </div>
      </div>
    </div>
  );
}
