"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { RoleGuardShell } from "@/components/RoleGuardShell";
import { ApiError, apiRequest } from "@/lib/api";
import type {
  BayRecord,
  DoctorRecord,
  TimelineEventItem,
  TriageAnalytics,
} from "@/lib/types";

interface UndoResult {
  undone_action_type: string;
  patient_token: string;
  restored_state: Record<string, unknown>;
}

export default function AdminPage() {
  const [analytics, setAnalytics] = useState<TriageAnalytics | null>(null);
  const [doctors, setDoctors] = useState<DoctorRecord[]>([]);
  const [bays, setBays] = useState<BayRecord[]>([]);
  const [timeline, setTimeline] = useState<TimelineEventItem[]>([]);

  const [tokenFilter, setTokenFilter] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // New doctor form
  const [doctorCode, setDoctorCode] = useState<string>("");
  const [doctorName, setDoctorName] = useState<string>("");
  const [specialty, setSpecialty] = useState<string>("Emergency Medicine");

  // New bay form
  const [bayCode, setBayCode] = useState<string>("");
  const [bayType, setBayType] = useState<string>("RESUSCITATION");
  const [capacityTier, setCapacityTier] = useState<string>("2");

  const [submitting, setSubmitting] = useState<boolean>(false);
  const [undoBusy, setUndoBusy] = useState<boolean>(false);

  const loadAdminState = useCallback(async (filterToken = "") => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const cleanToken = filterToken.trim().toUpperCase();
      const timelinePath = cleanToken
        ? `/triage/timeline?patient_token=${encodeURIComponent(cleanToken)}&limit=100`
        : "/triage/timeline?limit=100";

      const [stats, docs, bayList, events] = await Promise.all([
        apiRequest<TriageAnalytics>("/triage/analytics"),
        apiRequest<DoctorRecord[]>("/operations/doctors"),
        apiRequest<BayRecord[]>("/operations/bays"),
        apiRequest<TimelineEventItem[]>(timelinePath),
      ]);

      setAnalytics(stats);
      setDoctors(docs);
      setBays(bayList);
      setTimeline(events);
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.detail : "Failed to load admin console."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAdminState("");
  }, [loadAdminState]);

  async function handleCreateDoctor(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setErrorMsg(null);
    setBanner(null);
    try {
      const created = await apiRequest<DoctorRecord>("/operations/doctors", {
        method: "POST",
        body: JSON.stringify({
          doctor_code: doctorCode.trim().toUpperCase(),
          display_name: doctorName.trim(),
          specialty: specialty.trim(),
          is_available: true,
        }),
      });
      setBanner(`Registered doctor ${created.doctor_code} (${created.display_name}).`);
      setDoctorCode("");
      setDoctorName("");
      await loadAdminState(tokenFilter);
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.detail : "Failed to register doctor."
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCreateBay(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setErrorMsg(null);
    setBanner(null);
    try {
      const created = await apiRequest<BayRecord>("/operations/bays", {
        method: "POST",
        body: JSON.stringify({
          bay_code: bayCode.trim().toUpperCase(),
          bay_type: bayType.trim().toUpperCase(),
          capacity_tier: Number(capacityTier),
          is_operational: true,
        }),
      });
      setBanner(`Created treatment bay ${created.bay_code} (${created.bay_type}).`);
      setBayCode("");
      await loadAdminState(tokenFilter);
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.detail : "Failed to create treatment bay."
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleUndoLast() {
    setUndoBusy(true);
    setErrorMsg(null);
    setBanner(null);
    try {
      const res = await apiRequest<UndoResult>("/triage/undo", {
        method: "POST",
      });
      setBanner(
        `Reverted last action (${res.undone_action_type}) for ${res.patient_token}.`
      );
      await loadAdminState(tokenFilter);
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.detail : "No reversible action to undo."
      );
    } finally {
      setUndoBusy(false);
    }
  }

  return (
    <RoleGuardShell
      allowedRoles={["ADMIN"]}
      title="Admin Operations & Resource Control"
      subtitle="Provision doctors and treatment bays, inspect the clinical timeline, and revert recent actions via LIFO undo."
    >
      {banner && (
        <div className="mb-5 rounded border border-[#10b981]/40 bg-[#10b981]/10 px-4 py-3 font-mono text-xs text-[#10b981]">
          {banner}
        </div>
      )}

      {errorMsg && (
        <div className="mb-5 rounded border border-[#ef4444]/40 bg-[#ef4444]/10 px-4 py-3 text-xs text-[#ef4444]">
          {errorMsg}
        </div>
      )}

      {/* Top operational strip */}
      <section className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded border border-[#1e293b] bg-[#0f172a] p-4">
          <p className="text-xs uppercase tracking-wider text-[#94a3b8]">
            Active Queue Depth
          </p>
          <p className="mt-1.5 font-mono text-2xl font-semibold text-[#f8fafc]">
            {analytics ? analytics.active_queue_count : "--"}
          </p>
        </div>
        <div className="rounded border border-[#1e293b] bg-[#0f172a] p-4">
          <p className="text-xs uppercase tracking-wider text-[#94a3b8]">
            Doctors Available
          </p>
          <p className="mt-1.5 font-mono text-2xl font-semibold text-[#38bdf8]">
            {analytics
              ? `${analytics.doctors_available} / ${analytics.doctors_total}`
              : "--"}
          </p>
        </div>
        <div className="rounded border border-[#1e293b] bg-[#0f172a] p-4">
          <p className="text-xs uppercase tracking-wider text-[#94a3b8]">
            Bays Occupied
          </p>
          <p className="mt-1.5 font-mono text-2xl font-semibold text-[#f59e0b]">
            {analytics
              ? `${analytics.bays_occupied} / ${analytics.bays_operational}`
              : "--"}
          </p>
        </div>
        <div className="rounded border border-[#1e293b] bg-[#0f172a] p-4">
          <p className="text-xs uppercase tracking-wider text-[#94a3b8]">
            Aging Background Loop
          </p>
          <p className="mt-1.5 font-mono text-lg font-semibold text-[#10b981]">
            {analytics
              ? analytics.aging_loop_running
                ? "RUNNING"
                : "STOPPED"
              : "--"}
          </p>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left column: Provision Doctors & Bays + Undo Control */}
        <div className="space-y-6 lg:col-span-1">
          <section className="space-y-3 rounded border border-[#1e293b] bg-[#0f172a] p-5">
            <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
              Stack Reversion
            </p>
            <h2 className="text-base font-semibold text-[#f8fafc]">
              LIFO Undo Stack
            </h2>
            <p className="text-xs text-[#94a3b8]">
              Revert the most recent reversible triage, vitals, queue pop, or
              resource assignment action.
            </p>
            <button
              type="button"
              onClick={handleUndoLast}
              disabled={undoBusy}
              className="w-full rounded border border-[#f59e0b]/50 bg-[#162033] px-4 py-2 text-xs font-semibold uppercase tracking-wider text-[#f59e0b] hover:bg-[#1e293b] disabled:opacity-50"
            >
              {undoBusy ? "Reverting..." : "Undo Last Action"}
            </button>
          </section>

          <section className="space-y-3 rounded border border-[#1e293b] bg-[#0f172a] p-5">
            <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
              Staff Registry
            </p>
            <h2 className="text-base font-semibold text-[#f8fafc]">
              Add Physician
            </h2>
            <form onSubmit={handleCreateDoctor} className="space-y-3 text-xs">
              <div>
                <label className="block text-[#94a3b8]">Doctor Code</label>
                <input
                  type="text"
                  required
                  value={doctorCode}
                  onChange={(e) => setDoctorCode(e.target.value.toUpperCase())}
                  placeholder="DOC-02"
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Display Name</label>
                <input
                  type="text"
                  required
                  value={doctorName}
                  onChange={(e) => setDoctorName(e.target.value)}
                  placeholder="Dr. Rohan Das"
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-1.5 text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Specialty</label>
                <input
                  type="text"
                  required
                  value={specialty}
                  onChange={(e) => setSpecialty(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-1.5 text-[#f8fafc]"
                />
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded bg-[#38bdf8] px-4 py-2 text-xs font-semibold uppercase tracking-wider text-[#090d16] hover:opacity-90 disabled:opacity-50"
              >
                Register Doctor
              </button>
            </form>
          </section>

          <section className="space-y-3 rounded border border-[#1e293b] bg-[#0f172a] p-5">
            <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
              Bay Registry
            </p>
            <h2 className="text-base font-semibold text-[#f8fafc]">
              Add Treatment Bay
            </h2>
            <form onSubmit={handleCreateBay} className="space-y-3 text-xs">
              <div>
                <label className="block text-[#94a3b8]">Bay Code</label>
                <input
                  type="text"
                  required
                  value={bayCode}
                  onChange={(e) => setBayCode(e.target.value.toUpperCase())}
                  placeholder="BAY-T2"
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-[#94a3b8]">Bay Type</label>
                  <input
                    type="text"
                    required
                    value={bayType}
                    onChange={(e) => setBayType(e.target.value.toUpperCase())}
                    className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                  />
                </div>
                <div>
                  <label className="block text-[#94a3b8]">Tier (1-5)</label>
                  <input
                    type="number"
                    min={1}
                    max={5}
                    required
                    value={capacityTier}
                    onChange={(e) => setCapacityTier(e.target.value)}
                    className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                  />
                </div>
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded border border-[#38bdf8]/50 bg-[#162033] px-4 py-2 text-xs font-semibold uppercase tracking-wider text-[#38bdf8] hover:bg-[#1e293b] disabled:opacity-50"
              >
                Create Bay
              </button>
            </form>
          </section>
        </div>

        {/* Right 2 columns: Doctors, Bays & Chronological Action Timeline */}
        <div className="space-y-6 lg:col-span-2">
          <div className="grid gap-4 md:grid-cols-2">
            <section className="rounded border border-[#1e293b] bg-[#0f172a] p-4">
              <h3 className="font-mono text-xs uppercase tracking-wider text-[#94a3b8]">
                Doctors ({doctors.length})
              </h3>
              <div className="mt-3 divide-y divide-[#1e293b] text-xs">
                {doctors.length === 0 ? (
                  <p className="py-3 text-[#94a3b8]">No doctors registered.</p>
                ) : (
                  doctors.map((d) => (
                    <div
                      key={d.id}
                      className="flex items-center justify-between py-2.5"
                    >
                      <div>
                        <span className="font-mono font-semibold text-[#38bdf8]">
                          {d.doctor_code}
                        </span>{" "}
                        <span className="text-[#f8fafc]">{d.display_name}</span>
                        <div className="text-[11px] text-[#94a3b8]">
                          {d.specialty}
                        </div>
                      </div>
                      <span
                        className={`rounded px-2 py-0.5 font-mono text-[11px] ${
                          d.is_available
                            ? "bg-[#10b981]/15 text-[#10b981]"
                            : "bg-[#f59e0b]/15 text-[#f59e0b]"
                        }`}
                      >
                        {d.is_available ? "AVAILABLE" : "BUSY"}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </section>

            <section className="rounded border border-[#1e293b] bg-[#0f172a] p-4">
              <h3 className="font-mono text-xs uppercase tracking-wider text-[#94a3b8]">
                Treatment Bays ({bays.length})
              </h3>
              <div className="mt-3 divide-y divide-[#1e293b] text-xs">
                {bays.length === 0 ? (
                  <p className="py-3 text-[#94a3b8]">No bays configured.</p>
                ) : (
                  bays.map((b) => (
                    <div
                      key={b.id}
                      className="flex items-center justify-between py-2.5"
                    >
                      <div>
                        <span className="font-mono font-semibold text-[#38bdf8]">
                          {b.bay_code}
                        </span>{" "}
                        <span className="font-mono text-[#f8fafc]">
                          {b.bay_type} T{b.capacity_tier}
                        </span>
                      </div>
                      <span
                        className={`rounded px-2 py-0.5 font-mono text-[11px] ${
                          !b.is_operational
                            ? "bg-[#ef4444]/15 text-[#ef4444]"
                            : b.is_occupied
                            ? "bg-[#f59e0b]/15 text-[#f59e0b]"
                            : "bg-[#10b981]/15 text-[#10b981]"
                        }`}
                      >
                        {!b.is_operational
                          ? "OFFLINE"
                          : b.is_occupied
                          ? "OCCUPIED"
                          : "OPEN"}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </section>
          </div>

          <section className="rounded border border-[#1e293b] bg-[#0f172a] p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
                  Clinical Action Log
                </p>
                <h2 className="mt-0.5 text-base font-semibold text-[#f8fafc]">
                  Timeline Events ({timeline.length})
                </h2>
              </div>

              <div className="flex items-center gap-2 text-xs">
                <input
                  type="text"
                  value={tokenFilter}
                  onChange={(e) => setTokenFilter(e.target.value.toUpperCase())}
                  placeholder="Filter token (TRG-00001)"
                  className="w-44 rounded border border-[#1e293b] bg-[#090d16] px-3 py-1.5 font-mono text-[#f8fafc]"
                />
                <button
                  type="button"
                  onClick={() => void loadAdminState(tokenFilter)}
                  disabled={loading}
                  className="rounded border border-[#1e293b] bg-[#162033] px-3 py-1.5 font-medium text-[#f8fafc] hover:bg-[#1e293b]"
                >
                  {loading ? "Loading..." : "Apply"}
                </button>
              </div>
            </div>

            <div className="mt-4 max-h-96 divide-y divide-[#1e293b] overflow-y-auto rounded border border-[#1e293b] bg-[#090d16]">
              {timeline.length === 0 ? (
                <p className="p-5 text-xs text-[#94a3b8]">
                  No timeline events recorded yet.
                </p>
              ) : (
                [...timeline].reverse().map((ev) => (
                  <div key={ev.event_id} className="p-3.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 font-mono">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-[#38bdf8]">
                          {ev.patient_token}
                        </span>
                        <span className="rounded bg-[#162033] px-2 py-0.5 text-[11px] text-[#f8fafc]">
                          {ev.action_type}
                        </span>
                        {ev.undone && (
                          <span className="rounded bg-[#f59e0b]/15 px-2 py-0.5 text-[11px] text-[#f59e0b]">
                            UNDONE
                          </span>
                        )}
                      </div>
                      <span className="text-[11px] text-[#94a3b8]">
                        {new Date(ev.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                    <p className="mt-1.5 text-[#f8fafc]">
                      {ev.summary || `${ev.action_type} on ${ev.patient_token}`}
                    </p>
                  </div>
                ))
              )}
            </div>
          </section>
        </div>
      </div>
    </RoleGuardShell>
  );
}