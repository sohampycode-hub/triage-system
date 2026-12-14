"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ClinicalActivityTicker,
  type ActivityTickerEvent,
} from "@/components/ClinicalActivityTicker";
import { roleHomeRoute, useAuth } from "@/lib/auth";
import { apiRequest } from "@/lib/api";
import type { QueueEntry, StaffRole, TriageAnalytics } from "@/lib/types";

const WS_URL =
  process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000/api/v1/triage/ws";

interface ConsoleCard {
  role: StaffRole;
  title: string;
  href: string;
  description: string;
}

const CONSOLE_CARDS: ConsoleCard[] = [
  {
    role: "RECEPTION",
    title: "Reception & Intake",
    href: "/reception",
    description: "Encrypted patient registration plus Open-Meteo & OSRM telemetry.",
  },
  {
    role: "TRIAGE_NURSE",
    title: "Triage Nurse Station",
    href: "/nurse",
    description: "Log vitals, advance wait-time aging, and track heap reprioritization.",
  },
  {
    role: "DOCTOR",
    title: "Physician Console",
    href: "/doctor",
    description: "Dispatch top-priority patients, inspect charts, and assign bays.",
  },
  {
    role: "ADMIN",
    title: "Admin Operations",
    href: "/admin",
    description: "Manage doctors and bays, review timeline events, and undo actions.",
  },
];

