"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { RoleGuardShell } from "@/components/RoleGuardShell";
import { ScoreBreakdownPanel } from "@/components/ScoreBreakdownPanel";
import { ApiError, apiRequest } from "@/lib/api";
import type { BayRecord, DoctorRecord, QueueEntry } from "@/lib/types";

interface VitalHistoryEntry {
  id: string;
  spo2: number;
  heart_rate: number;
  systolic_bp: number;
  diastolic_bp: number;
  respiratory_rate: number;
  temperature_c: number;
  consciousness_avpu: string;
  pain_score: number;
  chief_complaint: string;
  chief_complaint_severity: number;
  resource_demand_level: number;
  recorded_at: string;
}

interface ScoreHistoryEntry {
  id: string;
  priority_score: number;
  base_score: number;
  aging_bonus: number;
  red_flag_override: boolean;
  red_flag_reasons: string[];
  factor_breakdown?: Record<string, number>;
  calculated_at: string;
}

interface PatientChartData {
  patient_token: string;
  arrival_sequence: number;
  full_name: string;
  phone: string | null;
  age_years: number;
  sex: string;
  existing_conditions: string[];
  workflow_status: string;
  arrived_at: string;
  vitals_history: VitalHistoryEntry[];
  score_history: ScoreHistoryEntry[];
}

interface PopNextResult {
  patient_token: string;
  priority_score: number;
  red_flag_override: boolean;
  arrival_sequence: number;
  wait_minutes: number;
  red_flag_reasons: string[];
}

