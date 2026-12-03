"use client";

/**
 * Checkout & Shopping Cart Page — redesigned UI.
 * Layout: a ledger of order lines + payment choice on the left,
 * a paper-style receipt with the pay button on the right.
 * All checkout / payment / seller-routing logic is unchanged.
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
  ShoppingBag,
  ShieldCheck,
  Trash2,
  Loader2,
  ArrowRight,
  ArrowLeft,
  Download,
  CheckCircle2,
  Copy,
  Check,
  Lock,
  Zap,
  X,
  AlertCircle,
  Store,
} from "lucide-react";
import Navbar from "@/components/layout/Navbar";
import { useCartStore } from "@/store";
import { useAuthStore } from "@/store/authStore";
import { api } from "@/lib/api";
import { COUNTRY_TAX_RATES, detectBrowserCountry } from "@/lib/tax";
import { useCurrencyStore } from "@/store/currencyStore";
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
    discountAmount,
    getTaxDetails,
    countryCode,
    setCountryCode,
    couponCode,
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
  const [initiatedOrder, setInitiatedOrder] = useState(null);
  const [initiatedPayment, setInitiatedPayment] = useState(null);
  const [modalPaymentData, setModalPaymentData] = useState(null);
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
          } catch (_) { }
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
        badge: directCheckoutItem?.badge || "Pay-as-you-go, no subscription",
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
          alert(err?.data?.detail || err?.message || "Payment verification failed. Please try again.");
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
      alert(err?.data?.detail || err?.message || "Payment authorization failed. Please try again.");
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
      const message = err?.data?.detail || err?.detail || err?.message || "Order creation failed. Please try again.";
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
    const totalPrice = isPro ? (isAnnual ? 190.00 : 19.00) : (isAnnual ? 500.00 : 50.00);
    const monthlyRate = isAnnual ? Number((totalPrice / 12).toFixed(2)) : totalPrice;

    directCheckoutItem = {
      type: "plan",
      id: planParam.toLowerCase(),
      billingCycle: isAnnual ? "annual" : "monthly",
      title: isPro ? "Pro Creator Subscription Plan" : "Extreme Plan Subscription",
      subtitle: isPro
        ? `150 Automation Credits / mo · 3 Live Deployments · 1 Site Auto-Heal · 40% Token Discount (${isAnnual ? "Billed Annually ($190/yr)" : "$19.00 / month"})`
        : `1,000 Automation Credits / mo · 3 Included Hosted Sites · 3 Auto-Heal Sites · Template Reselling (${isAnnual ? "Billed Annually ($500/yr)" : "$50.00 / month"})`,
      price: totalPrice,
      monthlyPrice: monthlyRate,
      badge: isPro ? "Pro Creator plan" : "Extreme plan",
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
  const CURRENCY_FORMATS = {
    INR: { symbol: "₹", locale: "en-IN" },
    EUR: { symbol: "€", locale: "de-DE" },
    GBP: { symbol: "£", locale: "en-GB" },
    CAD: { symbol: "CA$", locale: "en-CA" },
    AUD: { symbol: "AU$", locale: "en-AU" },
    SGD: { symbol: "S$", locale: "en-SG" },
    AED: { symbol: "AED ", locale: "en-AE" },
    USD: { symbol: "$", locale: "en-US" },
  };

  const formatMoney = (usdAmount) => {
    const num = Number(usdAmount) || 0;
    const curr = activeCurrency;
    const rate = exchangeRates[curr] || 1.0;
    const converted = orderCurrency === "INR" ? num : num * rate;

    if (curr === "JPY") {
      return `¥${Math.round(converted).toLocaleString("ja-JP")}`;
    }
    const fmt = CURRENCY_FORMATS[curr] || CURRENCY_FORMATS.USD;
    return `${fmt.symbol}${converted.toLocaleString(fmt.locale, {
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

  const sellerName = directCheckoutItem
    ? "Site Studio"
    : displayItems[0]?.creator_brand_name || sellerStorefront?.brand_name || "Site Studio";
  const isFreeOrder = hasCartItems && Number(cartTotal || 0) === 0;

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

  const payOptions = [
    {
      id: "razorpay",
      label: "Razorpay",
      where: "India, INR",
      detail: orderCurrency === "INR" ? "UPI, cards, netbanking and wallets" : "Pay in INR at today's exchange rate",
      amount: inrAmountString,
    },
    {
      id: "stripe",
      label: "Stripe",
      where: "International, USD",
      detail: orderCurrency !== "USD" ? "Available for USD orders only" : "Cards and wallets the seller has enabled",
      amount: usdAmountString,
    },
  ].filter(({ id }) => !isCreatorStoreGroup || Boolean(sellerPaymentOptions?.[id]?.enabled));

  const payButtonLabel = paymentMethod === "stripe"
    ? `Pay ${usdAmountString} with Stripe`
    : `Pay ${inrAmountString} with Razorpay`;

  /* ── Order line (shared by direct plan/pack and template rows) ─────────── */
  const renderLine = ({ key, thumb, title, subtitle, tags, price, struck, onRemove, owned, ownedHref, onThumbError }) => (
    <li key={key} className="ck-line" data-owned={owned ? "true" : "false"}>
      <div className="ck-thumb">
        <img src={thumb} alt={title} onError={onThumbError} />
      </div>
      <div className="ck-line-body">
        <h3 className="ck-line-title">{title}</h3>
        <p className="ck-line-sub">{subtitle}</p>
        <div className="ck-tags">{tags}</div>
      </div>
      <div className="ck-line-side">
        <span className="ck-price" data-struck={struck ? "true" : "false"}>{price}</span>
        {onRemove && (
          <button type="button" className="ck-remove" onClick={onRemove} title="Remove from cart">
            <Trash2 size={13} />
            <span>Remove</span>
          </button>
        )}
      </div>
      {owned && (
        <div className="ck-owned">
          <span>You already own this template. Download it from your library.</span>
          <div className="ck-owned-actions">
            <Link href={ownedHref}>Go to download</Link>
            <button type="button" onClick={onRemove}>Remove from cart</button>
          </div>
        </div>
      )}
    </li>
  );

  return (
    <>
      <Navbar />
      <main className="ck-page">
        <div className="ck-wrap">
          {paymentStep !== "success" && (
            <header className="ck-head">
              <div>
                <h1 className="ck-title">Checkout</h1>
                <p className="ck-lede">
                  {hasCartItems
                    ? `${totalItemCount} ${totalItemCount === 1 ? "item" : "items"} from ${sellerName}. Review your order, choose how to pay, and your files unlock right after.`
                    : "Your cart is empty. Add a template to get started."}
                </p>
              </div>
              <Link href="/marketplace" className="ck-back">
                <ArrowLeft size={14} />
                <span>Continue shopping</span>
              </Link>
            </header>
          )}

          {checkoutNotice && (
            <div className="ck-notice" role="status">
              <AlertCircle size={16} />
              <span className="ck-notice-text">{checkoutNotice}</span>
              <button type="button" className="ck-notice-close" onClick={() => setCheckoutNotice("")} aria-label="Dismiss message">
                <X size={16} />
              </button>
            </div>
          )}

          {/* ───────────── Success: token pack ───────────── */}
          {paymentStep === "success" && purchasedTokenPack ? (
            <section className="ck-done">
              <div className="ck-done-hero">
                <div className="ck-done-mark"><Zap size={30} /></div>
                <div>
                  <h1 className="ck-done-title">{purchasedTokenPack.credits} tokens added</h1>
                  <p className="ck-done-desc">
                    Order <strong>#{initiatedOrder?.order_number || "TOKENS"}</strong> is confirmed.{" "}
                    {purchasedTokenPack.title} is now on your account and ready to use for editing and deploying sites. No subscription needed.
                  </p>
                </div>
              </div>
              <div className="ck-done-foot">
                <Link href="/studio/deploy" className="ck-btn" data-variant="solid">
                  <Zap size={16} />
                  <span>Open Deployment Studio</span>
                </Link>
                <Link href="/dashboard?tab=deployments" className="ck-link-btn">
                  <span>Dashboard deployments</span>
                  <ArrowRight size={14} />
                </Link>
                <Link href="/pricing" className="ck-link-btn">
                  <span>Back to pricing</span>
                  <ArrowRight size={14} />
                </Link>
              </div>
            </section>
          ) : paymentStep === "success" ? (
            /* ───────────── Success: templates ───────────── */
            <section className="ck-done">
              <div className="ck-done-hero">
                <div className="ck-done-mark"><ShieldCheck size={30} /></div>
                <div>
                  <h1 className="ck-done-title">Payment received</h1>
                  <p className="ck-done-desc">
                    Order <strong>#{initiatedOrder?.order_number || "ORDER"}</strong> is confirmed. Your commercial license is active, with lifetime rights, unlimited client deployments and no watermarks.
                  </p>
                </div>
              </div>

              {purchasedTemplates.map((item, idx) => {
                const targetId = item.template_id || item.id;
                const itemTitle = item.title || "Modern Website Template";
                const itemFramework = (item.framework || "HTML").toUpperCase();
                const cleanOrd = (initiatedOrder?.order_number || "ASS").replace(/[^a-zA-Z0-9]/g, "");
                const licenseKey = `LIC-${cleanOrd}-${String(targetId || "TMP").slice(0, 8).toUpperCase()}`;
                const slug = item.slug || "template";
                return (
                  <article key={targetId || idx} className="ck-license">
                    <div className="ck-thumb">
                      {item.thumbnail ? <img src={item.thumbnail} alt={itemTitle} /> : null}
                    </div>
                    <div className="ck-license-body">
                      <div>
                        <h3 className="ck-license-title">{itemTitle}</h3>
                        <div className="ck-tags">
                          <span className="ck-tag" data-tone="accent">{itemFramework}</span>
                          <span className="ck-tag" data-tone="ok">Commercial license</span>
                          <span className="ck-tag">Lifetime updates</span>
                        </div>
                      </div>

                      <div className="ck-btn-row">
                        <button type="button" className="ck-btn" data-variant="solid" onClick={() => handleDownloadItem(targetId)}>
                          <Download size={16} />
                          <span>Download ZIP</span>
                        </button>
                        <Link href={`/preview?template=${targetId}`} className="ck-btn">
                          <span>Customize in Studio Editor</span>
                        </Link>
                      </div>

                      <div className="ck-key">
                        <span>
                          <span style={{ color: "var(--ck-sub)", fontSize: "0.78rem", marginRight: "0.6rem" }}>License key</span>
                          <code>{licenseKey}</code>
                        </span>
                        <button type="button" onClick={() => handleCopyKey(targetId, licenseKey)}>
                          {copiedKeyId === targetId ? <><Check size={14} /> Copied</> : <><Copy size={14} /> Copy</>}
                        </button>
                      </div>

                      <div className="ck-term">
                        <div className="ck-term-bar">
                          <span>Quick start</span>
                          <button
                            type="button"
                            onClick={() => handleCopyCmd(targetId, `unzip ${slug}.zip && cd ${slug} && npm install && npm run dev`)}
                          >
                            {copiedCmdId === targetId ? <><Check size={12} /> Copied</> : <><Copy size={12} /> Copy command</>}
                          </button>
                        </div>
                        <div className="ck-term-body">
                          <div className="ck-t-ok">unzip {slug}.zip</div>
                          <div className="ck-t-dim">cd {slug}</div>
                          <div>npm install &amp;&amp; npm run dev</div>
                        </div>
                      </div>
                    </div>
                  </article>
                );
              })}

              <div className="ck-done-foot">
                {items.length > 0 && (
                  <button type="button" className="ck-btn" data-variant="solid" onClick={continueWithRemainingCart}>
                    <span>Continue with {items.length} remaining item{items.length === 1 ? "" : "s"}</span>
                    <ArrowRight size={16} />
                  </button>
                )}
                <Link href="/dashboard?tab=buyer-templates" className="ck-btn">
                  <ShoppingBag size={16} />
                  <span>My purchases</span>
                </Link>
                <Link href="/marketplace" className="ck-link-btn">
                  <span>Browse more templates</span>
                  <ArrowRight size={14} />
                </Link>
              </div>
            </section>
          ) : (
            /* ───────────── Cart ───────────── */
            <div className="ck-grid">
              <div className="ck-main">
                {/* Order lines */}
                <section>
                  <div className="ck-section-head">
                    <h2 className="ck-section-title">Your order</h2>
                    {hasCartItems && (
                      <button
                        type="button"
                        className="ck-link-btn"
                        onClick={() => { if (directCheckoutItem) { window.location.href = "/checkout"; } else { clearCart(); } }}
                      >
                        <Trash2 size={13} />
                        <span>Clear cart</span>
                      </button>
                    )}
                  </div>
                  <p className="ck-section-hint">
                    {hasCartItems ? "Everything below is paid for in this checkout." : "Nothing to pay for yet."}
                  </p>

                  {!hasCartItems ? (
                    <div className="ck-empty">
                      <h3>Your cart is empty</h3>
                      <p>Pick a template from the marketplace and it will show up here, ready to buy.</p>
                      <div className="ck-btn-row">
                        <Link href="/marketplace" className="ck-btn" data-variant="solid">
                          <span>Browse marketplace</span>
                          <ArrowRight size={16} />
                        </Link>
                        <button type="button" className="ck-btn" onClick={addSampleTemplates}>
                          Add sample items
                        </button>
                      </div>
                    </div>
                  ) : (
                    <ul className="ck-lines">
                      {directCheckoutItem
                        ? renderLine({
                          key: directCheckoutItem.id,
                          thumb: directCheckoutItem.thumbnail,
                          title: directCheckoutItem.title,
                          subtitle: directCheckoutItem.subtitle,
                          price: formatMoney(directCheckoutItem.price),
                          tags: (
                            <>
                              <span className="ck-tag" data-tone="accent">{directCheckoutItem.badge}</span>
                              <span className="ck-tag" data-tone="ok">Instant activation</span>
                              <span className="ck-tag">{directCheckoutItem.type === "plan" ? "Subscription" : "Automation tokens"}</span>
                            </>
                          ),
                        })
                        : displayItems.map((item) => {
                          const id = item.templateId || item.id;
                          const itemTotalUsd = (Number(item.price) || 0) * (item.quantity || 1);
                          const alreadyPurchased = isPurchased(id || item.slug);
                          return renderLine({
                            key: id,
                            thumb: item.thumbnail || item.thumbnail_url || "/landing/template_saas.png",
                            title: item.title,
                            subtitle: item.subtitle || "Website template",
                            price: formatMoney(itemTotalUsd),
                            struck: alreadyPurchased,
                            owned: alreadyPurchased,
                            ownedHref: `/marketplace/${item.slug || id}`,
                            onRemove: () => removeItem(id),
                            onThumbError: (e) => {
                              e.target.onerror = null;
                              e.target.src = "/landing/modern_villa.jpg";
                            },
                            tags: alreadyPurchased ? (
                              <span className="ck-tag" data-tone="warn">Already owned</span>
                            ) : (
                              <>
                                {item.creator_brand_name && (
                                  <span className="ck-tag" data-tone="accent">
                                    <Store size={11} /> {item.creator_brand_name}
                                  </span>
                                )}
                                <span className="ck-tag">{item.framework || "HTML5 / CSS / JS"}</span>
                                <span className="ck-tag">Lifetime access</span>
                                <span className="ck-tag" data-tone="ok">Commercial license</span>
                              </>
                            ),
                          });
                        })}
                    </ul>
                  )}
                </section>

                {/* Payment method */}
                {isFreeOrder ? (
                  <section className="ck-free">
                    <h3><Check size={18} /> This order is free</h3>
                    <p>
                      No card, UPI or payment details are needed. Choose <strong>Download templates</strong> in the receipt to finish and get your files right away.
                    </p>
                  </section>
                ) : hasCartItems && (
                  <section>
                    <div className="ck-section-head">
                      <h2 className="ck-section-title">Pay with</h2>
                    </div>
                    <p className="ck-section-hint">
                      {isCreatorStoreGroup ? "These are the methods this seller accepts." : "Choose a payment gateway for this order."}
                    </p>

                    {sellerGroupCount > 1 && !directCheckoutItem && (
                      <div className="ck-banner">
                        Your cart has {sellerGroupCount} sellers. This checkout covers {sellerName}; each seller is paid separately, and items from other sellers stay in your cart.
                      </div>
                    )}

                    {(sellerPaymentOptionsFailed || (isCreatorStoreGroup && !sellerStripeEnabled && !sellerRazorpayEnabled)) && (
                      <div className="ck-banner" data-tone="warn">
                        {sellerPaymentOptionsFailed
                          ? "We couldn't load this seller's payment settings, so checkout is paused to keep your payment from going to the wrong account. Reload the page to try again."
                          : isLoadingSellerPaymentOptions
                            ? "Loading this seller's payment methods…"
                            : sellerStorefront?.payout_status_message || "This seller hasn't connected a payment gateway yet."}
                      </div>
                    )}

                    <div className="ck-paylist" role="radiogroup" aria-label="Payment method">
                      {payOptions.map(({ id, label, where, detail, amount }) => {
                        const stripe = id === "stripe";
                        const selected = paymentMethod === id;
                        const sellerEnabled = stripe ? sellerStripeEnabled : sellerRazorpayEnabled;
                        const supported = stripe ? stripeSupported : razorpaySupported;
                        const methodDetail = !sellerEnabled ? "Not connected by this seller" : detail;
                        return (
                          <button
                            key={id}
                            type="button"
                            role="radio"
                            aria-checked={selected}
                            disabled={!supported}
                            data-selected={selected}
                            className="ck-pay"
                            onClick={() => handleSelectPaymentMethod(id)}
                          >
                            <span className="ck-radio" />
                            <span>
                              <span className="ck-pay-name">{label}</span>
                              <span className="ck-pay-where">{where}</span>
                              <p className="ck-pay-detail">{methodDetail}</p>
                            </span>
                            <span className="ck-pay-amount">{amount}</span>
                          </button>
                        );
                      })}
                    </div>
                  </section>
                )}
              </div>

              {/* Receipt */}
              <aside className="ck-aside">
                <div className="ck-receipt">
                  <div className="ck-receipt-head">
                    <h2 className="ck-receipt-title">Receipt</h2>
                    <span className="ck-receipt-from" title={sellerName}>{sellerName}</span>
                  </div>

                  <div className="ck-receipt-rows">
                    <div className="ck-receipt-row">
                      <span>Subtotal ({totalItemCount} {totalItemCount === 1 ? "item" : "items"})</span>
                      <span>{formatMoney(cartSubtotal)}</span>
                    </div>
                    {discountAmount() > 0 && (
                      <div className="ck-receipt-row" data-tone="ok">
                        <span>Discount ({couponCode})</span>
                        <span>- {formatMoney(discountAmount())}</span>
                      </div>
                    )}
                    <div className="ck-receipt-row">
                      <span>Fees and taxes</span>
                      <span>Included</span>
                    </div>
                    <div className="ck-receipt-row">
                      <span>Delivery</span>
                      <span>Instant download</span>
                    </div>
                  </div>

                  <div className="ck-receipt-total">
                    <span className="ck-receipt-total-label">Total</span>
                    <div className="ck-receipt-total-amt">
                      <strong>{formattedTotalString}</strong>
                      <small>{activeCurrency === "INR" ? "Taxes and license included" : activeCurrency}</small>
                    </div>
                  </div>

                  <button
                    type="button"
                    className="ck-pay-btn"
                    onClick={handleCheckout}
                    disabled={!hasCartItems || isProcessing || Boolean(sellerLookupKey && (isLoadingSellerPaymentOptions || sellerPaymentOptionsFailed)) || (Number(cartTotal || 0) > 0 && !selectedGatewaySupported)}
                  >
                    {isProcessing ? (
                      <>
                        <Loader2 className="ck-spin" size={18} />
                        <span>Processing…</span>
                      </>
                    ) : !authToken ? (
                      <>
                        <Lock size={16} />
                        <span>Sign in to pay {formattedTotalString}</span>
                      </>
                    ) : isFreeOrder ? (
                      <>
                        <Download size={16} />
                        <span>Download templates</span>
                      </>
                    ) : (
                      <>
                        <Lock size={16} />
                        <span>{payButtonLabel}</span>
                      </>
                    )}
                  </button>

                  <p className="ck-receipt-note">
                    <ShieldCheck size={14} />
                    <span>Encrypted checkout. Your license unlocks once payment is verified.</span>
                  </p>
                </div>
              </aside>
            </div>
          )}
        </div>
      </main>

      {stripeVerifying && (
        <div className="ck-overlay" role="alert" aria-live="assertive">
          <div className="ck-overlay-box">
            <Loader2 className="ck-spin" size={36} />
            <h3>Confirming your payment</h3>
            <p>We're verifying the transaction with Stripe and setting up your license. Keep this window open.</p>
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
