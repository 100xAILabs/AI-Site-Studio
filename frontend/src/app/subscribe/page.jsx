"use client";

import { useState, useEffect } from "react";
import { useLocation, useNavigate, Link } from "react-router-dom";
import {
  ShieldCheck,
  CheckCircle2,
  Sparkles,
  Zap,
  ArrowLeft,
  CreditCard,
  Loader2,
  Crown,
  Lock,
  Check,
  Cpu,
  Globe,
  HeartHandshake,
  ArrowRight,
} from "lucide-react";
import Navbar from "@/components/layout/Navbar";
import { useAuthStore } from "@/store/authStore";
import { useAppAuth, useAppUser } from "@/lib/auth";
import { api } from "@/lib/api";

import { PLANS } from "@/lib/plans";
import "./Page.css";

const PLAN_DATA = {
  pro: {
    id: "pro",
    name: "Pro Plan",
    badge: "✦ Most Popular for Creators",
    description: PLANS.pro.description,
    monthlyPrice: PLANS.pro.monthlyPrice,
    annualPrice: PLANS.pro.annualPrice,
    annualEffectiveMonthly: PLANS.pro.annualEffectiveMonthly,
    tokens: PLANS.pro.tokensIncluded,
    deployments: PLANS.pro.deploymentsIncluded,
    color: "#f94406",
    features: PLANS.pro.features.map((f) => f.text),
  },
  extreme: {
    id: "extreme",
    name: "Extreme Plan",
    badge: "⚡ Extreme — Full Platform Power",
    description: PLANS.extreme.description,
    monthlyPrice: PLANS.extreme.monthlyPrice,
    annualPrice: PLANS.extreme.annualPrice,
    annualEffectiveMonthly: PLANS.extreme.annualEffectiveMonthly,
    tokens: PLANS.extreme.tokensIncluded,
    deployments: PLANS.extreme.deploymentsIncluded,
    color: "#10b981",
    features: PLANS.extreme.features.map((f) => f.text),
  },
};

