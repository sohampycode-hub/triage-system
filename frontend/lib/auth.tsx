"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { ApiError, apiRequest } from "@/lib/api";
import type { AuthUser, StaffRole } from "@/lib/types";

interface LoginResult {
  mfaRequired: boolean;
  user: AuthUser | null;
}

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  mfaPending: boolean;
  error: string | null;
  login: (email: string, password: string) => Promise<LoginResult>;
  verifyMfa: (code: string) => Promise<AuthUser>;
  cancelMfa: () => void;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function roleHomeRoute(role: StaffRole): string {
  switch (role) {
    case "ADMIN":
      return "/admin";
    case "DOCTOR":
      return "/doctor";
    case "TRIAGE_NURSE":
      return "/nurse";
    case "RECEPTION":
      return "/reception";
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [mfaPending, setMfaPending] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const refreshUser = useCallback(async (): Promise<void> => {
    try {
      const me = await apiRequest<AuthUser>("/auth/me");
      setUser(me);
      setMfaPending(false);
      setError(null);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  const login = useCallback(
    async (email: string, password: string): Promise<LoginResult> => {
      setError(null);
      const data = await apiRequest<{
        mfa_required?: boolean;
        user?: AuthUser;
        id?: string;
        email?: string;
        full_name?: string;
        role?: StaffRole;
        is_active?: boolean;
        mfa_enabled?: boolean;
      }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });

      if (data.mfa_required) {
        setMfaPending(true);
        return { mfaRequired: true, user: null };
      }

      const resolvedUser: AuthUser | null =
        data.user ??
        (data.id && data.email && data.role
          ? {
              id: data.id,
              email: data.email,
              full_name: data.full_name,
              role: data.role,
              is_active: data.is_active ?? true,
              mfa_enabled: data.mfa_enabled,
            }
          : null);

      if (resolvedUser) {
        setUser(resolvedUser);
        setMfaPending(false);
        return { mfaRequired: false, user: resolvedUser };
      }

      const me = await apiRequest<AuthUser>("/auth/me");
      setUser(me);
      setMfaPending(false);
      return { mfaRequired: false, user: me };
    },
    []
  );

  const verifyMfa = useCallback(async (code: string): Promise<AuthUser> => {
    setError(null);
    const cleanCode = code.trim();
    const data = await apiRequest<{ user?: AuthUser } & Partial<AuthUser>>(
      "/auth/mfa/verify",
      {
        method: "POST",
        body: JSON.stringify({ code: cleanCode, totp_code: cleanCode }),
      }
    );

    const resolved =
      data.user ??
      (data.id && data.email && data.role
        ? {
            id: data.id,
            email: data.email,
            full_name: data.full_name,
            role: data.role,
            is_active: data.is_active ?? true,
            mfa_enabled: data.mfa_enabled,
          }
        : null);

    if (resolved) {
      setUser(resolved);
      setMfaPending(false);
      return resolved;
    }

    try {
      const me = await apiRequest<AuthUser>("/auth/me");
      setUser(me);
      setMfaPending(false);
      return me;
    } catch {
      throw new ApiError(
        500,
        "MFA verified, but user profile could not be loaded."
      );
    }
  }, []);

  const cancelMfa = useCallback(async () => {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } catch {
      // Ignore if no cookie was set
    }
    setUser(null);
    setMfaPending(false);
    setError(null);
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } catch {
      // Clear local session state even if cookie already expired
    }
    setUser(null);
    setMfaPending(false);
    setError(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        mfaPending,
        error,
        login,
        verifyMfa,
        cancelMfa,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}