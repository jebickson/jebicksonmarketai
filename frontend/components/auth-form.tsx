"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { supabase } from "@/lib/auth";
import { Brand } from "./shell";
import { Button } from "./ui/button";

const content = {
  login: ["Sign in", "Access your private paper portfolio.", "Sign in"],
  register: ["Create your account", "Start with ₹100,000 in virtual capital.", "Create account"],
  "verify-email": ["Verify your email", "Use the confirmation link sent to your email address.", "Verify email"],
  "forgot-password": ["Reset your password", "Enter the email address associated with your account.", "Send reset link"],
  "reset-password": ["Set a new password", "Use your recovery link before choosing a new password.", "Update password"],
} as const;

export type AuthMode = keyof typeof content;

export function AuthForm({ mode }: { mode: AuthMode }) {
  const router = useRouter();
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [title, description, label] = content[mode];
  const emailNeeded = mode !== "reset-password" && mode !== "verify-email";
  const passwordNeeded = mode === "login" || mode === "register" || mode === "reset-password";
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!supabase) return;
    const data = new FormData(event.currentTarget);
    const email = String(data.get("email") || "").trim();
    const password = String(data.get("password") || "");
    const origin = process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/$/, "") || window.location.origin;
    setWorking(true);
    setError("");
    setSuccess("");
    try {
      if (mode === "login") {
        const result = await supabase.auth.signInWithPassword({ email, password });
        if (result.error) throw new Error("Sign-in failed. Check your credentials and verify your email.");
        router.replace("/dashboard");
      } else if (mode === "register") {
        const result = await supabase.auth.signUp({ email, password, options: { emailRedirectTo: origin + "/auth/callback" } });
        if (result.error) {
          if (result.error.status === 429) throw new Error("Too many requests. Wait before trying again.");
          throw new Error("Registration could not be completed. Check that the password meets your project's requirements.");
        }
        router.replace(result.data.session ? "/dashboard" : "/verify-email");
      } else if (mode === "forgot-password") {
        const result = await supabase.auth.resetPasswordForEmail(email, { redirectTo: origin + "/auth/callback?flow=recovery" });
        if (result.error?.status === 429) throw new Error("Too many requests. Wait before requesting another link.");
        if (result.error && (result.error.status ?? 0) >= 500) throw new Error("Email delivery is temporarily unavailable.");
        setSuccess("If an account exists for this address, a recovery link will be sent.");
      } else if (mode === "verify-email") {
        const token_hash = new URLSearchParams(window.location.search).get("token_hash");
        if (!token_hash) { setSuccess("Open the confirmation link in your email to continue."); return; }
        const result = await supabase.auth.verifyOtp({ token_hash, type: "email" });
        if (result.error) throw new Error("This link expired or has already been used. Sign in or request a new email.");
        window.history.replaceState({}, "", "/verify-email");
        router.replace("/dashboard");
      } else {
        const token_hash = new URLSearchParams(window.location.search).get("token_hash");
        if (token_hash) {
          const confirmation = await supabase.auth.verifyOtp({ token_hash, type: "recovery" });
          if (confirmation.error) throw new Error("The recovery link expired. Request a new link.");
          window.history.replaceState({}, "", "/reset-password");
        }
        const result = await supabase.auth.updateUser({ password });
        if (result.error) throw new Error("Password update failed. Use a current recovery link and a password that meets the requirements.");
        setSuccess("Password updated.");
        router.replace("/dashboard");
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The request could not be completed.");
    } finally {
      setWorking(false);
    }
  }
  return <main className="center-page"><section className="panel center-card"><Brand /><h1>{title}</h1><p className="muted">{description}</p>
    {!supabase && <p className="muted">Email authentication requires a configured Supabase project. The demo is available now.</p>}
    {supabase && <form className="stack w-full" onSubmit={submit}>
      {emailNeeded && <label className="field">Email address<input type="email" name="email" autoComplete="email" required maxLength={254} /></label>}
      {passwordNeeded && <label className="field">Password<input type="password" name="password" autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={mode === "login" ? 1 : 8} maxLength={128} required /></label>}
      {error && <p className="form-error" role="alert">{error}</p>}{success && <p className="up" role="status">{success}</p>}
      <Button type="submit" disabled={working}>{working ? "Please wait…" : label}</Button>
    </form>}
    <nav className="toolbar" aria-label="Account">
      {mode !== "login" && <Link className="text-link" href="/login">Sign in</Link>}
      {mode !== "register" && <Link className="text-link" href="/register">Create an account</Link>}
      {mode !== "forgot-password" && <Link className="text-link" href="/forgot-password">Forgot password</Link>}
      <Link className="button button-outline" href="/dashboard">Open demo</Link>
    </nav>
  </section></main>;
}
