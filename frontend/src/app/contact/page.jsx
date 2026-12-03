import { useState, useEffect, useRef } from "react";
import Navbar from "@/components/layout/Navbar";
import Link from "@/components/Link";
import { useAppUser } from "@/lib/auth";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Mail, MessageSquare, MapPin, Sparkles, Send, CheckCircle2, UserCheck, HelpCircle, Loader2, AlertCircle } from "lucide-react";
import "../Page.css";
import "./Page.css";

const CONTACT_RECIPIENT_EMAIL = "navin@fynbosys.com";

const QUERY_OPTIONS = [
  { value: "general", label: "💬 General Marketplace Inquiry" },
  { value: "customization", label: "🎨 Template Customization & Personalization" },
  { value: "seller_payouts", label: "💼 Creator / Seller Partnerships & Payouts" },
  { value: "billing_invoice", label: "💳 Orders, Receipts & Billing Support" },
  { value: "bug_report", label: "🐛 Technical Issue / Bug Report" },
  { value: "custom_development", label: "🚀 Custom Project / Enterprise Development" },
];

export default function ContactPage() {
  const { user, isSignedIn } = useAppUser();

  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [queryCategory, setQueryCategory] = useState("general");
  const [message, setMessage] = useState("");
  const [website, setWebsite] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [isSubmitted, setIsSubmitted] = useState(false);
  const [customerConfirmationSent, setCustomerConfirmationSent] = useState(false);
  const formLoadedAt = useRef(Date.now() / 1000);

  useEffect(() => {
    if (user) {
      const parts = (user.fullName || user.firstName || "").split(" ");
      setFirstName(parts[0] || "");
      setLastName(parts.slice(1).join(" ") || "");
      setEmail(user.email || user.primaryEmailAddress?.emailAddress || "");
    }
  }, [user]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitError("");
    const trimmedMsg = message.trim();
    if (!email.trim() || !trimmedMsg) {
      const errMsg = "Please provide your email address and message.";
      setSubmitError(errMsg);
      toast.error(errMsg);
      return;
    }
    if (trimmedMsg.length < 3) {
      const errMsg = "Please enter a slightly longer message (at least 3 characters).";
      setSubmitError(errMsg);
      toast.error(errMsg);
      return;
    }

    const selectedQueryObj = QUERY_OPTIONS.find(q => q.value === queryCategory);
    const queryLabel = selectedQueryObj ? selectedQueryObj.label : "General Inquiry";
    const fullName = `${firstName} ${lastName}`.trim() || email.split("@")[0];

    setIsSubmitting(true);
    try {
      const res = await api.post("/email/contact", {
        name: fullName,
        email: email.trim(),
        subject: `[Site Studio Support] ${queryLabel}`,
        message: trimmedMsg,
        site_name: "AI Site Studio",
        recipient_email: CONTACT_RECIPIENT_EMAIL,
        metadata: {
          query_category: queryLabel,
          user_role: user?.role || "Visitor",
        },
        website,
        form_loaded_at: formLoadedAt.current,
      });
      setCustomerConfirmationSent(Boolean(res?.customer_confirmation_sent));
      setIsSubmitted(true);
      toast.success(`Message sent! Confirmation emailed to ${email.trim()}.`);
    } catch (err) {
      const errMsg = err?.message || "Failed to send message. Please try again shortly.";
      setSubmitError(errMsg);
      toast.error(errMsg);
    } finally {
      setIsSubmitting(false);
    }
  };

  const footerLinks = [
    {
      title: "Product",
      links: [
        { name: "Marketplace", path: "/marketplace" },
        { name: "Pricing", path: "/pricing" },
        { name: "Features", path: "/#features" }
      ]
    },
    {
      title: "Company",
      links: [
        { name: "About", path: "/about" },
        { name: "Contact", path: "/contact" }
      ]
    },
    {
      title: "Legal",
      links: [
        { name: "Privacy Policy", path: "/privacy" },
        { name: "Terms & Conditions", path: "/terms" }
      ]
    }
  ];

  return (
    <>
      <Navbar />
      
      <main className="contact-wrapper">
        {/* Decorative background glows */}
        <div className="contact-glow-orb-1" />
        <div className="contact-glow-orb-2" />

        <div className="container-xl">
          {/* Header Section */}
          <div className="contact-header">
            <div className="contact-badge">
              <Sparkles className="contact-badge-icon" />
              <span>Connect</span>
            </div>
            <h1 className="contact-title">
              Get in <span className="gradient-text">Touch</span>
            </h1>
            <p className="contact-subtitle">
              We're here to help you succeed. Reach out with any questions.
            </p>
          </div>

          {/* Grid Layout */}
          <div className="contact-layout-grid">
            
            {/* Quick Contact Info */}
            <div className="contact-side-info">
              <a href={`mailto:${CONTACT_RECIPIENT_EMAIL}`} className="contact-card glass contact-card-link">
                <div className="contact-icon-wrapper">
                  <Mail className="w-5 h-5 text-primary" />
                </div>
                <div className="contact-card-info">
                  <h3 className="contact-card-title">Email Us</h3>
                  <p className="contact-card-desc">{CONTACT_RECIPIENT_EMAIL}</p>
                </div>
              </a>

              <div className="contact-card glass">
                <div className="contact-icon-wrapper">
                  <MessageSquare className="w-5 h-5 text-indigo-400" />
                </div>
                <div className="contact-card-info">
                  <h3 className="contact-card-title">Live Concierge</h3>
                  <p className="contact-card-desc">Instant 24/7 Automated & Team Support</p>
                </div>
              </div>

              <div className="contact-card glass">
                <div className="contact-icon-wrapper">
                  <MapPin className="w-5 h-5 text-emerald-400" />
                </div>
                <div className="contact-card-info">
                  <h3 className="contact-card-title">Headquarters</h3>
                  <p className="contact-card-desc">Site Studio Digital Hub</p>
                </div>
              </div>
            </div>

            {/* Messaging Form */}
            <div className="contact-form-box glass">
              <div className="flex items-center justify-between">
                <h2 className="contact-form-title">Send a Message</h2>
                <span className="text-xs text-muted-foreground font-medium flex items-center gap-1">
                  <HelpCircle className="w-3.5 h-3.5 text-primary" /> Direct to Support
                </span>
              </div>

              {isSubmitted ? (
                <div className="contact-success-banner">
                  <div className="flex items-center gap-2">
                    <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                    <h4 className="font-bold text-sm text-foreground">Message Sent Successfully!</h4>
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">
                    Your inquiry has been delivered to <strong>{CONTACT_RECIPIENT_EMAIL}</strong>
                    {customerConfirmationSent ? (
                      <> and a confirmation email has been sent to <strong>{email}</strong>.</>
                    ) : (
                      <>. We will reply to <strong>{email}</strong> as soon as possible.</>
                    )}
                  </p>
                  <button
                    type="button"
                    onClick={() => {
                      setIsSubmitted(false);
                      setSubmitError("");
                      setCustomerConfirmationSent(false);
                      setMessage("");
                      formLoadedAt.current = Date.now() / 1000;
                    }}
                    className="self-start text-xs font-bold text-primary hover:underline mt-1"
                  >
                    ← Send Another Message
                  </button>
                </div>
              ) : (
                <form className="contact-form" onSubmit={handleSubmit}>
                  <input
                    type="text"
                    name="website"
                    value={website}
                    onChange={(e) => setWebsite(e.target.value)}
                    tabIndex={-1}
                    autoComplete="off"
                    aria-hidden="true"
                    style={{ display: "none" }}
                  />
                  {submitError && (
                    <div className="flex items-center gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-400">
                      <AlertCircle className="w-4 h-4 shrink-0" />
                      <span>{submitError}</span>
                    </div>
                  )}
                  {/* If user is logged in, show user verification badge */}
                  {isSignedIn && user ? (
                    <div className="contact-user-badge">
                      <div className="contact-user-badge-left">
                        <img
                          src={user.imageUrl || user.avatar_url || "https://picsum.photos/seed/avatar/100/100"}
                          alt=""
                          className="contact-user-badge-avatar"
                        />
                        <div>
                          <div className="contact-user-badge-name flex items-center gap-1.5">
                            {user.fullName || user.username}
                            <span className="text-[9px] bg-primary/10 text-primary border border-primary/20 px-1.5 py-0.2 rounded font-extrabold uppercase">
                              {user.role || "Member"}
                            </span>
                          </div>
                          <div className="contact-user-badge-email">{email}</div>
                        </div>
                      </div>
                      <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-bold flex items-center gap-1">
                        <UserCheck className="w-3.5 h-3.5" /> Verified
                      </span>
                    </div>
                  ) : (
                    <>
                      <div className="contact-form-row">
                        <input
                          type="text"
                          placeholder="First Name"
                          className="contact-input"
                          value={firstName}
                          onChange={(e) => setFirstName(e.target.value)}
                          required
                        />
                        <input
                          type="text"
                          placeholder="Last Name"
                          className="contact-input"
                          value={lastName}
                          onChange={(e) => setLastName(e.target.value)}
                          required
                        />
                      </div>
                      <input
                        type="email"
                        placeholder="Email Address"
                        className="contact-input"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        required
                      />
                    </>
                  )}

                  {/* Query Category Selector */}
                  <div className="space-y-1.5">
                    <label className="block text-xs font-bold text-muted-foreground uppercase tracking-wider">
                      Select Topic / Query Category
                    </label>
                    <select
                      className="contact-select"
                      value={queryCategory}
                      onChange={(e) => setQueryCategory(e.target.value)}
                      required
                    >
                      {QUERY_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  {/* Message Textarea */}
                  <div className="space-y-1.5">
                    <label className="block text-xs font-bold text-muted-foreground uppercase tracking-wider">
                      Your Query / Message
                    </label>
                    <textarea
                      placeholder="Please describe how we can assist you..."
                      rows="4"
                      className="contact-input contact-textarea"
                      value={message}
                      onChange={(e) => setMessage(e.target.value)}
                      required
                    ></textarea>
                  </div>

                  <button type="submit" disabled={isSubmitting} className="contact-submit-btn">
                    {isSubmitting ? (
                      <>Sending... <Loader2 className="w-4 h-4 animate-spin" /></>
                    ) : (
                      <>Send Message <Send className="w-4 h-4" /></>
                    )}
                  </button>
                </form>
              )}
            </div>

          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="footer-wrap">
        <div className="container-xl footer-container">
          <div className="footer-grid">
            <div className="footer-brand-col">
              <Link href="/" className="footer-brand-logo-link">
                <img
                  src="/logo.png"
                  alt="Site Studio Logo"
                  className="navbar-logo-img"
                  width={32}
                  height={32}
                />
                <span className="font-bold text-lg gradient-text">Site Studio</span>
              </Link>
              <p className="text-sm text-muted-foreground leading-relaxed max-w-xs">
                The next-generation website template marketplace. Build stunning websites in minutes, not months.
              </p>
              <div className="footer-social-row">
                <a href="#" className="footer-social-btn" aria-label="GitHub">
                  <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 24 24"><path fillRule="evenodd" clipRule="evenodd" d="M12 2C6.477 2 2 6.477 2 12c0 4.42 2.865 8.166 6.839 9.489.5.092.682-.217.682-.482 0-.237-.008-.866-.013-1.7-2.782.603-3.369-1.34-3.369-1.34-.454-1.156-1.11-1.464-1.11-1.464-.908-.62.069-.608.069-.608 1.003.07 1.531 1.03 1.531 1.03.892 1.529 2.341 1.087 2.91.831.092-.646.35-1.086.636-1.336-2.22-.253-4.555-1.11-4.555-4.943 0-1.091.39-1.984 1.029-2.683-.103-.253-.446-1.27.098-2.647 0 0 .84-.269 2.75 1.025A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.294 2.747-1.025 2.747-1.025.546 1.377.203 2.394.1 2.647.64.699 1.028 1.592 1.028 2.683 0 3.842-2.339 4.687-4.566 4.935.359.309.678.919.678 1.852 0 1.336-.012 2.415-.012 2.743 0 .267.18.579.688.481C19.137 20.164 22 16.418 22 12c0-5.523-4.477-10-10-10z" /></svg>
                </a>
                <a href="#" className="footer-social-btn" aria-label="Twitter">
                  <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 24 24"><path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" /></svg>
                </a>
                <a href="#" className="footer-social-btn" aria-label="LinkedIn">
                  <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 24 24"><path d="M19 0h-14c-2.761 0-5 2.239-5 5v14c0 2.761 2.239 5 5 5h14c2.762 0 5-2.239 5-5v-14c0-2.761-2.238-5-5-5zm-11 19h-3v-11h3v11zm-1.5-12.268c-.966 0-1.75-.79-1.75-1.764s.784-1.764 1.75-1.764 1.75.79 1.75 1.764-.783 1.764-1.75 1.764zm13.5 12.268h-3v-5.604c0-3.368-4-3.113-4 0v5.604h-3v-11h3v1.765c1.396-2.586 7-2.777 7 2.476v6.759z" /></svg>
                </a>
              </div>
            </div>
            {footerLinks.map(({ title, links }) => (
              <div key={title}>
                <h4 className="footer-col-title">{title}</h4>
                <ul className="footer-links-list">
                  {links.map((l) => (
                    <li key={l.name}>
                      <Link href={l.path} className="footer-link-item">
                        {l.name}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
          <div className="footer-bottom">
            <p>&copy; {new Date().getFullYear()} Site Studio. All rights reserved.</p>
            <p>Made with ❤️ for creators and developers</p>
          </div>
        </div>
      </footer>
    </>
  );
}
