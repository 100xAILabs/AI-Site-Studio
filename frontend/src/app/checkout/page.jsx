"use client";

/**
 * Checkout & Shopping Cart Page - High-fidelity marketplace cart matching design mockup.
 * Supports automated country tax calculation, UPI QR, Razorpay, and Stripe checkout.
 */

export const dynamic = "force-dynamic";

import { useState, useEffect, useMemo } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { useAppAuth, useAppUser } from "@/lib/auth";
import { useMutation, useQueryClient, useQuery } from "@tanstack/react-query";
import "@/app/creator/[slug]/Page.css";
import { navigate } from "@/components/Link";
const useRouter = () => ({
  push: (to) => navigate(to),
  replace: (to) => navigate(to),
});
import {
  CreditCard,
  ShoppingBag,
  ShoppingCart,
  ShieldCheck,
  ShieldAlert,
  Trash2,
  Loader2,
  ArrowRight,
  ArrowLeft,
  Download,
  ScanQrCode,
  CheckCircle2,
  Copy,
  Smartphone,
  Check,
  Clock,
  RotateCcw,
  Lock,
  Globe,
  MapPin,
  Tag,
  Sparkles,
  Crown,
  HelpCircle,
  Shield,
  Zap,
  Headphones,
  ChevronRight,
  X,
  AlertCircle,
  Plus,
  Minus,
  ClipboardList,
  Building2,
  Store,
} from "lucide-react";
import Navbar from "@/components/layout/Navbar";
import { useCartStore } from "@/store";
import { useAuthStore } from "@/store/authStore";
import { api } from "@/lib/api";
import { cn, formatPrice, formatConvertedPrice } from "@/lib/utils";
import { useCurrencyStore } from "@/store/currencyStore";
import { COUNTRY_TAX_RATES, detectBrowserCountry } from "@/lib/tax";
import Image from "@/components/Image";
import Link from "@/components/Link";
import InteractivePaymentModal from "@/components/modals/InteractivePaymentModal";
import { usePurchasedTemplateIds } from "@/hooks/usePurchasedTemplateIds";
import "./Page.css";

const ENABLE_EXTERNAL_GATEWAYS = true;
const getCartSellerGroupKey = (item) => item?.seller_id
  ? `seller:${String(item.seller_id)}`
  : item?.creator_slug
  ? `creator:${String(item.creator_slug).toLowerCase()}`
  : "site-studio";