function formatTimeNow(): string {
  return new Date().toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export default function HomePage() {
  const { user } = useAuth();

  const [healthStatus, setHealthStatus] = useState<string>("Checking backend...");
  const [wsState, setWsState] = useState<"CONNECTING" | "LIVE" | "RECONNECTING">(
    "CONNECTING"
  );
  const [lastEventLabel, setLastEventLabel] = useState<string>("Awaiting stream");
  const [tickerEvents, setTickerEvents] = useState<ActivityTickerEvent[]>([]);

  const [analytics, setAnalytics] = useState<TriageAnalytics | null>(null);
  const [queue, setQueue] = useState<QueueEntry[]>([]);
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState<boolean>(false);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);

  const pushTickerEvent = useCallback((eventType: string, summary: string) => {
    const nextEvent: ActivityTickerEvent = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      eventType,
      summary,
      timestamp: formatTimeNow(),
    };
    setTickerEvents((prev) => [nextEvent, ...prev].slice(0, 40));
  }, []);

  const syncTelemetryAndQueue = useCallback(async () => {
    setRefreshing(true);
    try {
      const [stats, entries] = await Promise.all([
        apiRequest<TriageAnalytics>("/triage/analytics"),
        apiRequest<QueueEntry[]>("/triage/queue"),
      ]);
      setAnalytics(stats);
      setQueue(entries);
      setAuthNotice(null);
    } catch (err) {
      setAuthNotice(
        err instanceof Error
          ? err.message
          : "Authenticate via backend session to inspect live queue telemetry."
      );
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    let attempt = 0;

    async function init() {
      try {
        const health = await apiRequest<{ status: string }>("/health");
        if (active) {
          setHealthStatus(`Backend Online (${health.status})`);
        }
      } catch {
        if (active) {
          setHealthStatus("Backend Unreachable");
        }
      }
      if (active) {
        await syncTelemetryAndQueue();
      }
    }

    function connectSocket() {
      if (!active) return;
      setWsState(attempt === 0 ? "CONNECTING" : "RECONNECTING");

      const socket = new WebSocket(WS_URL);
      wsRef.current = socket;

      socket.onopen = () => {
        if (!active) return;
        attempt = 0;
        setWsState("LIVE");
        setLastEventLabel("Stream connected");
        pushTickerEvent("STREAM_OPEN", "WebSocket telemetry channel connected");
      };

      socket.onmessage = (event) => {
        if (!active) return;
        try {
          const payload = JSON.parse(String(event.data)) as {
            type?: string;
            reason?: string;
            patient_token?: string;
            count?: number;
          };
          const msgType = payload.type ?? "EVENT";
          const detail = payload.patient_token
            ? ` (${payload.patient_token})`
            : typeof payload.count === "number"
            ? ` (${payload.count} queued)`
            : "";
          const label = `${msgType}${detail}`;
          setLastEventLabel(label);

          const summaryParts: string[] = [];
          if (payload.patient_token) summaryParts.push(`Token ${payload.patient_token}`);
          if (payload.reason) summaryParts.push(payload.reason);
          if (typeof payload.count === "number") {
            summaryParts.push(`${payload.count} active in queue`);
          }
          pushTickerEvent(
            msgType,
            summaryParts.length > 0 ? summaryParts.join(" • ") : "State broadcast received"
          );

          if (msgType === "QUEUE_UPDATED" || msgType === "OPERATIONS_UPDATED") {
            void syncTelemetryAndQueue();
          }
        } catch {
          setLastEventLabel("Stream message received");
          pushTickerEvent("STREAM_MSG", String(event.data));
        }
      };

      socket.onclose = () => {
        if (!active) return;
        setWsState("RECONNECTING");
        attempt += 1;
        const delayMs = Math.min(8000, 1000 * 2 ** Math.min(attempt, 3));
        setLastEventLabel(`Reconnecting in ${Math.round(delayMs / 1000)}s`);
        pushTickerEvent(
          "STREAM_RECONNECT",
          `Socket closed; retrying in ${Math.round(delayMs / 1000)}s`
        );
        reconnectTimerRef.current = window.setTimeout(connectSocket, delayMs);
      };

      socket.onerror = () => {
        if (!active) return;
        setWsState("RECONNECTING");
      };
    }

    void init();
    connectSocket();

    return () => {
      active = false;
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
      }
      wsRef.current?.close();
      wsRef.current = null;
    };
  }, [pushTickerEvent, syncTelemetryAndQueue]);

  function handleSendPing() {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send("ping");
      setLastEventLabel("Ping sent");
      pushTickerEvent("PING", "Sent keepalive ping to server");
    }
  }

  return (
    <main className="mx-auto max-w-6xl px-6 py-10">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[#1e293b] pb-6">
        <div>
          <p className="font-mono text-xs uppercase tracking-widest text-[#38bdf8]">
            Live Command • Phase 30
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#f8fafc]">
            Emergency Triage Management System
          </h1>
          <p
            role="status"
            aria-live="polite"
            className="mt-1 font-mono text-xs text-[#94a3b8]"
          >
            Stream: {lastEventLabel}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 font-mono text-xs">
          <span className="rounded border border-[#1e293b] bg-[#0f172a] px-3 py-2 text-[#f8fafc]">
            {healthStatus}
          </span>
          <span
            className={`rounded border px-3 py-2 ${
              wsState === "LIVE"
                ? "border-[#10b981]/40 bg-[#10b981]/10 text-[#10b981]"
                : "border-[#38bdf8]/40 bg-[#38bdf8]/10 text-[#38bdf8]"
            }`}
          >
            WS: {wsState}
          </span>
          <button
            type="button"
            onClick={() => void syncTelemetryAndQueue()}
            disabled={refreshing}
            className="rounded border border-[#1e293b] bg-[#0f172a] px-3 py-2 text-[#f8fafc] hover:border-[#38bdf8]/50 disabled:opacity-50"
          >
            {refreshing ? "Syncing..." : "Sync Now"}
          </button>
          <button
            type="button"
            onClick={handleSendPing}
            disabled={wsState !== "LIVE"}
            className="rounded border border-[#1e293b] bg-[#0f172a] px-3 py-2 text-[#94a3b8] hover:text-[#f8fafc] disabled:opacity-40"
          >
            Ping
          </button>
        </div>
      </header>

      {authNotice && (
        <section className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded border border-[#1e293b] bg-[#0f172a] p-4 text-sm text-[#94a3b8]">
          <span>{authNotice}</span>
          <Link
            href="/login"
            className="rounded border border-[#38bdf8]/50 bg-[#162033] px-3.5 py-1.5 font-mono text-xs text-[#38bdf8] hover:bg-[#1e293b]"
          >
            Go to Sign In
          </Link>
        </section>
      )}

      {user && (
        <section className="mt-6">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-mono text-xs uppercase tracking-wider text-[#94a3b8]">
              Role Consoles
            </h2>
            <Link
              href={roleHomeRoute(user.role)}
              className="font-mono text-xs text-[#38bdf8] hover:underline"
            >
              Open Primary ({user.role}) →
            </Link>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {CONSOLE_CARDS.map((card) => (
              <Link
                key={card.href}
                href={card.href}
                className="rounded border border-[#1e293b] bg-[#0f172a] p-4 transition-colors hover:border-[#38bdf8]/50 hover:bg-[#162033]/60"
              >
                <div className="font-mono text-[11px] uppercase text-[#38bdf8]">
                  {card.role}
                </div>
                <div className="mt-1 text-sm font-semibold text-[#f8fafc]">
                  {card.title}
                </div>
                <p className="mt-1.5 text-xs text-[#94a3b8]">{card.description}</p>
              </Link>
            ))}
          </div>
        </section>
      )}

      <section className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded border border-[#1e293b] bg-[#0f172a] p-4">
          <p className="text-xs uppercase tracking-wider text-[#94a3b8]">
            Active Queue
          </p>
          <p className="mt-2 font-mono text-2xl font-semibold text-[#f8fafc]">
            {analytics ? analytics.active_queue_count : "--"}
          </p>
          <p className="mt-1 font-mono text-[11px] text-[#94a3b8]">
            Avg Score:{" "}
            {analytics ? analytics.average_priority_score.toFixed(1) : "--"}
          </p>
        </div>

        <div className="rounded border border-[#1e293b] bg-[#0f172a] p-4">
          <p className="text-xs uppercase tracking-wider text-[#94a3b8]">
            Red-Flag Overrides
          </p>
          <p className="mt-2 font-mono text-2xl font-semibold text-[#ef4444]">
            {analytics ? analytics.red_flag_queue_count : "--"}
          </p>
          <p className="mt-1 font-mono text-[11px] text-[#94a3b8]">
            Max Wait:{" "}
            {analytics ? `${analytics.max_wait_minutes.toFixed(1)}m` : "--"}
          </p>
        </div>

        <div className="rounded border border-[#1e293b] bg-[#0f172a] p-4">
          <p className="text-xs uppercase tracking-wider text-[#94a3b8]">
            Doctors Available
          </p>
          <p className="mt-2 font-mono text-2xl font-semibold text-[#38bdf8]">
            {analytics
              ? `${analytics.doctors_available} / ${analytics.doctors_total}`
              : "--"}
          </p>
          <p className="mt-1 font-mono text-[11px] text-[#94a3b8]">
            Avg Wait:{" "}
            {analytics ? `${analytics.average_wait_minutes.toFixed(1)}m` : "--"}
          </p>
        </div>

        <div className="rounded border border-[#1e293b] bg-[#0f172a] p-4">
          <p className="text-xs uppercase tracking-wider text-[#94a3b8]">
            Bays Occupied
          </p>
          <p className="mt-2 font-mono text-2xl font-semibold text-[#f59e0b]">
            {analytics
              ? `${analytics.bays_occupied} / ${analytics.bays_operational}`
              : "--"}
          </p>
          <p className="mt-1 font-mono text-[11px] text-[#94a3b8]">
            Aging:{" "}
            {analytics ? (analytics.aging_loop_running ? "ACTIVE" : "IDLE") : "--"}
          </p>
        </div>
      </section>

      <section className="mt-8 rounded border border-[#1e293b] bg-[#0f172a]">
        <div className="border-b border-[#1e293b] px-5 py-3.5">
          <h2 className="text-sm font-medium uppercase tracking-wider text-[#f8fafc]">
            Live Priority Queue
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[#1e293b] bg-[#162033] text-xs uppercase text-[#94a3b8]">
              <tr>
                <th scope="col" className="px-5 py-3">
                  Rank
                </th>
                <th scope="col" className="px-5 py-3">
                  Token
                </th>
                <th scope="col" className="px-5 py-3">
                  Priority
                </th>
                <th scope="col" className="px-5 py-3">
                  Wait (min)
                </th>
                <th scope="col" className="px-5 py-3">
                  Demand
                </th>
                <th scope="col" className="px-5 py-3">
                  Red Flag
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1e293b]">
              {queue.length === 0 ? (
                <tr>
                  <td
                    colSpan={6}
                    className="px-5 py-6 text-center text-[#94a3b8]"
                  >
                    No active patients in live queue.
                  </td>
                </tr>
              ) : (
                queue.map((item) => (
                  <tr key={item.patient_token} className="hover:bg-[#162033]/60">
                    <td className="px-5 py-3 font-mono">#{item.rank}</td>
                    <td className="px-5 py-3 font-mono text-[#38bdf8]">
                      {item.patient_token}
                    </td>
                    <td className="px-5 py-3 font-mono font-semibold">
                      {item.priority_score.toFixed(2)}
                    </td>
                    <td className="px-5 py-3 font-mono">
                      {item.wait_minutes.toFixed(1)}
                    </td>
                    <td className="px-5 py-3 font-mono">
                      L{item.resource_demand_level}
                    </td>
                    <td className="px-5 py-3 font-mono">
                      {item.red_flag_override ? (
                        <span className="rounded bg-[#ef4444]/15 px-2 py-0.5 text-xs text-[#ef4444]">
                          RED FLAG
                        </span>
                      ) : (
                        <span className="text-xs text-[#94a3b8]">Standard</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <div className="mt-8">
        <ClinicalActivityTicker
          events={tickerEvents}
          onClear={() => setTickerEvents([])}
        />
      </div>
    </main>
  );
}