export default function SubscribePage() {
  const location = useLocation();
  const navigate = useNavigate();
  const { getToken } = useAppAuth();
  const { user, isSignedIn, isLoaded } = useAppUser();

  const searchParams = new URLSearchParams(location.search);
  const initialPlan = searchParams.get("plan")?.toLowerCase() === "extreme" ? "extreme" : "pro";
  const initialBilling = searchParams.get("billing")?.toLowerCase() === "monthly" ? "monthly" : "annual";

  const [selectedPlanId, setSelectedPlanId] = useState(initialPlan);
  const [billingCycle, setBillingCycle] = useState(initialBilling);
  const [gateway, setGateway] = useState("razorpay"); // "razorpay" | "stripe"
  const [prices, setPrices] = useState(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [subscribedPlan, setSubscribedPlan] = useState(null);
  const [notice, setNotice] = useState("");
  const [awaitingPayment, setAwaitingPayment] = useState(false);
  const locked = isProcessing || awaitingPayment;
  const price = prices?.[selectedPlanId];
  const plan = PLAN_DATA[selectedPlanId];
  const isAnnual = billingCycle === "annual";
  const totalUsd = price?.[billingCycle + "_price_usd"];
  const totalInr = price?.[billingCycle + "_price_inr"];
  const ready = totalUsd > 0 && totalInr > 0;
  const formatTotal = (value, currency) => value == null ? "…" :
    new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-US", {
      style: "currency", currency, minimumFractionDigits: 0, maximumFractionDigits: 2,
    }).format(value);
  const amount = gateway === "razorpay" ? totalInr : totalUsd;
  const currency = gateway === "razorpay" ? "INR" : "USD";
  const unitMonthlyPrice = ready ? formatTotal(isAnnual ? amount / 12 : amount, currency) : "…";

  useEffect(() => {
    api.get("/subscriptions/plans").then(({ plans }) => {
      const byId = Object.fromEntries(plans.map((p) => [p.id, p]));
      if (!byId.pro || !byId.extreme) throw new Error("Missing plan");
      setPrices(byId);
    }).catch(() => setNotice("Pricing is unavailable. Reload before starting checkout."));
  }, []);

  // Load Razorpay Script dynamically
  const loadRazorpayScript = () => {
    return new Promise((resolve) => {
      if (typeof window !== "undefined" && window.Razorpay) {
        resolve(true);
        return;
      }
      const script = document.createElement("script");
      script.src = "https://checkout.razorpay.com/v1/checkout.js";
      script.async = true;
      script.onload = () => resolve(true);
      script.onerror = () => resolve(false);
      document.body.appendChild(script);
    });
  };

  const handleSubscribe = async () => {
    if (!isSignedIn) {
      navigate("/sign-in?from=" + encodeURIComponent(location.pathname + location.search));
      return;
    }
    if (isProcessing || !ready || awaitingPayment) return;
    setNotice("");
    setIsProcessing(true);
    try {
      const token = await getToken();
      if (gateway === "razorpay" && (!(await loadRazorpayScript()) || !window.Razorpay)) {
        throw new Error("Razorpay could not load. No checkout was started.");
      }
      const res = await api.post("/subscriptions/checkout", {
        plan_id: selectedPlanId, billing_cycle: billingCycle, gateway,
      }, token);
      if (res.gateway !== gateway || res.plan_id !== selectedPlanId || res.billing_cycle !== billingCycle ||
          (gateway === "stripe" ? res.amount_usd !== totalUsd : res.amount !== Math.round(totalInr * 100))) {
        throw new Error("The checkout details changed. Reload to confirm your plan and price.");
      }
      if (gateway === "stripe") {
        if (!res.checkout_url?.startsWith("https://")) throw new Error("Stripe checkout is unavailable.");
        window.location.assign(res.checkout_url);
        return;
      }
      if (!res.subscription_id?.startsWith("sub_") || !res.key_id) {
        throw new Error("Razorpay did not create a recurring subscription.");
      }
      let submitted = false;
      const checkout = new window.Razorpay({
        key: res.key_id, subscription_id: res.subscription_id, name: "Site Studio",
        description: plan.name + " (" + billingCycle + ")",
        prefill: { name: user?.full_name || "", email: user?.email || "" },
        modal: { ondismiss: () => { if (!submitted) setIsProcessing(false); } },
        handler: async () => {
          if (submitted) return;
          submitted = true;
          setAwaitingPayment(true);
          setNotice("Waiting for Razorpay to confirm payment. Please don't pay again.");
          try {
            for (let i = 0; i < 8; i++) {
              if (i) await new Promise((resolve) => setTimeout(resolve, 1500));
              const result = await api.get("/subscriptions/razorpay-status/" + res.subscription_id, token);
              if (result.status === "active" && result.plan_id === selectedPlanId && result.billing_cycle === billingCycle) {
                await useAuthStore.getState().fetchProfile();
                setSubscribedPlan({ name: plan.name, credits: price.included_ai_credits });
                return;
              }
            }
          } catch {
            // A delayed webhook or unavailable network isn't evidence of a failed charge.
          } finally {
            setIsProcessing(false);
          }
          setNotice("Confirmation is pending. Check Billing before starting another payment.");
        },
      });
      checkout.on("payment.failed", () => setNotice("Razorpay could not confirm this payment. Check Billing before retrying."));
      checkout.open();
    } catch (err) {
      setNotice(err?.data?.detail || err?.message || "Checkout could not start. Please try again later.");
      setIsProcessing(false);
    }
  };

  if (subscribedPlan) {
    return (
      <div className="sub-page-wrapper">
        <Navbar />
        <div className="sub-success-container">
          <div className="sub-success-card">
            <div className="sub-success-icon-wrap">
              <Sparkles className="w-8 h-8 text-emerald-400" />
            </div>

            <span className="sub-success-pill">Subscription Active</span>
            <h1 className="sub-success-title">Welcome to {subscribedPlan.name}!</h1>
            <p className="sub-success-desc">
              Razorpay confirmed your payment. Your monthly plan credits reset to the amount shown below. Unused top-ups carry forward.
            </p>

            <div className="sub-success-features-grid">
              <div className="sub-success-feature-box">
                <span className="text-xs text-muted-foreground uppercase font-bold">Monthly Credits</span>
                <span className="text-xl font-extrabold text-foreground mt-1">{subscribedPlan.credits} Tokens</span>
              </div>
              <div className="sub-success-feature-box">
                <span className="text-xs text-muted-foreground uppercase font-bold">Source Code</span>
                <span className="text-xl font-extrabold text-emerald-400 mt-1">100% Watermark Free</span>
              </div>
            </div>

            <div className="sub-success-actions">
              <Link to="/marketplace" className="sub-success-btn primary">
                Browse Marketplace <ArrowRight className="w-4 h-4 ml-1.5" />
              </Link>
              <Link to="/studio" className="sub-success-btn secondary">
                Launch Studio
              </Link>
              <Link to="/dashboard" className="sub-success-btn ghost">
                View Account Dashboard
              </Link>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="sub-page-wrapper">
      <Navbar />

      <div className="sub-container">
        {/* Top Breadcrumb */}
        <div className="sub-top-nav">
          <Link to="/pricing" className="sub-back-link">
            <ArrowLeft className="w-4 h-4" /> Back to Pricing
          </Link>
          <div className="sub-secure-badge">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            <span>Secure subscription checkout</span>
          </div>
        </div>

        {/* Header */}
        <div className="sub-header text-center">
          <div className="sub-plan-badge">{plan.badge}</div>
          <h1 className="sub-main-title">Complete Your {plan.name} Subscription</h1>
          <p className="sub-main-sub">
            Your monthly plan credits reset each month. Unused top-up credits carry forward.
          </p>

          {/* Plan Selector Pills */}
          <div className="sub-tier-selector">
            <button
              type="button"
              disabled={locked}
              onClick={() => setSelectedPlanId("pro")}
              className={`sub-tier-btn ${selectedPlanId === "pro" ? "active" : ""}`}
            >
              <Crown className="w-4 h-4" /> Pro Plan ({formatTotal(prices?.pro.monthly_price_usd, "USD")}/mo)
            </button>
            <button
              type="button"
              disabled={locked}
              onClick={() => setSelectedPlanId("extreme")}
              className={`sub-tier-btn ${selectedPlanId === "extreme" ? "active" : ""}`}
            >
              <Zap className="w-4 h-4" /> Extreme Plan ({formatTotal(prices?.extreme.monthly_price_usd, "USD")}/mo)
            </button>
          </div>

          {/* Billing Cycle Toggle */}
          <div className="sub-cycle-toggle-wrap">
            <button
              type="button"
              disabled={locked}
              onClick={() => setBillingCycle("monthly")}
              className={`sub-cycle-btn ${billingCycle === "monthly" ? "active" : ""}`}
            >
              Monthly Billing
            </button>
            <button
              type="button"
              disabled={locked}
              onClick={() => setBillingCycle("annual")}
              className={`sub-cycle-btn ${billingCycle === "annual" ? "active" : ""}`}
            >
              <span>Annual Billing</span>
              <span className="sub-save-pill">2 Months Free</span>
            </button>
          </div>
        </div>

        {/* 2-Column Checkout Layout */}
        <div className="sub-grid-layout">
          {/* Left Column: Plan Benefits & Features */}
          <div className="sub-left-col">
            <div className="sub-card">
              <div className="sub-card-header">
                <h3 className="sub-card-title">Everything Included in {plan.name}</h3>
                <p className="sub-card-sub">{plan.description}</p>
              </div>

              <div className="sub-features-list">
                {plan.features.map((feature, idx) => (
                  <div key={idx} className="sub-feature-item">
                    <div className="sub-check-icon">
                      <Check className="w-3.5 h-3.5" />
                    </div>
                    <span className="sub-feature-text">{feature}</span>
                  </div>
                ))}
              </div>

              <div className="sub-guarantee-box">
                <HeartHandshake className="w-5 h-5 text-indigo-400 shrink-0" />
                <div className="text-xs text-muted-foreground leading-relaxed">
                  <strong className="text-foreground block mb-0.5">Cancel Anytime Guarantee</strong>
                  Cancel renewal in Billing and keep your access until the paid period ends.
                </div>
              </div>
            </div>
          </div>

          {/* Right Column: Order Summary & Gateway Checkout */}
          <div className="sub-right-col">
            <div className="sub-card sub-summary-card">
              <div className="sub-summary-header">
                <span className="text-xs font-bold uppercase tracking-wider text-muted-foreground">Order Summary</span>
                <span className="sub-gateway-pill">{gateway === "stripe" ? "Stripe Global" : "Razorpay Secure"}</span>
              </div>

              <div className="sub-price-display">
                <div className="flex items-baseline gap-2">
                  <span className="text-3xl font-extrabold text-foreground tracking-tight">
                    {unitMonthlyPrice}
                  </span>
                  <span className="text-sm font-semibold text-muted-foreground">
                    / month
                  </span>
                </div>
                <div className="text-xs text-muted-foreground mt-1">
                  {ready && <>Billed {isAnnual ? "annually" : "monthly"} at {formatTotal(amount, currency)}</>}
                </div>
              </div>

              {/* Payment Gateway Selector */}
              <div className="sub-gateway-selector" style={{ margin: "1rem 0" }}>
                <span className="text-xs font-bold text-foreground block mb-2">Select Payment Method</span>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    disabled={locked}
                    onClick={() => setGateway("razorpay")}
                    className={`sub-gw-btn ${gateway === "razorpay" ? "active" : ""}`}
                  >
                    <CreditCard className="w-4 h-4 text-[#f94406] shrink-0" />
                    <div className="text-left">
                      <div className="font-bold text-xs text-foreground">Razorpay</div>
                      <div className="text-[10px] text-muted-foreground">UPI · Cards · NetBanking (INR)</div>
                    </div>
                  </button>

                  <button
                    type="button"
                    disabled={locked}
                    onClick={() => setGateway("stripe")}
                    className={`sub-gw-btn ${gateway === "stripe" ? "active" : ""}`}
                  >
                    <Globe className="w-4 h-4 text-emerald-400 shrink-0" />
                    <div className="text-left">
                      <div className="font-bold text-xs text-foreground">Stripe</div>
                      <div className="text-[10px] text-muted-foreground">Cards · Apple Pay · USD</div>
                    </div>
                  </button>
                </div>
              </div>

              {/* Gateway-specific pricing preview */}
              <div className="sub-currency-conversion">
                <strong>Total due today {formatTotal(amount, currency)}</strong>
                <div className="text-xs mt-1">{gateway === "razorpay" ? "Razorpay" : "Stripe"} · Recurring {billingCycle} payment</div>
              </div>
              {notice && <div role="status" className="text-sm py-3">{notice} <Link to="/dashboard?tab=billing">View Billing</Link></div>}

              {/* User Account Pill */}
              <div className="sub-user-box">
                <div className="text-xs text-muted-foreground">Account:</div>
                <div className="text-xs font-bold text-foreground truncate">
                  {isSignedIn ? user?.email : "Guest (Sign in required)"}
                </div>
              </div>

              {/* Pay Button */}
              <button
                type="button"
                onClick={handleSubscribe}
                disabled={locked || !ready || !isLoaded}
                className={`sub-pay-btn ${isProcessing ? "loading" : ""}`}
              >
                {awaitingPayment ? "Awaiting confirmation" : isProcessing ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin mr-2" />
                    <span>{gateway === "stripe" ? "Connecting to Stripe..." : "Connecting to Razorpay..."}</span>
                  </>
                ) : (
                  <>
                    <Lock className="w-4 h-4 mr-2" />
                    <span>
                      {gateway === "stripe"
                        ? `Pay ${formatTotal(totalUsd, "USD")} with Stripe Checkout`
                        : `Pay ${formatTotal(totalInr, "INR")} with Razorpay`}
                    </span>
                  </>
                )}
              </button>

              <div className="sub-security-footer">
                <CreditCard className="w-3.5 h-3.5 text-muted-foreground" />
                <span>
                  {gateway === "stripe"
                    ? "Powered by Stripe • 256-Bit SSL • Visa, Mastercard, Apple Pay & Google Pay"
                    : "Powered by Razorpay • UPI, Visa, Mastercard, RuPay & NetBanking"}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>


    </div>
  );
}

