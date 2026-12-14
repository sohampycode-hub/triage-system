"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { roleHomeRoute, useAuth } from "@/lib/auth";
import { ApiError } from "@/lib/api";

export default function LoginPage() {
  const { login, verifyMfa, cancelMfa, mfaPending } = useAuth();
  const router = useRouter();

  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [totpCode, setTotpCode] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function handleCredentialsSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setErrorMsg(null);
    try {
      const res = await login(email.trim(), password);
      if (!res.mfaRequired && res.user) {
        router.push(roleHomeRoute(res.user.role));
      }
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.detail : "Authentication failed."
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleMfaSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setErrorMsg(null);
    try {
      const authenticatedUser = await verifyMfa(totpCode.trim());
      router.push(roleHomeRoute(authenticatedUser.role));
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.detail : "Invalid TOTP verification code."
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleBackToCredentials() {
    setPassword("");
    setTotpCode("");
    setErrorMsg(null);
    await cancelMfa();
  }

  return (
    <main className="mx-auto flex min-h-[calc(100vh-57px)] max-w-md items-center px-6 py-12">
      <div className="w-full rounded border border-[#1e293b] bg-[#0f172a] p-7">
        <p className="font-mono text-xs uppercase tracking-widest text-[#38bdf8]">
          Session Security • Phase 20
        </p>
        <h1 className="mt-1 text-xl font-semibold text-[#f8fafc]">
          {mfaPending ? "Multi-Factor Verification" : "Clinical Staff Sign In"}
        </h1>
        <p className="mt-1.5 text-xs text-[#94a3b8]">
          {mfaPending
            ? "Enter the 6-digit code from your authenticator app to complete login."
            : "Sign in with your authorized hospital account credentials."}
        </p>

        {errorMsg && (
          <div
            role="alert"
            className="mt-4 rounded border border-[#ef4444]/40 bg-[#ef4444]/10 px-3.5 py-2.5 text-xs text-[#ef4444]"
          >
            {errorMsg}
          </div>
        )}

        {!mfaPending ? (
          <form onSubmit={handleCredentialsSubmit} className="mt-6 space-y-4">
            <div>
              <label
                htmlFor="login-email"
                className="block text-xs font-medium text-[#94a3b8]"
              >
                Work Email
              </label>
              <input
                id="login-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="staff@hospital.org"
                className="mt-1.5 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 text-sm text-[#f8fafc] outline-none focus:border-[#38bdf8]"
              />
            </div>
            <div>
              <label
                htmlFor="login-password"
                className="block text-xs font-medium text-[#94a3b8]"
              >
                Password
              </label>
              <input
                id="login-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                className="mt-1.5 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 text-sm text-[#f8fafc] outline-none focus:border-[#38bdf8]"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded bg-[#38bdf8] px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-[#090d16] transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              {submitting ? "Signing In..." : "Continue to Console"}
            </button>
          </form>
        ) : (
          <form onSubmit={handleMfaSubmit} className="mt-6 space-y-4">
            <div>
              <label
                htmlFor="login-totp"
                className="block text-xs font-medium text-[#94a3b8]"
              >
                6-Digit TOTP Code
              </label>
              <input
                id="login-totp"
                type="text"
                inputMode="numeric"
                pattern="[0-9]{6}"
                maxLength={6}
                required
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                placeholder="123456"
                className="mt-1.5 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 font-mono text-base tracking-widest text-[#f8fafc] outline-none focus:border-[#38bdf8]"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded bg-[#38bdf8] px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-[#090d16] transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              {submitting ? "Verifying..." : "Verify MFA Code"}
            </button>
            <button
              type="button"
              onClick={handleBackToCredentials}
              disabled={submitting}
              className="w-full rounded border border-[#1e293b] bg-[#162033] px-4 py-2 text-xs font-medium text-[#94a3b8] hover:text-[#f8fafc] disabled:opacity-50"
            >
              Back to Email & Password
            </button>
          </form>
        )}
      </div>
    </main>
  );
}