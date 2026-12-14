"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { roleHomeRoute, useAuth } from "@/lib/auth";
import type { StaffRole } from "@/lib/types";

interface RoleGuardShellProps {
  allowedRoles: StaffRole[];
  title: string;
  subtitle: string;
  children?: React.ReactNode;
}

export function RoleGuardShell({
  allowedRoles,
  title,
  subtitle,
  children,
}: RoleGuardShellProps) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (loading) return;
    if (!user) {
      router.replace("/login");
      return;
    }
    if (!allowedRoles.includes(user.role)) {
      router.replace(roleHomeRoute(user.role));
    }
  }, [allowedRoles, loading, router, user]);

  if (loading || !user || !allowedRoles.includes(user.role)) {
    return (
      <main className="mx-auto max-w-6xl px-6 py-10">
        <div className="rounded border border-[#1e293b] bg-[#0f172a] p-6 font-mono text-xs text-[#94a3b8]">
          Verifying role authorization...
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl px-6 py-8">
      <header className="border-b border-[#1e293b] pb-5">
        <p className="font-mono text-xs uppercase tracking-widest text-[#38bdf8]">
          {user.role} WORKSPACE
        </p>
        <h1 className="mt-1 text-2xl font-semibold text-[#f8fafc]">{title}</h1>
        <p className="mt-1 text-sm text-[#94a3b8]">{subtitle}</p>
      </header>
      <div className="mt-6">
        {children ?? (
          <div className="rounded border border-[#1e293b] bg-[#0f172a] p-6 text-sm text-[#94a3b8]">
            Role workspace shell active. Full operational tools unlock in Phases 21–26.
          </div>
        )}
      </div>
    </main>
  );
}