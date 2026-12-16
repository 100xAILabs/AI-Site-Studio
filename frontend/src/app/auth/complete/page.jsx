import React from "react";
import { useNavigate } from "react-router-dom";
import { useAuthStore } from "../../../store/authStore";

export default function AuthCompletePage() {
  const navigate = useNavigate();
  // AppAuthProvider starts the exchange and OAuthRedirectHandler handles success.
  const failed = useAuthStore((s) => s.isLoaded && !s.isSignedIn);

  return (
    <div className="min-h-screen flex items-center justify-center bg-background px-4">
      <div className="max-w-md w-full text-center p-8 rounded-2xl border border-border/40 bg-card/60 backdrop-blur-xl shadow-2xl">
        {failed ? (
          <div>
            <div className="w-12 h-12 rounded-full bg-destructive/15 text-destructive flex items-center justify-center mx-auto mb-4 font-bold text-xl">
              !
            </div>
            <h2 className="text-xl font-bold mb-2">Sign-In Failed</h2>
            <p className="text-sm text-muted-foreground mb-6">
              We couldn't confirm your sign-in. Allow cookies and try again in the same browser.
            </p>
            <button
              onClick={() => navigate("/sign-in", { replace: true })}
              className="px-6 py-2.5 rounded-xl bg-primary text-primary-foreground font-semibold hover:opacity-90 transition-opacity"
            >
              Back to Sign In
            </button>
          </div>
        ) : (
          <div>
            <div className="w-10 h-10 border-3 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
            <h2 className="text-lg font-bold mb-1">Authenticating...</h2>
            <p className="text-xs text-muted-foreground">Finalizing your secure session...</p>
          </div>
        )}
      </div>
    </div>
  );
}