export default function DoctorPage() {
  const [queue, setQueue] = useState<QueueEntry[]>([]);
  const [doctors, setDoctors] = useState<DoctorRecord[]>([]);
  const [bays, setBays] = useState<BayRecord[]>([]);
  const [loadingData, setLoadingData] = useState<boolean>(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [statusBanner, setStatusBanner] = useState<string | null>(null);

  // Selected patient token for chart & assignment
  const [targetToken, setTargetToken] = useState<string>("");
  const [chart, setChart] = useState<PatientChartData | null>(null);
  const [chartLoading, setChartLoading] = useState<boolean>(false);

  // Assignment & release state
  const [selectedDoctor, setSelectedDoctor] = useState<string>("");
  const [selectedBay, setSelectedBay] = useState<string>("");
  const [releaseStatus, setReleaseStatus] = useState<string>("DISCHARGED");
  const [handoverNote, setHandoverNote] = useState<string>("");
  const [busyAction, setBusyAction] = useState<boolean>(false);

  const loadWorkspaceData = useCallback(async () => {
    setLoadingData(true);
    setActionError(null);
    try {
      const [qEntries, docs, bayList] = await Promise.all([
        apiRequest<QueueEntry[]>("/triage/queue"),
        apiRequest<DoctorRecord[]>("/operations/doctors"),
        apiRequest<BayRecord[]>("/operations/bays"),
      ]);
      setQueue(qEntries);
      setDoctors(docs);
      setBays(bayList);

      setTargetToken((prev) => prev || qEntries[0]?.patient_token || "");
      const firstAvailDoc = docs.find((d) => d.is_available);
      setSelectedDoctor((prev) => prev || firstAvailDoc?.doctor_code || "");
      const firstFreeBay = bayList.find((b) => b.is_operational && !b.is_occupied);
      setSelectedBay((prev) => prev || firstFreeBay?.bay_code || "");
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.detail : "Failed to load physician workspace."
      );
    } finally {
      setLoadingData(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkspaceData();
  }, [loadWorkspaceData]);

  const fetchChartForToken = useCallback(async (tokenToLoad: string) => {
    const clean = tokenToLoad.trim().toUpperCase();
    if (!clean) return;
    setChartLoading(true);
    setActionError(null);
    try {
      const data = await apiRequest<PatientChartData>(
        `/triage/patients/${encodeURIComponent(clean)}/chart`
      );
      setChart(data);
    } catch (err) {
      setChart(null);
      setActionError(
        err instanceof ApiError ? err.detail : "Unable to load patient chart."
      );
    } finally {
      setChartLoading(false);
    }
  }, []);

  async function handlePopNext() {
    setBusyAction(true);
    setActionError(null);
    setStatusBanner(null);
    try {
      const popped = await apiRequest<PopNextResult>("/triage/queue/pop-next", {
        method: "POST",
      });
      setTargetToken(popped.patient_token);
      setStatusBanner(
        `Dispatched ${popped.patient_token} (Priority ${popped.priority_score.toFixed(
          2
        )}) for immediate physician care.`
      );
      await loadWorkspaceData();
      await fetchChartForToken(popped.patient_token);
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.detail : "Failed to dispatch next patient."
      );
    } finally {
      setBusyAction(false);
    }
  }

  async function handleAssignSubmit(e: FormEvent) {
    e.preventDefault();
    const cleanToken = targetToken.trim().toUpperCase();
    if (!cleanToken) {
      setActionError("Enter a patient token to assign.");
      return;
    }
    setBusyAction(true);
    setActionError(null);
    setStatusBanner(null);
    try {
      const res = await apiRequest<{
        patient_token: string;
        workflow_status: string;
        doctor_code: string | null;
        bay_code: string | null;
      }>("/operations/assign", {
        method: "POST",
        body: JSON.stringify({
          patient_token: cleanToken,
          doctor_code: selectedDoctor || null,
          bay_code: selectedBay || null,
        }),
      });
      setStatusBanner(
        `Assigned ${res.patient_token} -> Doctor: ${
          res.doctor_code ?? "None"
        }, Bay: ${res.bay_code ?? "None"} (${res.workflow_status}).`
      );
      await loadWorkspaceData();
      await fetchChartForToken(cleanToken);
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.detail : "Resource assignment failed."
      );
    } finally {
      setBusyAction(false);
    }
  }

  async function handleReleaseResources() {
    const cleanToken = targetToken.trim().toUpperCase();
    if (!cleanToken) {
      setActionError("Enter a patient token to release.");
      return;
    }
    setBusyAction(true);
    setActionError(null);
    setStatusBanner(null);
    try {
      const res = await apiRequest<{
        patient_token: string;
        workflow_status: string;
        released_doctor_code: string | null;
        released_bay_code: string | null;
      }>("/operations/release", {
        method: "POST",
        body: JSON.stringify({
          patient_token: cleanToken,
          next_status: releaseStatus,
        }),
      });
      const cleanNote = handoverNote.trim();
      setStatusBanner(
        `Released ${res.patient_token} (Doctor: ${
          res.released_doctor_code ?? "None"
        }, Bay: ${res.released_bay_code ?? "None"}) -> ${res.workflow_status}${
          cleanNote ? ` | Handover: ${cleanNote}` : ""
        }.`
      );
      setHandoverNote("");
      await loadWorkspaceData();
      await fetchChartForToken(cleanToken);
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.detail : "Failed to release resources."
      );
    } finally {
      setBusyAction(false);
    }
  }

  const activeQueueItem = queue.find(
    (q) => q.patient_token === targetToken.trim().toUpperCase()
  );
  const chosenBay = bays.find((b) => b.bay_code === selectedBay);
  const bayTierWarning =
    activeQueueItem &&
    chosenBay &&
    activeQueueItem.resource_demand_level > chosenBay.capacity_tier
      ? `Patient demand L${activeQueueItem.resource_demand_level} exceeds ${chosenBay.bay_code} tier T${chosenBay.capacity_tier}.`
      : null;

  const latestScoreEntry = chart?.score_history[0]
    ? {
        ...chart.score_history[0],
        factor_breakdown: chart.score_history[0].factor_breakdown ?? {},
      }
    : undefined;

  return (
    <RoleGuardShell
      allowedRoles={["DOCTOR", "ADMIN"]}
      title="Physician Triage & Care Console"
      subtitle="Dispatch highest-acuity patients, inspect decrypted charts, and assign doctors and treatment bays."
    >
      {statusBanner && (
        <div className="mb-5 rounded border border-[#10b981]/40 bg-[#10b981]/10 px-4 py-3 text-xs font-mono text-[#10b981]">
          {statusBanner}
        </div>
      )}

      {actionError && (
        <div className="mb-5 rounded border border-[#ef4444]/40 bg-[#ef4444]/10 px-4 py-3 text-xs text-[#ef4444]">
          {actionError}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left column: Queue Dispatch + Doctor/Bay Assignment */}
        <div className="space-y-6 lg:col-span-1">
          <section className="space-y-3 rounded border border-[#1e293b] bg-[#0f172a] p-5">
            <div className="flex items-center justify-between">
              <div>
                <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
                  Next In Line
                </p>
                <h2 className="mt-0.5 text-base font-semibold text-[#f8fafc]">
                  Queue Dispatch ({queue.length})
                </h2>
              </div>
              <button
                type="button"
                onClick={() => void loadWorkspaceData()}
                disabled={loadingData}
                className="rounded border border-[#1e293b] bg-[#162033] px-2.5 py-1 text-xs text-[#94a3b8] hover:text-[#f8fafc]"
              >
                Sync
              </button>
            </div>

            <button
              type="button"
              onClick={handlePopNext}
              disabled={busyAction || queue.length === 0}
              className="w-full rounded bg-[#38bdf8] px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-[#090d16] hover:opacity-90 disabled:opacity-40"
            >
              {busyAction ? "Processing..." : "Pop Highest-Priority Patient"}
            </button>

            <div className="max-h-52 divide-y divide-[#1e293b] overflow-y-auto rounded border border-[#1e293b] bg-[#090d16]">
              {queue.length === 0 ? (
                <p className="p-4 text-xs text-[#94a3b8]">Queue is empty.</p>
              ) : (
                queue.map((item) => (
                  <button
                    key={item.patient_token}
                    type="button"
                    onClick={() => {
                      setTargetToken(item.patient_token);
                      void fetchChartForToken(item.patient_token);
                    }}
                    className={`flex w-full items-center justify-between px-3.5 py-2.5 text-left text-xs transition-colors ${
                      targetToken === item.patient_token
                        ? "bg-[#162033] text-[#f8fafc]"
                        : "text-[#94a3b8] hover:bg-[#162033]/50 hover:text-[#f8fafc]"
                    }`}
                  >
                    <span className="font-mono font-semibold text-[#38bdf8]">
                      #{item.rank} {item.patient_token}
                    </span>
                    <span className="font-mono">
                      {item.priority_score.toFixed(1)}
                      {item.red_flag_override ? " [FLAG]" : ""}
                    </span>
                  </button>
                ))
              )}
            </div>
          </section>

          <section className="space-y-3 rounded border border-[#1e293b] bg-[#0f172a] p-5">
            <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
              Care Allocation
            </p>
            <h2 className="text-base font-semibold text-[#f8fafc]">
              Doctor & Bay Assignment
            </h2>

            <form onSubmit={handleAssignSubmit} className="space-y-3 text-xs">
              <div>
                <label className="block text-[#94a3b8]">Patient Token</label>
                <input
                  type="text"
                  required
                  value={targetToken}
                  onChange={(e) => setTargetToken(e.target.value.toUpperCase())}
                  placeholder="TRG-00001"
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-1.5 font-mono text-sm text-[#f8fafc]"
                />
              </div>

              <div>
                <label className="block text-[#94a3b8]">Doctor (Specialty Routing)</label>
                <select
                  value={selectedDoctor}
                  onChange={(e) => setSelectedDoctor(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 font-mono text-[#f8fafc]"
                >
                  <option value="">-- No Doctor Change --</option>
                  {doctors.map((doc) => (
                    <option key={doc.id} value={doc.doctor_code}>
                      {doc.doctor_code} — {doc.display_name} [{doc.specialty}] (
                      {doc.is_available ? "Available" : "Busy"})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[#94a3b8]">Treatment Bay (Capacity Tier)</label>
                <select
                  value={selectedBay}
                  onChange={(e) => setSelectedBay(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 font-mono text-[#f8fafc]"
                >
                  <option value="">-- No Bay Change --</option>
                  {bays.map((bay) => (
                    <option key={bay.id} value={bay.bay_code}>
                      {bay.bay_code} [{bay.bay_type} T{bay.capacity_tier}] —{" "}
                      {!bay.is_operational
                        ? "Offline"
                        : bay.is_occupied
                        ? "Occupied"
                        : "Open"}
                    </option>
                  ))}
                </select>
                {bayTierWarning && (
                  <p className="mt-1 font-mono text-[11px] text-[#f59e0b]">
                    {bayTierWarning}
                  </p>
                )}
              </div>

              <button
                type="submit"
                disabled={busyAction}
                className="w-full rounded border border-[#38bdf8]/50 bg-[#162033] px-4 py-2 text-xs font-semibold uppercase tracking-wider text-[#38bdf8] hover:bg-[#1e293b] disabled:opacity-50"
              >
                Assign Doctor & Bay
              </button>
            </form>

            <div className="border-t border-[#1e293b] pt-3 text-xs">
              <label className="block text-[#94a3b8]">
                Release & Transition Status
              </label>
              <input
                type="text"
                value={handoverNote}
                onChange={(e) => setHandoverNote(e.target.value)}
                placeholder="Handover / disposition note (optional)"
                className="mt-1.5 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 text-xs text-[#f8fafc]"
              />
              <div className="mt-2 flex gap-2">
                <select
                  value={releaseStatus}
                  onChange={(e) => setReleaseStatus(e.target.value)}
                  className="flex-1 rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                >
                  <option value="DISCHARGED">DISCHARGED</option>
                  <option value="ADMITTED">ADMITTED</option>
                  <option value="TRANSFERRED">TRANSFERRED</option>
                </select>
                <button
                  type="button"
                  disabled={busyAction}
                  onClick={handleReleaseResources}
                  className="rounded border border-[#f59e0b]/50 bg-[#162033] px-3 py-1.5 font-medium text-[#f59e0b] hover:bg-[#1e293b] disabled:opacity-50"
                >
                  Release
                </button>
              </div>
            </div>
          </section>
        </div>

        {/* Right 2 columns: Decrypted Clinical Chart */}
        <section className="space-y-4 rounded border border-[#1e293b] bg-[#0f172a] p-5 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
                Audited PHI Chart
              </p>
              <h2 className="mt-0.5 text-base font-semibold text-[#f8fafc]">
                Patient Clinical Record
              </h2>
            </div>

            <div className="flex items-center gap-2">
              <input
                type="text"
                value={targetToken}
                onChange={(e) => setTargetToken(e.target.value.toUpperCase())}
                placeholder="TRG-00001"
                className="w-32 rounded border border-[#1e293b] bg-[#090d16] px-3 py-1.5 font-mono text-xs text-[#f8fafc]"
              />
              <button
                type="button"
                onClick={() => void fetchChartForToken(targetToken)}
                disabled={chartLoading}
                className="rounded border border-[#38bdf8]/50 bg-[#162033] px-3.5 py-1.5 text-xs font-medium text-[#38bdf8] hover:bg-[#1e293b] disabled:opacity-50"
              >
                {chartLoading ? "Loading..." : "Load Chart"}
              </button>
            </div>
          </div>

          {!chart ? (
            <div className="rounded border border-[#1e293b] bg-[#090d16] p-6 text-xs text-[#94a3b8]">
              Select a patient token and click Load Chart to inspect decrypted
              demographics, vital sign logs, and score evaluations. Every chart
              read is recorded in the clinical audit trail.
            </div>
          ) : (
            <div className="space-y-5 text-xs">
              <div className="rounded border border-[#1e293b] bg-[#090d16] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-mono text-sm font-semibold text-[#38bdf8]">
                      {chart.patient_token}
                    </span>
                    <span className="ml-3 text-sm font-semibold text-[#f8fafc]">
                      {chart.full_name}
                    </span>
                  </div>
                  <span className="rounded bg-[#162033] px-2.5 py-1 font-mono text-[11px] text-[#f8fafc]">
                    {chart.workflow_status}
                  </span>
                </div>

                <div className="mt-3 grid grid-cols-2 gap-2 font-mono text-[#94a3b8] sm:grid-cols-4">
                  <div>
                    Age/Sex:{" "}
                    <span className="text-[#f8fafc]">
                      {chart.age_years}y / {chart.sex}
                    </span>
                  </div>
                  <div>
                    Phone:{" "}
                    <span className="text-[#f8fafc]">{chart.phone ?? "N/A"}</span>
                  </div>
                  <div className="col-span-2">
                    Conditions:{" "}
                    <span className="text-[#f8fafc]">
                      {chart.existing_conditions.length > 0
                        ? chart.existing_conditions.join(", ")
                        : "None"}
                    </span>
                  </div>
                </div>
              </div>

              <ScoreBreakdownPanel latestScore={latestScoreEntry} />

              <div>
                <h3 className="font-mono text-xs uppercase tracking-wider text-[#94a3b8]">
                  Score History ({chart.score_history.length})
                </h3>
                <div className="mt-2 overflow-x-auto rounded border border-[#1e293b]">
                  <table className="w-full text-left font-mono">
                    <thead className="border-b border-[#1e293b] bg-[#162033] text-[#94a3b8]">
                      <tr>
                        <th className="px-3 py-2">Priority</th>
                        <th className="px-3 py-2">Base</th>
                        <th className="px-3 py-2">Aging</th>
                        <th className="px-3 py-2">Red Flag</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1e293b]">
                      {chart.score_history.map((s) => (
                        <tr key={s.id}>
                          <td className="px-3 py-2 font-semibold text-[#f8fafc]">
                            {s.priority_score.toFixed(2)}
                          </td>
                          <td className="px-3 py-2">{s.base_score.toFixed(2)}</td>
                          <td className="px-3 py-2">+{s.aging_bonus.toFixed(2)}</td>
                          <td className="px-3 py-2">
                            {s.red_flag_override ? (
                              <span className="text-[#ef4444]">
                                YES ({s.red_flag_reasons.join(", ")})
                              </span>
                            ) : (
                              <span className="text-[#94a3b8]">No</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div>
                <h3 className="font-mono text-xs uppercase tracking-wider text-[#94a3b8]">
                  Vitals Log ({chart.vitals_history.length})
                </h3>
                <div className="mt-2 overflow-x-auto rounded border border-[#1e293b]">
                  <table className="w-full text-left font-mono">
                    <thead className="border-b border-[#1e293b] bg-[#162033] text-[#94a3b8]">
                      <tr>
                        <th className="px-3 py-2">SpO2</th>
                        <th className="px-3 py-2">HR</th>
                        <th className="px-3 py-2">BP</th>
                        <th className="px-3 py-2">RR</th>
                        <th className="px-3 py-2">Temp</th>
                        <th className="px-3 py-2">AVPU</th>
                        <th className="px-3 py-2">Note</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1e293b]">
                      {chart.vitals_history.map((v) => (
                        <tr key={v.id}>
                          <td className="px-3 py-2">{v.spo2}%</td>
                          <td className="px-3 py-2">{v.heart_rate}</td>
                          <td className="px-3 py-2">
                            {v.systolic_bp}/{v.diastolic_bp}
                          </td>
                          <td className="px-3 py-2">{v.respiratory_rate}</td>
                          <td className="px-3 py-2">{v.temperature_c}°C</td>
                          <td className="px-3 py-2">{v.consciousness_avpu}</td>
                          <td className="px-3 py-2 font-sans text-[#94a3b8]">
                            {v.chief_complaint}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </section>
      </div>
    </RoleGuardShell>
  );
}