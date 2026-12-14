"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { RoleGuardShell } from "@/components/RoleGuardShell";
import { ApiError, apiRequest } from "@/lib/api";
import type { QueueEntry } from "@/lib/types";

interface VitalsUpdateResult {
  patient_token: string;
  previous_priority: number;
  new_priority: number;
  base_score: number;
  aging_bonus: number;
  red_flag_override: boolean;
  red_flag_reasons: string[];
}

export default function NursePage() {
  const [queue, setQueue] = useState<QueueEntry[]>([]);
  const [loadingQueue, setLoadingQueue] = useState<boolean>(false);
  const [queueError, setQueueError] = useState<string | null>(null);

  // Aging tick controls
  const [advanceMinutes, setAdvanceMinutes] = useState<string>("15");
  const [agingBusy, setAgingBusy] = useState<boolean>(false);

  // Selected patient & vitals form state
  const [selectedToken, setSelectedToken] = useState<string>("");
  const [spo2, setSpo2] = useState<string>("96");
  const [heartRate, setHeartRate] = useState<string>("86");
  const [systolicBp, setSystolicBp] = useState<string>("120");
  const [diastolicBp, setDiastolicBp] = useState<string>("78");
  const [respiratoryRate, setRespiratoryRate] = useState<string>("16");
  const [temperatureC, setTemperatureC] = useState<string>("37.0");
  const [avpu, setAvpu] = useState<string>("A");
  const [painScore, setPainScore] = useState<string>("3");
  const [complaintSeverity, setComplaintSeverity] = useState<string>("");
  const [resourceDemand, setResourceDemand] = useState<string>("");

  const [submittingVitals, setSubmittingVitals] = useState<boolean>(false);
  const [vitalsError, setVitalsError] = useState<string | null>(null);
  const [lastVitalsResult, setLastVitalsResult] =
    useState<VitalsUpdateResult | null>(null);

  const loadQueue = useCallback(async (advanceMins = 0) => {
    setLoadingQueue(true);
    setQueueError(null);
    try {
      const suffix =
        advanceMins > 0 ? `?advance_minutes=${encodeURIComponent(advanceMins)}` : "";
      const entries = await apiRequest<QueueEntry[]>(`/triage/queue${suffix}`);
      setQueue(entries);
      setSelectedToken((prev) => {
        if (prev && entries.some((e) => e.patient_token === prev)) {
          return prev;
        }
        return entries[0]?.patient_token ?? "";
      });
    } catch (err) {
      setQueueError(
        err instanceof ApiError ? err.detail : "Failed to load triage queue."
      );
    } finally {
      setLoadingQueue(false);
    }
  }, []);

  useEffect(() => {
    void loadQueue(0);
  }, [loadQueue]);

  async function handleApplyAging() {
    const mins = Number(advanceMinutes);
    if (!Number.isFinite(mins) || mins <= 0) {
      setQueueError("Enter a positive number of minutes to advance wait time.");
      return;
    }
    setAgingBusy(true);
    try {
      await loadQueue(mins);
    } finally {
      setAgingBusy(false);
    }
  }

  async function handleVitalsSubmit(e: FormEvent) {
    e.preventDefault();
    const token = selectedToken.trim().toUpperCase();
    if (!token) {
      setVitalsError("Select or enter a patient token first.");
      return;
    }

    setSubmittingVitals(true);
    setVitalsError(null);

    const body: Record<string, unknown> = {
      spo2: Number(spo2),
      heart_rate: Number(heartRate),
      systolic_bp: Number(systolicBp),
      diastolic_bp: Number(diastolicBp),
      respiratory_rate: Number(respiratoryRate),
      temperature_c: Number(temperatureC),
      consciousness_avpu: avpu,
      pain_score: Number(painScore),
    };
    if (complaintSeverity.trim() !== "") {
      body.chief_complaint_severity = Number(complaintSeverity);
    }
    if (resourceDemand.trim() !== "") {
      body.resource_demand_level = Number(resourceDemand);
    }

    try {
      const res = await apiRequest<VitalsUpdateResult>(
        `/triage/vitals/${encodeURIComponent(token)}`,
        {
          method: "POST",
          body: JSON.stringify(body),
        }
      );
      setLastVitalsResult(res);
      await loadQueue(0);
    } catch (err) {
      setVitalsError(
        err instanceof ApiError ? err.detail : "Failed to log vitals."
      );
    } finally {
      setSubmittingVitals(false);
    }
  }

  return (
    <RoleGuardShell
      allowedRoles={["TRIAGE_NURSE", "DOCTOR", "ADMIN"]}
      title="Triage Nurse Acuity & Vitals Station"
      subtitle="Log follow-up vitals, trigger wait-time aging ticks, and monitor live max-heap reprioritization."
    >
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left 2 columns: Live Queue + Aging Controls */}
        <section className="space-y-4 rounded border border-[#1e293b] bg-[#0f172a] p-5 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
                Max-Heap Queue
              </p>
              <h2 className="mt-1 text-base font-semibold text-[#f8fafc]">
                Active Triage Queue ({queue.length})
              </h2>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <input
                type="number"
                min={1}
                max={1440}
                step="1"
                value={advanceMinutes}
                onChange={(e) => setAdvanceMinutes(e.target.value)}
                className="w-20 rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                aria-label="Advance minutes"
              />
              <button
                type="button"
                onClick={handleApplyAging}
                disabled={agingBusy || loadingQueue}
                className="rounded border border-[#f59e0b]/50 bg-[#162033] px-3 py-1.5 font-medium text-[#f59e0b] hover:bg-[#1e293b] disabled:opacity-50"
              >
                {agingBusy ? "Aging..." : "+ Advance Wait (min)"}
              </button>
              <button
                type="button"
                onClick={() => void loadQueue(0)}
                disabled={loadingQueue}
                className="rounded border border-[#1e293b] bg-[#162033] px-3 py-1.5 font-medium text-[#f8fafc] hover:bg-[#1e293b] disabled:opacity-50"
              >
                {loadingQueue ? "Refreshing..." : "Refresh"}
              </button>
            </div>
          </div>

          {queueError && (
            <div className="rounded border border-[#ef4444]/40 bg-[#ef4444]/10 p-3 text-xs text-[#ef4444]">
              {queueError}
            </div>
          )}

          <div className="overflow-x-auto rounded border border-[#1e293b]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#1e293b] bg-[#162033] uppercase text-[#94a3b8]">
                <tr>
                  <th className="px-4 py-2.5">Rank</th>
                  <th className="px-4 py-2.5">Token</th>
                  <th className="px-4 py-2.5">Score</th>
                  <th className="px-4 py-2.5">Wait</th>
                  <th className="px-4 py-2.5">Demand</th>
                  <th className="px-4 py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1e293b]">
                {queue.length === 0 ? (
                  <tr>
                    <td
                      colSpan={6}
                      className="px-4 py-6 text-center text-[#94a3b8]"
                    >
                      No waiting patients in queue.
                    </td>
                  </tr>
                ) : (
                  queue.map((entry) => {
                    const isSelected = entry.patient_token === selectedToken;
                    return (
                      <tr
                        key={entry.patient_token}
                        onClick={() => setSelectedToken(entry.patient_token)}
                        className={`cursor-pointer transition-colors ${
                          isSelected
                            ? "bg-[#162033] ring-1 ring-inset ring-[#38bdf8]/50"
                            : "hover:bg-[#162033]/50"
                        }`}
                      >
                        <td className="px-4 py-2.5 font-mono">#{entry.rank}</td>
                        <td className="px-4 py-2.5 font-mono font-semibold text-[#38bdf8]">
                          {entry.patient_token}
                        </td>
                        <td className="px-4 py-2.5 font-mono font-semibold text-[#f8fafc]">
                          {entry.priority_score.toFixed(2)}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-[#94a3b8]">
                          {entry.wait_minutes.toFixed(1)}m
                        </td>
                        <td className="px-4 py-2.5 font-mono">
                          L{entry.resource_demand_level}
                        </td>
                        <td className="px-4 py-2.5 font-mono">
                          {entry.red_flag_override ? (
                            <span className="rounded bg-[#ef4444]/15 px-2 py-0.5 text-[11px] text-[#ef4444]">
                              RED FLAG
                            </span>
                          ) : (
                            <span className="text-[11px] text-[#94a3b8]">
                              Standard
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>

        {/* Right column: Log Vitals & Reprioritize */}
        <section className="rounded border border-[#1e293b] bg-[#0f172a] p-5 lg:col-span-1">
          <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
            Clinical Vitals
          </p>
          <h2 className="mt-1 text-base font-semibold text-[#f8fafc]">
            Update Vitals & Re-Score
          </h2>

          {vitalsError && (
            <div className="mt-3 rounded border border-[#ef4444]/40 bg-[#ef4444]/10 p-3 text-xs text-[#ef4444]">
              {vitalsError}
            </div>
          )}

          {lastVitalsResult && (
            <div className="mt-3 rounded border border-[#38bdf8]/40 bg-[#162033] p-3 text-xs">
              <div className="font-mono font-semibold text-[#f8fafc]">
                {lastVitalsResult.patient_token}:{" "}
                {lastVitalsResult.previous_priority.toFixed(2)} →{" "}
                <span className="text-[#38bdf8]">
                  {lastVitalsResult.new_priority.toFixed(2)}
                </span>
              </div>
              {lastVitalsResult.red_flag_override && (
                <p className="mt-1 font-mono text-[11px] text-[#ef4444]">
                  RED FLAG: {lastVitalsResult.red_flag_reasons.join(", ")}
                </p>
              )}
            </div>
          )}

          <form onSubmit={handleVitalsSubmit} className="mt-4 space-y-3 text-xs">
            <div>
              <label className="block text-[#94a3b8]">Patient Token</label>
              <input
                type="text"
                required
                value={selectedToken}
                onChange={(e) => setSelectedToken(e.target.value.toUpperCase())}
                placeholder="TRG-00001"
                className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-1.5 font-mono text-sm text-[#f8fafc]"
              />
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[#94a3b8]">SpO2 (%)</label>
                <input
                  type="number"
                  step="0.1"
                  min={0}
                  max={100}
                  required
                  value={spo2}
                  onChange={(e) => setSpo2(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Heart Rate (bpm)</label>
                <input
                  type="number"
                  min={0}
                  max={260}
                  required
                  value={heartRate}
                  onChange={(e) => setHeartRate(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Systolic BP</label>
                <input
                  type="number"
                  min={0}
                  max={300}
                  required
                  value={systolicBp}
                  onChange={(e) => setSystolicBp(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Diastolic BP</label>
                <input
                  type="number"
                  min={0}
                  max={220}
                  required
                  value={diastolicBp}
                  onChange={(e) => setDiastolicBp(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Resp Rate (/min)</label>
                <input
                  type="number"
                  min={0}
                  max={90}
                  required
                  value={respiratoryRate}
                  onChange={(e) => setRespiratoryRate(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Temp (°C)</label>
                <input
                  type="number"
                  step="0.1"
                  min={25}
                  max={45}
                  required
                  value={temperatureC}
                  onChange={(e) => setTemperatureC(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">AVPU</label>
                <select
                  value={avpu}
                  onChange={(e) => setAvpu(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                >
                  <option value="A">A - Alert</option>
                  <option value="V">V - Voice</option>
                  <option value="P">P - Pain</option>
                  <option value="U">U - Unresponsive</option>
                </select>
              </div>
              <div>
                <label className="block text-[#94a3b8]">Pain (0-10)</label>
                <input
                  type="number"
                  min={0}
                  max={10}
                  required
                  value={painScore}
                  onChange={(e) => setPainScore(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[#94a3b8]">Severity (opt 1-10)</label>
                <input
                  type="number"
                  min={1}
                  max={10}
                  value={complaintSeverity}
                  onChange={(e) => setComplaintSeverity(e.target.value)}
                  placeholder="Keep"
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Demand (opt 1-5)</label>
                <input
                  type="number"
                  min={1}
                  max={5}
                  value={resourceDemand}
                  onChange={(e) => setResourceDemand(e.target.value)}
                  placeholder="Keep"
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submittingVitals}
              className="w-full rounded bg-[#38bdf8] px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-[#090d16] hover:opacity-90 disabled:opacity-50"
            >
              {submittingVitals ? "Updating Vitals..." : "Log Vitals & Reprioritize"}
            </button>
          </form>
        </section>
      </div>
    </RoleGuardShell>
  );
}