export default function Checkout() {
  const qc = useQueryClient();
  const { getToken } = useAppAuth();
  const { user } = useAppUser();
  const { userCurrency, rates } = useCurrencyStore();
  const router = useRouter();
  const { isPurchased } = usePurchasedTemplateIds();

  const params = useParams();
  const [searchParams] = useSearchParams();

  const {
    items,
    addItem,
    removeItem,
    clearCart,
    updateQuantity,
    grossSubtotal,
    discountAmount,
    subtotal,
    getTaxDetails,
    total,
    countryCode,
    setCountryCode,
    couponCode,
    couponDiscount,
    couponError,
    couponSuccess,
    applyCoupon,
    removeCoupon,
  } = useCartStore();

  const routeCreatorSlug = params?.creatorSlug;
  const queryCreatorSlug = searchParams?.get("creator");
  const requestedCreatorSlug = routeCreatorSlug || queryCreatorSlug;
  const requestedCreatorItem = requestedCreatorSlug
    ? items.find((item) => String(item.creator_slug || "").toLowerCase() === String(requestedCreatorSlug).toLowerCase())
    : null;
  const groupSeedItem = requestedCreatorSlug ? requestedCreatorItem : (items[0] || null);
  const activeCreatorSlug = requestedCreatorSlug || groupSeedItem?.creator_slug || "";
  const sellerLookupKey = activeCreatorSlug || groupSeedItem?.seller_id || "";

  const displayItems = useMemo(() => {
    if (!items.length || !groupSeedItem) return [];
    const targetKey = getCartSellerGroupKey(groupSeedItem);
    return items.filter((item) => getCartSellerGroupKey(item) === targetKey);
  }, [items, groupSeedItem]);

  const sellerGroupCount = useMemo(
    () => new Set(items.map(getCartSellerGroupKey)).size,
    [items]
  );

  const {
    data: sellerStorefront,
    isLoading: isLoadingSellerPaymentOptions,
    isError: sellerPaymentOptionsFailed,
  } = useQuery({
    queryKey: ["cart-seller-storefront", sellerLookupKey],
    queryFn: () => api.get(`/creator/storefront/${encodeURIComponent(sellerLookupKey)}`),
    enabled: Boolean(sellerLookupKey),
    staleTime: 30_000,
  });
  const sellerPaymentOptions = sellerStorefront?.payment_options || null;
  // Dedicated storefront sellers use their own connected account. Ordinary
  // marketplace listings continue to use Site Studio's platform account.
  const isCreatorStoreGroup = sellerStorefront
    ? Boolean(sellerStorefront.has_creator_store)
    : Boolean(activeCreatorSlug);
  const sellerCheckoutSlug = isCreatorStoreGroup ? sellerStorefront?.store_slug : "";

  const initialOrderCurrency = String(displayItems[0]?.price_currency || "USD").toUpperCase();
  const initialGateway = initialOrderCurrency === "INR" || countryCode === "IN" ? "razorpay" : "stripe";
  const [paymentGateway, setPaymentGateway] = useState(initialGateway); // "razorpay" | "stripe"
  const [paymentMethod, setPaymentMethod] = useState(initialGateway); // "razorpay" | "stripe"
  const [authToken, setAuthToken] = useState(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [stripeVerifying, setStripeVerifying] = useState(false);
  const [checkoutNotice, setCheckoutNotice] = useState("");
  const [paymentStep, setPaymentStep] = useState("cart"); // "cart" | "paying" | "success"
  const [freeDownloadsComplete, setFreeDownloadsComplete] = useState(false);
  const [initiatedOrder, setInitiatedOrder] = useState(null);
  const [initiatedPayment, setInitiatedPayment] = useState(null);
  const [modalPaymentData, setModalPaymentData] = useState(null);
  const [promoInput, setPromoInput] = useState("");
  const [purchasedTemplates, setPurchasedTemplates] = useState([]);
  const [purchasedTokenPack, setPurchasedTokenPack] = useState(null);
  const [copiedKeyId, setCopiedKeyId] = useState(null);
  const [copiedCmdId, setCopiedCmdId] = useState(null);

  const removePurchasedCartItems = (purchasedItems) => {
    const purchasedIds = new Set(
      (purchasedItems || [])
        .map((item) => String(item.template_id || item.templateId || item.id || ""))
        .filter(Boolean)
    );
    if (!purchasedIds.size) return;
    const remainingItems = useCartStore.getState().items.filter(
      (item) => !purchasedIds.has(String(item.templateId || item.id || ""))
    );
    purchasedIds.forEach((id) => removeItem(id));
    if (remainingItems.length === 0) clearCart();
  };

  const continueWithRemainingCart = () => {
    setCheckoutNotice("");
    setPaymentStep("cart");
  };

  const handleSelectPaymentMethod = (method) => {
    const gateway = method === "stripe" ? "stripe" : "razorpay";
    setPaymentMethod(gateway);
    setPaymentGateway(gateway);
  };

  const [liveRate, setLiveRate] = useState(94.834);

  // Auto-detect user country from URL param, profile, or browser locale
  useEffect(() => {
    if (typeof window !== "undefined") {
      const qCountry = new URLSearchParams(window.location.search).get("country");
      if (qCountry && COUNTRY_TAX_RATES[qCountry.toUpperCase()]) {
        setCountryCode(qCountry.toUpperCase());
        return;
      }
    }
    const detected = (user?.country_code || user?.country || detectBrowserCountry() || "IN").toUpperCase();
    if (detected && detected !== countryCode) {
      setCountryCode(detected);
    }
  }, [user]);

  useEffect(() => {
    getToken().then(setAuthToken).catch(() => { });
    api
      .get("/payment/exchange-rate")
      .then((res) => {
        if (res?.rate) setLiveRate(res.rate);
      })
      .catch(() => { });
  }, []);

  // ── Handle Stripe Return (Redirect from Stripe Hosted Checkout) ────────────
  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const isSuccess = params.get("success") === "true";
    const isCancelled = params.get("cancelled") === "true";
    const orderId = params.get("order_id");
    const sessionId = params.get("session_id");

    if (isCancelled) {
      setCheckoutNotice("Stripe checkout was cancelled. Your items remain saved in your cart.");
      window.history.replaceState({}, "", "/checkout");
      return;
    }

    if (isSuccess && orderId && sessionId) {
      setStripeVerifying(true);
      (async () => {
        try {
          const tok = authToken || (await getToken());
          // 1. Verify payment session with backend Stripe verification endpoint
          await api.post(
            "/payment/verify",
            {
              order_id: orderId,
              gateway: "stripe",
              gateway_order_id: sessionId,
              gateway_payment_id: sessionId,
              gateway_signature: "stripe_checkout_success",
            },
            tok
          );

          // 2. Fetch completed order details from database
          const orderRes = await api.get(`/orders/${orderId}`, tok);
          if (orderRes) {
            await handleCompleteSuccessFlow(orderRes);
            setPaymentStep("success");
            window.history.replaceState({}, "", "/checkout");
          }
        } catch (err) {
          console.error("Stripe verification check:", err);
          try {
            const tok = authToken || (await getToken());
            const orderRes = await api.get(`/orders/${orderId}`, tok);
            if (orderRes?.status === "completed") {
              await handleCompleteSuccessFlow(orderRes);
              setPaymentStep("success");
              window.history.replaceState({}, "", "/checkout");
              return;
            }
          } catch (_) {}
          setCheckoutNotice("Payment completed on Stripe! Your license is active in Purchased Templates.");
        } finally {
          setStripeVerifying(false);
        }
      })();
    }
  }, [authToken]);

  const handleDownloadItem = async (templateId) => {
    try {
      const token = authToken || await getToken();
      await api.download(`/templates/${templateId}/download-package?format=zip&license=regular`, token, `template-${templateId}.zip`);
    } catch (err) {
      alert("Download failed: " + (err?.message || "Please re-try from Dashboard"));
    }
  };

  const handleCopyKey = (keyId, text) => {
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(text);
    }
    setCopiedKeyId(keyId);
    setTimeout(() => setCopiedKeyId(null), 2500);
  };

  const handleCopyCmd = (cmdId, text) => {
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(text);
    }
    setCopiedCmdId(cmdId);
    setTimeout(() => setCopiedCmdId(null), 2500);
  };

  const handleCompleteSuccessFlow = async (orderToProcess) => {
    const ord = orderToProcess || initiatedOrder;
    if (!ord) return;

    setInitiatedOrder(ord);

    const isCreditPackOrder =
      Boolean(ord?.isPack) ||
      ord?.extra_metadata?.type === "ai_credits" ||
      String(ord?.notes || "").startsWith("AI Compute Top-Up") ||
      directCheckoutItem?.type === "pack";

    if (isCreditPackOrder) {
      const creditsAdded = Number(
        ord?.extra_metadata?.credits_to_add || ord?.credits || directCheckoutItem?.credits || 0
      );
      setPurchasedTemplates([]);
      setPurchasedTokenPack({
        credits: creditsAdded,
        title: ord?.packTitle || directCheckoutItem?.title || ord?.notes || "Studio Compute Tokens",
        badge: directCheckoutItem?.badge || "Pay-As-You-Go · No Subscription",
      });

      try {
        await useAuthStore.getState().fetchProfile();
      } catch (e) {
        console.warn("Could not refresh user credits after token top-up:", e);
      }

      qc.invalidateQueries({ queryKey: ["orders"] });
      qc.invalidateQueries({ queryKey: ["dashboard-stats"] });
      qc.invalidateQueries({ queryKey: ["user-subscription"] });
      qc.invalidateQueries({ queryKey: ["billing-report"] });
      qc.invalidateQueries({ queryKey: ["studio-quota"] });
      qc.invalidateQueries({ queryKey: ["deployments"] });

      setPaymentStep("success");
      return;
    }

    setPurchasedTokenPack(null);

    // Capture this seller's items; other sellers' unpaid items must stay in cart.
    const rawItems = (ord.items && ord.items.length > 0) ? ord.items : displayItems;
    const resolvedItems = rawItems.map((item) => {
      const match = items.find((ci) => (ci.templateId || ci.id) === (item.template_id || item.id));
      return {
        ...item,
        id: item.template_id || item.id,
        template_id: item.template_id || item.id,
        title: item.title || match?.title || "Modern Template Package",
        thumbnail: item.thumbnail_url || item.thumbnail || match?.thumbnail || "",
        framework: item.framework || match?.framework || "HTML",
        price: item.price || match?.price || 0,
        slug: item.slug || match?.slug || "",
        seller_id: item.seller_id || match?.seller_id,
        creator_slug: item.creator_slug || match?.creator_slug,
        creator_brand_name: item.creator_brand_name || match?.creator_brand_name,
      };
    });
    setPurchasedTemplates(resolvedItems);

    const downloadToken = authToken || await getToken();
    for (const item of resolvedItems) {
      try {
        await api.download(`/templates/${item.template_id}/download-package?format=zip&license=regular`, downloadToken, `template-${item.template_id}.zip`);
      } catch (e) {
        console.error("Auto-download failed for template " + item.template_id, e);
      }
    }

    qc.invalidateQueries({ queryKey: ["orders"] });
    qc.invalidateQueries({ queryKey: ["dashboard-stats"] });
    qc.invalidateQueries({ queryKey: ["purchased-templates"] });

    setPaymentStep("success");
    removePurchasedCartItems(resolvedItems);
  };

  // Create Order Mutation with automatic country_code
  const createOrderMutation = useMutation({
    mutationFn: () =>
      api.post(
        "/orders",
        {
          items: displayItems.map((i) => ({
            template_id: i.templateId || i.id,
            license_type: i.licenseType || "regular",
          })),
          coupon_code: couponCode || undefined,
          country_code: countryCode,
          creator_slug: sellerCheckoutSlug || undefined,
          marketplace_cart_checkout: true,
        },
        authToken ?? undefined
      ),
  });

  // Initiate Payment Mutation
  const initiatePaymentMutation = useMutation({
    mutationFn: ({ orderId, gateway }) =>
      api.post("/payment/initiate", { order_id: orderId, gateway }, authToken ?? undefined),
  });

  // Verify Payment Mutation
  const verifyPaymentMutation = useMutation({
    mutationFn: (payload) => api.post("/payment/verify", payload, authToken ?? undefined),
  });

  // Load Razorpay Script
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

  const handleOpenRazorpay = async (order, payInfo) => {
    const targetOrder = order || initiatedOrder;
    const targetPay = payInfo || initiatedPayment;
    if (!targetOrder || !targetPay) return;

    setIsProcessing(true);

    const isMock = targetPay.key_id === "rzp_test_mockkey" || String(targetPay.gateway_order_id || "").startsWith("rzp_mock_");

    const loaded = await loadRazorpayScript();
    if (!loaded && !isMock) {
      alert("Failed to load Razorpay SDK. Please check your internet connection.");
      setIsProcessing(false);
      return;
    }

    if (isMock || !window.Razorpay) {
      setIsProcessing(false);
      alert("There is some issue connecting to Razorpay right now. Please try again later.");
      return;
    }

    const options = {
      key: targetPay.key_id,
      amount: targetPay.amount,
      currency: targetPay.currency || "INR",
      name: "Site Studio",
      description: `Order #${targetOrder.order_number || targetOrder.id?.slice(0, 8)}`,
      order_id: targetPay.gateway_order_id,
      prefill: {
        name: user?.name || user?.full_name || user?.email?.split("@")[0] || "",
        email: user?.email || "",
      },
      theme: { color: "#f94406" },
      handler: async function (response) {
        setIsProcessing(true);
        try {
          await verifyPaymentMutation.mutateAsync({
            order_id: targetOrder.id,
            gateway: "razorpay",
            gateway_payment_id: response.razorpay_payment_id,
            gateway_order_id: response.razorpay_order_id,
            gateway_signature: response.razorpay_signature,
          });
          await handleCompleteSuccessFlow(targetOrder);
        } catch (err) {
          console.error("Payment verification failed:", err);
          alert(err?.response?.data?.detail || "Payment verification failed. Please try again.");
        } finally {
          setIsProcessing(false);
        }
      },
      modal: {
        ondismiss: function () {
          setIsProcessing(false);
        },
      },
    };

    try {
      const rzp = new window.Razorpay(options);
      rzp.on("payment.failed", function (response) {
        alert(`Payment Failed: ${response.error?.description || "Transaction failed"}`);
        setIsProcessing(false);
      });
      rzp.open();
    } catch (e) {
      console.error("Razorpay initialization error:", e);
      setIsProcessing(false);
      alert("Could not launch Razorpay checkout modal.");
    }
  };

  const handleConfirmModalPayment = async (paymentDetails) => {
    if (!modalPaymentData?.order) return;
    const targetOrder = modalPaymentData.order;
    const targetPay = modalPaymentData.payInfo;

    setIsProcessing(true);
    try {
      await verifyPaymentMutation.mutateAsync({
        order_id: targetOrder.id,
        gateway: targetOrder.gateway || "razorpay",
        gateway_payment_id: `pay_auth_${Date.now()}`,
        gateway_order_id: targetPay?.gateway_order_id || `rzp_auth_${Date.now()}`,
        gateway_signature: "auth_signature_verified",
      });
      setModalPaymentData(null);
      await handleCompleteSuccessFlow(targetOrder);
    } catch (err) {
      console.error("Payment authorization failed:", err);
      alert(err?.response?.data?.detail || "Payment authorization failed. Please try again.");
    } finally {
      setIsProcessing(false);
    }
  };

  const handleCheckout = async () => {
    if (!hasCartItems) return;
    if (isMixedCurrencyCart) {
      setCheckoutNotice("Checkout requires items in one currency. Split USD and INR items into separate orders.");
      return;
    }
    if (!directCheckoutItem && !["USD", "INR"].includes(orderCurrency)) {
      setCheckoutNotice("Site Studio checkout currently supports USD and INR orders.");
      return;
    }
    if (!authToken) {
      const returnUrl = typeof window !== "undefined" ? (window.location.pathname + window.location.search) : "/checkout";
      router.push(`/sign-in?from=${encodeURIComponent(returnUrl)}`);
      return;
    }
    setCheckoutNotice("");
    setIsProcessing(true);

    try {
      // 1. Direct Compute Token Pack Checkout (Razorpay or Stripe)
      if (directCheckoutItem?.type === "pack") {
        const payInfo = await api.post("/payment/purchase-tokens", {
          pack_id: directCheckoutItem.id,
          gateway: paymentGateway,
        }, authToken);

        const orderObj = {
          id: payInfo.order_id,
          order_number: payInfo.order_number,
          total: payInfo.price,
          gateway: paymentGateway,
          isPack: true,
          credits: payInfo.credits_to_add || directCheckoutItem.credits,
          packTitle: directCheckoutItem.title,
          extra_metadata: {
            type: "ai_credits",
            pack_id: directCheckoutItem.id,
            credits_to_add: payInfo.credits_to_add || directCheckoutItem.credits,
          },
        };
        setInitiatedOrder(orderObj);
        setInitiatedPayment(payInfo);

        if (paymentGateway === "stripe") {
          if (payInfo.checkout_url && !payInfo.checkout_url.includes("mock_stripe=true")) {
            window.location.href = payInfo.checkout_url;
            return;
          }
          setCheckoutNotice("Stripe did not return a checkout link. Check the Site Studio Stripe configuration and try again.");
          setIsProcessing(false);
          return;
        }

        await handleOpenRazorpay(orderObj, payInfo);
        return;
      }

      // 2. Regular Marketplace Templates Checkout (Razorpay or Stripe)
      const order = await createOrderMutation.mutateAsync();
      order.gateway = paymentGateway;
      setInitiatedOrder(order);

      // If order is free or completed, skip payment gateway entirely
      if (order?.status === "completed" || Number(order?.total || 0) === 0 || Number(cartTotal || 0) === 0) {
        removePurchasedCartItems(order.items || displayItems);
        setPaymentStep("success");
        setIsProcessing(false);
        return;
      }

      const payInfo = await initiatePaymentMutation.mutateAsync({
        orderId: order.id,
        gateway: paymentGateway,
      });
      setInitiatedPayment(payInfo);

      if (payInfo?.status === "completed" || payInfo?.free) {
        removePurchasedCartItems(order.items || displayItems);
        setPaymentStep("success");
        setIsProcessing(false);
        return;
      }

      if (paymentGateway === "stripe") {
        if (payInfo.checkout_url && !payInfo.checkout_url.includes("mock_stripe=true")) {
          window.location.href = payInfo.checkout_url;
          return;
        }
        setCheckoutNotice("Stripe did not return a checkout link. Check the Site Studio Stripe configuration and try again.");
        setIsProcessing(false);
        return;
      }

      await handleOpenRazorpay(order, payInfo);
    } catch (err) {
      console.error("Checkout submission failed:", err);
      const message = err?.data?.detail || err?.response?.data?.detail || err?.message || "Order creation failed. Please try again.";
      if (paymentGateway === "stripe") {
        setCheckoutNotice(message);
      } else {
        alert(message);
      }
      setIsProcessing(false);
    }
  };

  // Direct plan or token pack checkout extraction
  const planParam = searchParams.get("plan");
  const billingParam = searchParams.get("billing") || "annual";
  const packParam = searchParams.get("pack");

  let directCheckoutItem = null;
  const userTier = (user?.subscription_tier || "free").toLowerCase();
  const isExtremeUser = ["extreme", "agency", "enterprise"].includes(userTier);
  const isProUser = userTier === "pro";

  if (planParam && ["pro", "agency", "extreme"].includes(planParam.toLowerCase())) {
    const isPro = planParam.toLowerCase() === "pro";
    const isAnnual = billingParam.toLowerCase() === "annual";
    const monthlyRate = isPro ? (isAnnual ? 15.00 : 19.00) : (isAnnual ? 40.00 : 50.00);
    const totalPrice = isAnnual ? monthlyRate * 12 : monthlyRate;

    directCheckoutItem = {
      type: "plan",
      id: planParam.toLowerCase(),
      billingCycle: isAnnual ? "annual" : "monthly",
      title: isPro ? "Pro Creator Subscription Plan" : "Extreme Plan Subscription",
      subtitle: isPro
        ? `150 Automation Credits / mo · 3 Live Deployments · 1 Site Auto-Heal · 40% Token Discount (${isAnnual ? "Billed Annually ($180/yr)" : "$19.00 / month"})`
        : `1,000+ Automation Credits / mo · Free Deployments · Unlimited Auto-Heal · Template Reselling (${isAnnual ? "Billed Annually ($480/yr)" : "$50.00 / month"})`,
      price: totalPrice,
      monthlyPrice: monthlyRate,
      badge: isPro ? "✦ Pro Creator Subscription" : "⚡ Extreme Plan Subscription",
      thumbnail: isPro
        ? "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?w=600&auto=format&fit=crop&q=80"
        : "https://images.unsplash.com/photo-1634017839464-5c339ebe3cb4?w=600&auto=format&fit=crop&q=80",
    };
  } else if (packParam && ["tokens_50", "tokens_200", "tokens_500"].includes(packParam.toLowerCase())) {
    const packsMap = {
      tokens_50: {
        price: isExtremeUser ? 4.00 : isProUser ? 6.00 : 10.00,
        credits: 50,
        title: "Starter Compute Pack (50 Automation Tokens)",
        subtitle: isExtremeUser
          ? "50 Automation Credits (Extreme Tier 60% Discount Applied)"
          : isProUser
          ? "50 Automation Credits (Pro Tier 40% Discount Applied)"
          : "50 Automation Credits for section fills, code generation, and repairs",
        badge: isExtremeUser ? "Extreme 60% OFF" : isProUser ? "Pro 40% OFF" : "Compute Pack",
      },
      tokens_200: {
        price: isExtremeUser ? 12.00 : isProUser ? 18.00 : 30.00,
        credits: 200,
        title: "Creator Compute Pack (200 Automation Tokens)",
        subtitle: isExtremeUser
          ? "200 Automation Credits (Extreme Tier 60% Discount Applied)"
          : isProUser
          ? "200 Automation Credits (Pro Tier 40% Discount Applied)"
          : "200 Automation Credits for continuous multi-site builds and revisions",
        badge: isExtremeUser ? "Extreme 60% OFF" : isProUser ? "Pro 40% OFF" : "Popular Compute Pack",
      },
      tokens_500: {
        price: isExtremeUser ? 24.00 : isProUser ? 35.00 : 60.00,
        credits: 500,
        title: "Studio Fleet Pack (500 Automation Tokens)",
        subtitle: isExtremeUser
          ? "500 Automation Credits (Extreme Tier 60% Discount Applied)"
          : isProUser
          ? "500 Automation Credits (Pro Tier 40% Discount Applied)"
          : "500 Automation Credits for high-volume builds and full-scale deployments",
        badge: isExtremeUser ? "Extreme 60% OFF" : isProUser ? "Pro 40% OFF" : "Fleet Compute Pack",
      },
    };
    const p = packsMap[packParam.toLowerCase()];
    if (p) {
      directCheckoutItem = {
        type: "pack",
        id: packParam.toLowerCase(),
        title: p.title,
        subtitle: p.subtitle,
        price: p.price,
        credits: p.credits,
        badge: p.badge,
        thumbnail: "https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=600&auto=format&fit=crop&q=80",
      };
    }
  }

  const hasCartItems = Boolean(directCheckoutItem || displayItems.length > 0);
  const cartCurrencies = new Set(displayItems.map((item) => String(item.price_currency || "USD").toUpperCase()));
  const isMixedCurrencyCart = !directCheckoutItem && cartCurrencies.size > 1;
  const orderCurrency = String(
    directCheckoutItem?.price_currency || displayItems[0]?.price_currency || "USD"
  ).toUpperCase();
  const sellerStripeEnabled = !isCreatorStoreGroup || Boolean(sellerPaymentOptions?.stripe?.enabled);
  const sellerRazorpayEnabled = !isCreatorStoreGroup || Boolean(sellerPaymentOptions?.razorpay?.enabled);
  const stripeSupported = sellerStripeEnabled && orderCurrency === "USD" && (isCreatorStoreGroup || countryCode !== "IN");
  const razorpaySupported = sellerRazorpayEnabled && ["USD", "INR"].includes(orderCurrency) && (isCreatorStoreGroup || countryCode === "IN" || orderCurrency === "INR");
  const sellerPrimaryGateway = sellerPaymentOptions?.primary;
  const currencyGateway = isCreatorStoreGroup
    ? sellerPrimaryGateway === "razorpay" && razorpaySupported
      ? "razorpay"
      : sellerPrimaryGateway === "stripe" && stripeSupported
      ? "stripe"
      : countryCode === "IN" && razorpaySupported
      ? "razorpay"
      : stripeSupported
      ? "stripe"
      : razorpaySupported
      ? "razorpay"
      : "razorpay"
    : orderCurrency === "INR" || countryCode === "IN" ? "razorpay" : "stripe";
  const selectedGatewaySupported = paymentMethod === "stripe" ? stripeSupported : razorpaySupported;

  useEffect(() => {
    setPaymentGateway(currencyGateway);
    setPaymentMethod(currencyGateway);
  }, [currencyGateway]);

  // Pricing calculation - strictly template fee (zero extra tax)
  const cartSubtotal = directCheckoutItem
    ? directCheckoutItem.price
    : displayItems.reduce((sum, i) => sum + (Number(i.price) || 0) * (i.quantity || 1), 0);
  const cartTax = 0;
  const cartTotal = cartSubtotal;
  const totalItemCount = directCheckoutItem ? 1 : displayItems.reduce((sum, i) => sum + (i.quantity || 1), 0);
  const taxDetails = typeof getTaxDetails === "function" ? getTaxDetails() : null;

  // Active currency dynamically based on detected country (or UPI gateway)
  const activeCurrency = (
    paymentGateway === "stripe"
      ? "USD"
      : paymentGateway === "upi" || paymentGateway === "razorpay" || countryCode === "IN"
      ? "INR"
      : userCurrency || taxDetails?.currency || "USD"
  ).toUpperCase();

  // Exchange rates with fallback support
  const exchangeRates = {
    USD: 1.0,
    INR: liveRate || 94.834,
    EUR: rates?.EUR || 0.92,
    GBP: rates?.GBP || 0.78,
    CAD: rates?.CAD || 1.36,
    AUD: rates?.AUD || 1.52,
    JPY: rates?.JPY || 154.20,
    AED: rates?.AED || 3.67,
    SGD: rates?.SGD || 1.34,
    BRL: rates?.BRL || 5.65,
  };

  // Currency Formatter - dynamically converts and formats according to country currency
  const formatMoney = (usdAmount) => {
    const num = Number(usdAmount) || 0;
    const curr = activeCurrency;
    const rate = exchangeRates[curr] || 1.0;
    const converted = orderCurrency === "INR" ? num : num * rate;

    if (curr === "INR") {
      return `₹${converted.toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`;
    }
    if (curr === "EUR") {
      return `€${converted.toLocaleString("de-DE", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`;
    }
    if (curr === "GBP") {
      return `£${converted.toLocaleString("en-GB", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`;
    }
    if (curr === "CAD") {
      return `CA$${converted.toLocaleString("en-CA", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`;
    }
    if (curr === "AUD") {
      return `AU$${converted.toLocaleString("en-AU", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`;
    }
    if (curr === "JPY") {
      return `¥${Math.round(converted).toLocaleString("ja-JP")}`;
    }
    if (curr === "SGD") {
      return `S$${converted.toLocaleString("en-SG", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`;
    }
    if (curr === "AED") {
      return `AED ${converted.toLocaleString("en-AE", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`;
    }
    // Default USD
    return `$${converted.toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
  };

  const formattedTotalString = formatMoney(cartTotal);
  const inrAmountVal = orderCurrency === "INR" ? cartTotal : cartTotal * liveRate;
  const inrAmountString = `₹${inrAmountVal.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
  const usdAmountString = `$${Number(cartTotal || 0).toFixed(2)} USD`;


  // Helper to add sample templates if cart is empty for immediate testing
  const addSampleTemplates = () => {
    addItem({
      templateId: "luxury-hotel-exclusive-accommodations",
      title: "Luxury Hotel - RR Residency",
      subtitle: "Exclusive Accommodation Website Template",
      price: 49,
      price_currency: "USD",
      thumbnail: "/landing/modern_villa.jpg",
      framework: "HTML5 / CSS / JS",
      licenseType: "Lifetime Access",
    });
    addItem({
      templateId: "crime-designed-portfolio",
      title: "Crime Designed Portfolio",
      subtitle: "Modern Portfolio Template",
      price: 5,
      price_currency: "USD",
      thumbnail: "/landing/template_ecommerce.png",
      framework: "HTML5 / CSS / JS",
      licenseType: "Lifetime Access",
    });
  };

  return (
    <>
      <Navbar />
      <div className="checkout-page">
        {/* Ambient Radial Background Glows */}
        <div className="cart-ambient-glow top-left" />
        <div className="cart-ambient-glow top-right" />
        <div className="cart-ambient-glow center" />

        <div className="checkout-container">
          {/* Top Bar Navigation */}
          <div className="cart-top-bar">
            <div className="cart-top-left-group">
              <Link
                href="/marketplace"
                className="cart-continue-btn"
              >
                <ArrowLeft size={13} />
                <span>
                  Continue Shopping
                </span>
              </Link>
              <div className="cart-title-inline-group">
                <h1 className="cart-heading-title">
                  Your Shopping Cart
                </h1>
                <span className="cart-heading-separator">•</span>
                <p className="cart-heading-subtitle">
                  <span>Review your items before proceeding to checkout</span>
                  <Sparkles size={13} className="cart-sparkle-icon" />
                </p>
              </div>
            </div>
          </div>

          {checkoutNotice && (
            <div className="mb-6 p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-amber-800 text-xs font-semibold flex items-center justify-between gap-3 animate-fade-in">
              <div className="flex items-center gap-2.5">
                <AlertCircle className="w-4 h-4 text-amber-400 shrink-0" />
                <span>{checkoutNotice}</span>
              </div>
              <button
                type="button"
                onClick={() => setCheckoutNotice("")}
                className="text-muted-foreground hover:text-foreground cursor-pointer p-1"
                aria-label="Dismiss message"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          )}

          {paymentStep === "success" && purchasedTokenPack ? (
            <div className="success-screen-wrapper">
              <div className="success-hero">
                <div className="success-badge-glow">
                  <Zap className="w-10 h-10 text-emerald-600" />
                </div>
                <div className="success-pill-status">
                  <CheckCircle2 className="w-4 h-4" />
                  <span>Studio Tokens Credited · {purchasedTokenPack.badge}</span>
                </div>
                <h1 className="success-hero-title">
                  +{purchasedTokenPack.credits} Tokens Added!
                </h1>
                <p className="success-hero-desc">
                  Order <strong>#{initiatedOrder?.order_number || "ASS-TOKENS"}</strong> is confirmed.{" "}
                  <strong>{purchasedTokenPack.title}</strong> has been added to your account — ready to edit and deploy websites with zero subscription required.
                </p>
              </div>

              <div className="success-footer-nav">
                <Link
                  href="/studio/deploy"
                  className="success-footer-btn-primary"
                >
                  <Zap className="w-4 h-4 text-[#f94406]" />
                  <span>Open Deployment Studio</span>
                </Link>

                <Link
                  href="/dashboard?tab=deployments"
                  className="success-footer-link"
                >
                  <span>Go to Dashboard Deployments</span>
                  <ArrowRight className="w-4 h-4" />
                </Link>

                <Link
                  href="/pricing"
                  className="success-footer-link"
                >
                  <span>Back to Pricing</span>
                  <ArrowRight className="w-4 h-4" />
                </Link>
              </div>
            </div>
          ) : paymentStep === "success" ? (
            <div className="success-screen-wrapper">
              {/* 1. Header Banner */}
              <div className="success-hero">
                <div className="success-badge-glow">
                  <ShieldCheck className="w-10 h-10 text-emerald-600" />
                </div>
                <div className="success-pill-status">
                  <CheckCircle2 className="w-4 h-4" />
                  <span>Order Confirmed &amp; License Active</span>
                </div>
                <h1 className="success-hero-title">
                  Payment Successful!
                </h1>
                <p className="success-hero-desc">
                  Order <strong>#{initiatedOrder?.order_number || "ASS-ORDER"}</strong> has been processed successfully. Your commercial license has been provisioned and clean source code is ready.
                </p>
              </div>

              {/* 2. Commercial License Certificate Card */}
              <div className="success-cert-card">
                <div className="success-cert-header">
                  <div className="success-cert-brand">
                    <div className="success-cert-shield">
                      <Shield className="w-5 h-5 text-emerald-600" />
                    </div>
                    <div>
                      <h3 className="success-cert-title">Commercial License Certificate</h3>
                      <p className="success-cert-sub">Lifetime Commercial Rights • Unlimited Client Deployments • 100% Watermark-Free</p>
                    </div>
                  </div>
                  <span className="success-cert-badge">
                    VERIFIED COMMERCIAL
                  </span>
                </div>

                <div className="success-cert-grid">
                  <div className="success-cert-cell">
                    <span className="success-cell-label">Order Reference</span>
                    <span className="success-cell-val font-mono">#{initiatedOrder?.order_number || "ASS-ORDER"}</span>
                  </div>
                  <div className="success-cert-cell">
                    <span className="success-cell-label">Source Delivery</span>
                    <span className="success-cell-val" style={{ color: "#34d399" }}>Clean ZIP (Zero Watermarks)</span>
                  </div>
                  <div className="success-cert-cell">
                    <span className="success-cell-label">Studio Preview Access</span>
                    <span className="success-cell-val" style={{ color: "#f94406" }}>Interactive Editor Unlocked</span>
                  </div>
                </div>
              </div>

              {/* 3. Purchased Template Packages List */}
              <div style={{ marginBottom: "2.5rem" }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "1.25rem" }}>
                  <h2 className="text-foreground" style={{ fontSize: "1.1rem", fontWeight: 800, display: "flex", alignItems: "center", gap: "0.5rem", margin: 0 }}>
                    <Sparkles className="w-4 h-4 text-[#f94406]" />
                    <span>Your Purchased Templates ({purchasedTemplates.length || 1})</span>
                  </h2>
                  <span className="text-muted-foreground" style={{ fontSize: "0.8rem" }}>All files and live editor ready</span>
                </div>

                {purchasedTemplates.map((item, idx) => {
                  const targetId = item.template_id || item.id;
                  const itemTitle = item.title || "Modern Website Template";
                  const itemFramework = (item.framework || "HTML").toUpperCase();
                  const cleanOrd = (initiatedOrder?.order_number || "ASS").replace(/[^a-zA-Z0-9]/g, "");
                  const licenseKey = `LIC-${cleanOrd}-${String(targetId || "TMP").slice(0, 8).toUpperCase()}`;

                  return (
                    <div
                      key={targetId || idx}
                      className="success-product-card"
                    >
                      {/* Top Row: Thumbnail + Title */}
                      <div className="success-product-top">
                        <div className="success-product-thumb">
                          {item.thumbnail ? (
                            <img
                              src={item.thumbnail}
                              alt={itemTitle}
                            />
                          ) : (
                            <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", fontSize: "1.75rem" }}>
                              💻
                            </div>
                          )}
                        </div>

                        <div className="success-product-info">
                          <div className="success-product-tags">
                            <span className="success-tag-fw">{itemFramework}</span>
                            <span className="success-tag-lic">Commercial License</span>
                          </div>
                          <h3 className="success-product-title">{itemTitle}</h3>
                          <p className="success-product-sub">Lifetime updates • Unlimited client deployments • 100% clean standalone source code</p>
                        </div>
                      </div>

                      {/* Prominent Action Buttons: Download Clean ZIP + Open in Studio Editor */}
                      <div className="success-actions-row">
                        <button
                          type="button"
                          onClick={() => handleDownloadItem(targetId)}
                          className="success-btn-download"
                        >
                          <Download className="w-4 h-4" />
                          <span>Download Clean ZIP</span>
                        </button>

                        <Link
                          href={`/preview?template=${targetId}`}
                          className="success-btn-customize"
                        >
                          <Sparkles className="w-4 h-4" />
                          <span>Customize in Studio Editor</span>
                        </Link>
                      </div>

                      {/* License Key Bar */}
                      <div className="success-key-box">
                        <div className="success-key-left">
                          <Tag className="w-4 h-4 text-[#f94406] shrink-0" />
                          <span style={{ fontSize: "0.75rem", fontWeight: 600, color: "#94a3b8" }}>License Key:</span>
                          <code className="success-key-text">{licenseKey}</code>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleCopyKey(targetId, licenseKey)}
                          className="success-copy-btn"
                        >
                          {copiedKeyId === targetId ? (
                            <>
                              <Check className="w-3.5 h-3.5 text-emerald-600" />
                              <span style={{ color: "#34d399" }}>Copied!</span>
                            </>
                          ) : (
                            <>
                              <Copy className="w-3.5 h-3.5" />
                              <span>Copy Key</span>
                            </>
                          )}
                        </button>
                      </div>

                      {/* Included Assets Checklist & Quickstart */}
                      <div className="success-bottom-grid">
                        <div className="success-inclusions-box">
                          <span className="success-inclusions-title">Included in this Package</span>
                          <ul className="success-inclusions-list">
                            <li>
                              <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                              <span>100% clean standalone source code (Zero watermarks)</span>
                            </li>
                            <li>
                              <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                              <span>Production build configs, assets, and responsive styles</span>
                            </li>
                            <li>
                              <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                              <span>Interactive live canvas editing in Studio Editor</span>
                            </li>
                          </ul>
                        </div>

                        <div className="success-terminal-box">
                          <div className="success-terminal-top">
                            <div className="success-terminal-dots">
                              <span className="success-dot red" />
                              <span className="success-dot yellow" />
                              <span className="success-dot green" />
                            </div>
                            <span className="success-terminal-title">Developer Quickstart</span>
                            <button
                              type="button"
                              onClick={() =>
                                handleCopyCmd(
                                  targetId,
                                  `unzip ${item.slug || "template"}.zip && cd ${item.slug || "template"} && npm install && npm run dev`
                                )
                              }
                              style={{
                                display: "inline-flex",
                                alignItems: "center",
                                gap: "0.3rem",
                                padding: "0.2rem 0.55rem",
                                borderRadius: "0.4rem",
                                background: "rgba(255, 255, 255, 0.06)",
                                border: "1px solid rgba(255, 255, 255, 0.12)",
                                color: "#cbd5e1",
                                fontSize: "0.65rem",
                                fontWeight: 700,
                                cursor: "pointer",
                              }}
                            >
                              {copiedCmdId === targetId ? (
                                <>
                                  <Check className="w-3 h-3 text-emerald-600" />
                                  <span style={{ color: "#34d399" }}>Copied!</span>
                                </>
                              ) : (
                                <>
                                  <Copy className="w-3 h-3" />
                                  <span>Copy Command</span>
                                </>
                              )}
                            </button>
                          </div>
                          <div className="success-terminal-body">
                            <div style={{ color: "#34d399" }}>unzip {item.slug || "template"}.zip</div>
                            <div style={{ color: "#94a3b8" }}>cd {item.slug || "template"}</div>
                            <div style={{ color: "#f8fafc" }}>npm install &amp;&amp; npm run dev</div>
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* 4. Bottom Action Footer */}
              <div className="success-footer-nav">
                {items.length > 0 && (
                  <button
                    type="button"
                    onClick={continueWithRemainingCart}
                    className="success-footer-btn-primary"
                  >
                    <ShoppingCart className="w-4 h-4 text-[#f94406]" />
                    <span>Continue checkout for {items.length} remaining cart item{items.length === 1 ? "" : "s"}</span>
                  </button>
                )}
                <Link
                  href="/dashboard?tab=buyer-templates"
                  className="success-footer-btn-primary"
                >
                  <ShoppingBag className="w-4 h-4 text-[#f94406]" />
                  <span>Go to My Dashboard Purchases</span>
                </Link>

                <Link
                  href="/marketplace"
                  className="success-footer-link"
                >
                  <span>Browse More Templates</span>
                  <ArrowRight className="w-4 h-4" />
                </Link>
              </div>
            </div>
          ) : (
            /* Main Cart 2-Column Grid Layout */
            <div className="cart-main-grid">
              {/* Left Column: Cart Items, Promo Code, Payment Selection */}
              <div className="cart-left-col">
                {/* 1. Cart Items Box */}
                <div className="cart-glass-card">
                  <div className="cart-card-header">
                    <div className="cart-card-title-wrap">
                      <ShoppingCart className="w-5 h-5 cart-card-title-icon" />
                      <span>Cart Items ({totalItemCount})</span>
                    </div>
                    {hasCartItems && (
                      <button
                        type="button"
                        onClick={() => { if (directCheckoutItem) { window.location.href = "/checkout"; } else { clearCart(); } }}
                        className="cart-clear-all-btn"
                        title="Remove all items from cart"
                      >
                        <Trash2 size={14} />
                        <span>Clear Cart</span>
                      </button>
                    )}
                  </div>

                  {!hasCartItems ? (
                    <div className="cart-empty-box">
                      <div className="cart-empty-icon">
                        <ShoppingBag size={28} />
                      </div>
                      <h3 className="cart-empty-title">Your cart is empty</h3>
                      <p className="cart-empty-subtitle">
                        Discover top-selling templates and bring your dream website to life.
                      </p>
                      <div className="flex gap-3 flex-wrap justify-center">
                        <Link
                          href="/marketplace"
                          className="cart-browse-btn"
                        >
                          Browse Marketplace →
                        </Link>
                        <button
                          type="button"
                          onClick={addSampleTemplates}
                          className="px-4 py-2 rounded-xl text-xs font-semibold text-[#f94406] bg-[#fff8f4] border border-[#f94406]/25 hover:bg-[#ffe7dc] cursor-pointer"
                        >
                          + Add Sample Items from Mockup
                        </button>
                      </div>
                    </div>
                  ) : directCheckoutItem ? (
                    <div className="cart-items-stack">
                      <div className="cart-item-card" style={{ borderColor: "rgba(200, 150, 102, 0.4)" }}>
                        <div className="cart-item-info-group">
                          <div className="cart-item-thumb">
                            <img
                              src={directCheckoutItem.thumbnail}
                              alt={directCheckoutItem.title}
                            />
                          </div>
                          <div className="cart-item-details">
                            <div className="flex items-center gap-2 mb-1">
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-extrabold uppercase tracking-wider bg-[#fff3ed] text-[#f94406] border border-[#f94406]/25">
                                {directCheckoutItem.badge}
                              </span>
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-700 border border-emerald-500/30">
                                Authenticated & Locked
                              </span>
                            </div>
                            <h3 className="cart-item-title text-base">{directCheckoutItem.title}</h3>
                            <p className="cart-item-subtitle">{directCheckoutItem.subtitle}</p>
                            <div className="cart-item-badges mt-2">
                              <span className="cart-badge-lifetime">
                                <Zap size={12} className="text-[#f94406]" />
                                <span>Instant Activation</span>
                              </span>
                              <span className="cart-badge-framework">
                                {directCheckoutItem.type === "plan" ? "Monthly Subscription" : "Automation Tokens"}
                              </span>
                            </div>
                          </div>
                        </div>

                        <div className="cart-item-actions-group">
                          <span className="cart-item-price-val text-xl font-bold text-foreground">
                            {formatMoney(directCheckoutItem.price)}
                          </span>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="cart-items-stack">
                      {displayItems.map((item) => {
                        const itemTotalUsd = (Number(item.price) || 0) * (item.quantity || 1);
                        const alreadyPurchased = isPurchased(item.templateId || item.id || item.slug);
                        return (
                          <div key={item.templateId || item.id} className={cn("cart-item-card flex-col items-stretch", alreadyPurchased && "border-amber-500/40 bg-amber-500/5")}>
                            <div className="flex items-center justify-between w-full">
                              <div className="cart-item-info-group">
                                <div className="cart-item-thumb">
                                  <img
                                    src={item.thumbnail || item.thumbnail_url || "/landing/template_saas.png"}
                                    alt={item.title}
                                    onError={(e) => {
                                      e.target.onerror = null;
                                      e.target.src = "/landing/modern_villa.jpg";
                                    }}
                                  />
                                </div>
                                <div className="cart-item-details">
                                  <h3 className="cart-item-title">{item.title}</h3>
                                  <p className="cart-item-subtitle">
                                    {item.subtitle || "Exclusive Accommodation Website Template"}
                                  </p>
                                  <div className="cart-item-badges">
                                    {alreadyPurchased ? (
                                      <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-amber-100 text-amber-800 border border-amber-500/40 flex items-center gap-1">
                                        <Check size={11} className="text-amber-400" /> Already Purchased &amp; Owned
                                      </span>
                                    ) : (
                                      <>
                                        {item.creator_brand_name && (
                                          <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-[#fff3ed] text-[#f94406] border border-[#f94406]/25 flex items-center gap-1">
                                            <Store size={11} className="text-[#f94406]" /> Creator: {item.creator_brand_name}
                                          </span>
                                        )}
                                        <span className="cart-badge-lifetime">
                                          <Crown size={12} className="text-amber-400" />
                                          <span>Lifetime Access</span>
                                        </span>
                                        <span className="cart-badge-framework">
                                          {item.framework || "HTML5 / CSS / JS"}
                                        </span>
                                        <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-emerald-500/15 text-emerald-600 border border-emerald-500/30">
                                          ✦ Commercial License (Zero Watermark)
                                        </span>
                                      </>
                                    )}
                                  </div>
                                </div>
                              </div>

                              <div className="cart-item-actions-group">
                                <span className={cn("cart-item-price-val", alreadyPurchased && "line-through text-muted-foreground opacity-60")}>
                                  {formatMoney(itemTotalUsd)}
                                </span>

                                <button
                                  type="button"
                                  onClick={() => removeItem(item.templateId || item.id)}
                                  className="cart-delete-item-btn"
                                  title="Remove template"
                                >
                                  <Trash2 size={16} />
                                </button>
                              </div>
                            </div>

                            {alreadyPurchased && (
                              <div className="mt-2.5 p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 text-xs">
                                <div className="flex items-center gap-2 text-amber-800 font-semibold">
                                  <AlertCircle size={15} className="shrink-0 text-amber-400" />
                                  <span>You already own this template! Download is available in your library.</span>
                                </div>
                                <div className="flex items-center gap-2 shrink-0">
                                  <Link
                                    href={`/marketplace/${item.slug || item.templateId || item.id}`}
                                    className="px-3 py-1 rounded-lg bg-amber-100 hover:bg-amber-500/30 text-amber-800 font-bold text-[11px] transition-colors"
                                  >
                                    Go to Download ↗
                                  </Link>
                                  <button
                                    type="button"
                                    onClick={() => removeItem(item.templateId || item.id)}
                                    className="px-3 py-1 rounded-lg bg-red-100 hover:bg-red-500/30 text-red-700 font-bold text-[11px] transition-colors cursor-pointer"
                                  >
                                    Remove from Cart
                                  </button>
                                </div>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>


                {/* 3. Select Payment Method Card */}
                {hasCartItems && Number(cartTotal || 0) === 0 ? (
                  <div className="cart-glass-card p-5 rounded-2xl border border-emerald-500/40 bg-emerald-500/10 space-y-2">
                    <div className="flex items-center gap-2 text-emerald-600 font-bold text-base">
                      <Check className="w-5 h-5 shrink-0" />
                      <span>100% Free Marketplace Download</span>
                    </div>
                    <p className="text-xs text-muted-foreground leading-relaxed">
                      All marketplace templates are currently available with direct source code download access.
                      No credit card, UPI, or payment details are needed. Click <strong>Confirm &amp; Download Templates</strong> below to complete your order and download immediately.
                    </p>
                  </div>
                ) : hasCartItems && (
                  <div className="cart-glass-card cart-payment-methods-card space-y-4">
                    <div className="flex items-center justify-between pb-3 border-b border-border/50">
                      <div className="flex items-center gap-2.5">
                        <div className="w-8 h-8 rounded-lg bg-primary/15 border border-primary/30 flex items-center justify-center text-primary">
                          <CreditCard className="w-4 h-4" />
                        </div>
                        <div>
                          <h4 className="text-sm font-bold text-foreground">Select Payment Method</h4>
                          <p className="text-[11px] text-muted-foreground">
                            {isCreatorStoreGroup ? "Choose from this seller's connected payment methods" : "Choose your preferred payment gateway"}
                          </p>
                        </div>
                      </div>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-600 border border-emerald-500/30 flex items-center gap-1">
                        <ShieldCheck className="w-3 h-3" /> 256-Bit SSL Encrypted
                      </span>
                    </div>

                    {sellerGroupCount > 1 && !directCheckoutItem && (
                      <div className="rounded-xl border border-primary/25 bg-primary/5 px-3 py-2.5 text-xs text-muted-foreground">
                        Your cart has {sellerGroupCount} sellers. This checkout covers {displayItems[0]?.creator_brand_name || sellerStorefront?.brand_name || "one seller"}; each seller is paid in a separate checkout. Unpaid sellers' items stay in your cart.
                      </div>
                    )}

                    {(sellerPaymentOptionsFailed || (isCreatorStoreGroup && !sellerStripeEnabled && !sellerRazorpayEnabled)) && (
                      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2.5 text-xs text-amber-800">
                        {sellerPaymentOptionsFailed
                          ? "This seller's payment settings could not be loaded. Checkout is paused so payment is not sent to the wrong account. Please reload and try again."
                          : isLoadingSellerPaymentOptions
                          ? "Loading this seller's connected payment methods…"
                          : sellerStorefront?.payout_status_message || "This seller has no connected storefront gateway available for checkout."}
                      </div>
                    )}

                    <div className="payment-method-grid">
                      {[
                        {
                          id: "razorpay",
                          label: "Razorpay",
                          badge: "India • INR",
                          detail: orderCurrency === "INR" ? "UPI, cards, netbanking and wallets" : "Pay in INR at the current exchange rate",
                          amount: inrAmountString,
                          Icon: Smartphone,
                        },
                        {
                          id: "stripe",
                          label: "Stripe",
                          badge: "International",
                          detail: "Seller-enabled methods available for this order",
                          amount: usdAmountString,
                          Icon: Globe,
                        },
                      ].filter(({ id }) =>
                        !isCreatorStoreGroup || Boolean(sellerPaymentOptions?.[id]?.enabled)
                      ).map(({ id, label, badge, detail, amount, Icon }) => {
                        const selected = paymentMethod === id;
                        const stripe = id === "stripe";
                        const sellerEnabled = stripe ? sellerStripeEnabled : sellerRazorpayEnabled;
                        const supported = stripe ? stripeSupported : razorpaySupported;
                        const methodDetail = !sellerEnabled
                          ? "Not connected by this seller"
                          : stripe && orderCurrency !== "USD"
                          ? "USD orders only"
                          : detail;
                        return (
                          <button
                            key={id}
                            type="button"
                            disabled={!supported}
                            aria-pressed={selected}
                            data-selected={selected}
                            onClick={() => handleSelectPaymentMethod(id)}
                            className={`payment-method-option relative p-3.5 rounded-xl border text-left transition-all duration-200 cursor-pointer flex items-start gap-3 ${
                              !supported
                                ? "opacity-45 cursor-not-allowed border-border/50 bg-muted/30"
                                : selected
                                ? stripe
                                  ? "border-indigo-500 bg-indigo-500/10 dark:bg-indigo-500/15 ring-2 ring-indigo-500/35 shadow-sm"
                                  : "border-[#f94406] bg-[#fff3ed] ring-2 ring-[#f94406]/25 shadow-sm"
                                : "border-border/60 bg-card/60 hover:border-border hover:bg-card/90"
                            }`}
                          >
                            <div className={`w-9 h-9 rounded-lg border flex items-center justify-center shrink-0 mt-0.5 ${stripe ? "bg-indigo-500/15 border-indigo-500/30 text-indigo-600 dark:text-indigo-400" : "bg-emerald-500/15 border-emerald-500/30 text-emerald-600 dark:text-emerald-600"}`}>
                              <Icon className="w-4 h-4" />
                            </div>
                            <div className="payment-method-content flex-1 min-w-0 pr-6">
                              <div className="payment-method-title-row flex flex-wrap items-center gap-1.5">
                                <span className="payment-method-title text-xs font-bold text-foreground">{label}</span>
                                <span className={`payment-method-badge text-[9px] font-bold px-1.5 py-0.5 rounded-full border ${stripe ? "bg-indigo-500/10 text-indigo-700 dark:text-indigo-300 border-indigo-500/25" : "bg-emerald-500/10 text-emerald-700 dark:text-emerald-700 border-emerald-500/25"}`}>
                                  {badge}
                                </span>
                              </div>
                              <p className="payment-method-detail text-[11px] text-muted-foreground mt-0.5 truncate">{methodDetail}</p>
                              <span className={`payment-method-amount text-xs font-bold block mt-1.5 ${stripe ? "text-indigo-700 dark:text-indigo-400" : "text-emerald-700 dark:text-emerald-600"}`}>
                                {amount}
                              </span>
                            </div>
                            <div className="payment-method-indicator absolute top-3.5 right-3.5 flex items-center justify-center">
                              <div className={`w-4 h-4 rounded-full border flex items-center justify-center transition-all ${selected ? stripe ? "border-indigo-500 bg-indigo-500 text-white" : "border-[#f94406] bg-[#f94406] text-white" : "border-muted-foreground/35 bg-transparent"}`}>
                                {selected && <Check className="w-2.5 h-2.5 stroke-[3]" />}
                              </div>
                            </div>
                          </button>
                        );
                      })}
                    </div>

                    {/* Trust and encryption note */}
                    <div className="flex items-center gap-2 p-3 rounded-xl bg-emerald-500/5 dark:bg-emerald-500/10 border border-emerald-500/20 text-xs text-muted-foreground">
                      <ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-600 shrink-0" />
                      <span className="text-[11px] leading-relaxed">
                        Clicking <strong>{paymentMethod === "stripe" ? "Pay with Stripe" : "Pay with Razorpay"}</strong> opens the selected secure gateway. Stripe displays the seller account's enabled methods that support this currency and buyer location. The order's license is unlocked after payment is verified.
                      </span>
                    </div>
                  </div>
                )}
              </div>

              {/* Right Column: Order Summary Card */}
              <div className="cart-right-col">
                {/* Order Summary Card */}
                <div className="cart-glass-card cart-summary-card">
                  <div className="cart-summary-header">
                    <ClipboardList size={20} className="text-[#f94406]" />
                    <span>Order Summary</span>
                  </div>

                  {/* Digital Delivery Guarantee Banner */}
                  <div className="cart-delivery-box">
                    <div className="cart-delivery-left">
                      <div className="cart-delivery-pin-box">
                        <Download size={16} />
                      </div>
                      <div className="cart-delivery-content">
                        <div className="cart-delivery-top-row">
                          <span className="cart-delivery-label">Instant Delivery</span>
                          <span className="cart-auto-detect-pill text-emerald-600">All-Inclusive</span>
                        </div>
                        <span className="cart-delivery-country">
                          Zero Extra Fees &bull; Instant Code Download
                        </span>
                        <span className="cart-delivery-sub">
                          Full source code archive available immediately upon checkout
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Summary Breakdown */}
                  <div className="cart-summary-lines">
                    <div className="cart-summary-line">
                      <span>Subtotal ({totalItemCount} {totalItemCount === 1 ? "item" : "items"})</span>
                      <span className="cart-summary-line-val">
                        {formatMoney(cartSubtotal)}
                      </span>
                    </div>

                    {discountAmount() > 0 && (
                      <div className="cart-summary-line text-emerald-600">
                        <span>Discount ({couponCode})</span>
                        <span className="font-bold">- {formatMoney(discountAmount())}</span>
                      </div>
                    )}

                    <div className="cart-summary-divider" />

                    <div className="cart-summary-total-line">
                      <span className="cart-summary-total-label">Total Amount</span>
                      <div className="cart-summary-total-group">
                        <span className="cart-summary-total-amount">
                          {formattedTotalString}
                        </span>
                        <span className="cart-summary-approx-hint">
                          {activeCurrency === "INR" ? "All taxes & commercial license included" : `Approx. ${formattedTotalString} ${activeCurrency}`}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Pay Button */}
                  <button
                    type="button"
                    onClick={handleCheckout}
                    disabled={!hasCartItems || isProcessing || Boolean(sellerLookupKey && (isLoadingSellerPaymentOptions || sellerPaymentOptionsFailed)) || (Number(cartTotal || 0) > 0 && !selectedGatewaySupported)}
                    className="cart-checkout-cta-btn"
                  >
                    {isProcessing ? (
                      <>
                        <Loader2 className="animate-spin" size={18} />
                        <span>Processing Session…</span>
                      </>
                    ) : !authToken ? (
                      <>
                        <Lock size={16} />
                        <span>Sign In to Complete Order ({formattedTotalString})</span>
                        <ChevronRight size={16} />
                      </>
                    ) : Number(cartTotal || 0) === 0 ? (
                      <>
                        <Download size={18} />
                        <span>Confirm &amp; Download Templates (Free)</span>
                        <ChevronRight size={16} />
                      </>
                    ) : (
                      <>
                        <Lock size={16} />
                        <span>
                          {paymentMethod === "stripe"
                            ? `Pay with Stripe (${usdAmountString})`
                            : `Pay with Razorpay (${inrAmountString})`}
                        </span>
                        <ChevronRight size={16} />
                      </>
                    )}
                  </button>

                  {/* SSL Guarantee */}
                  <div className="cart-ssl-guarantee">
                    <ShieldCheck size={14} className="cart-ssl-icon" />
                    <span>Secure 256-bit SSL encrypted checkout</span>
                  </div>


                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {stripeVerifying && (
        <div className="fixed inset-0 z-50 bg-background/80 backdrop-blur-md flex flex-col items-center justify-center p-4">
          <div className="p-8 rounded-2xl bg-card border border-border/80 shadow-2xl flex flex-col items-center max-w-sm text-center animate-fade-in">
            <Loader2 className="w-12 h-12 text-indigo-400 animate-spin mb-4" />
            <h3 className="text-lg font-bold text-foreground">Confirming Stripe Payment...</h3>
            <p className="text-xs text-muted-foreground mt-2 leading-relaxed">
              We are verifying your transaction with Stripe and provisioning your template license. Please do not close this window.
            </p>
          </div>
        </div>
      )}

      {modalPaymentData && (
        <InteractivePaymentModal
          isOpen={!!modalPaymentData}
          onClose={() => setModalPaymentData(null)}
          gateway={modalPaymentData.gateway}
          orderNumber={modalPaymentData.orderNumber}
          title={modalPaymentData.title}
          amountFormatted={modalPaymentData.amountFormatted}
          amountSubtext={modalPaymentData.amountSubtext}
          userEmail={user?.email || ""}
          userName={user?.name || user?.full_name || ""}
          onConfirmPayment={handleConfirmModalPayment}
        />
      )}
    </>
  );
}
