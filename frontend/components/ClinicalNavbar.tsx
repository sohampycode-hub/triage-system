"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { roleHomeRoute, useAuth } from "@/lib/auth";
import type { StaffRole } from "@/lib/types";

interface NavItem {
  label: string;
  href: string;
  roles: StaffRole[];
}

const NAV_ITEMS: NavItem[] = [
  {
    label: "Command Queue",
    href: "/",
    roles: ["ADMIN", "DOCTOR", "TRIAGE_NURSE", "RECEPTION"],
  },
  {
    label: "Reception Intake",
    href: "/reception",
    roles: ["RECEPTION", "TRIAGE_NURSE", "ADMIN"],
  },
  {
    label: "Triage Nurse",
    href: "/nurse",
    roles: ["TRIAGE_NURSE", "DOCTOR", "ADMIN"],
  },
  {
    label: "Doctor Console",
    href: "/doctor",
    roles: ["DOCTOR", "ADMIN"],
  },
  {
    label: "Admin Operations",
    href: "/admin",
    roles: ["ADMIN"],
  },
];

export function ClinicalNavbar() {
  const { user, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  const visibleItems = user
    ? NAV_ITEMS.filter((item) => item.roles.includes(user.role))
    : [];

  async function handleLogout() {
    await logout();
    router.push("/login");
  }

  return (
    <nav className="border-b border-[#1e293b] bg-[#0f172a]">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-3.5">
        <div className="flex items-center gap-6">
          <Link
            href={user ? roleHomeRoute(user.role) : "/"}
            className="font-mono text-xs font-semibold uppercase tracking-widest text-[#38bdf8]"
          >
            ETMS // TRIAGE
          </Link>

          <div className="flex flex-wrap items-center gap-1">
            {visibleItems.map((item) => {
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                    active
                      ? "bg-[#162033] text-[#f8fafc] ring-1 ring-[#38bdf8]/50"
                      : "text-[#94a3b8] hover:bg-[#162033]/60 hover:text-[#f8fafc]"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </div>
        </div>

        <div className="flex items-center gap-3">
          {user ? (
            <>
              <div className="text-right">
                <div className="text-xs font-medium text-[#f8fafc]">
                  {user.email}
                </div>
                <div className="font-mono text-[11px] text-[#38bdf8]">
                  ROLE: {user.role}
                </div>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                className="rounded border border-[#1e293b] bg-[#162033] px-3 py-1.5 text-xs font-medium text-[#f8fafc] hover:border-[#ef4444]/60 hover:text-[#ef4444]"
              >
                Sign Out
              </button>
            </>
          ) : (
            <Link
              href="/login"
              className="rounded border border-[#38bdf8]/50 bg-[#162033] px-3.5 py-1.5 text-xs font-medium text-[#38bdf8] hover:bg-[#1e293b]"
            >
              Staff Sign In
            </Link>
          )}
        </div>
      </div>
    </nav>
  );
}