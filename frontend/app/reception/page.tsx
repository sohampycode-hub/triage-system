"use client";

import { FormEvent, useState } from "react";
import { RoleGuardShell } from "@/components/RoleGuardShell";
import { ApiError, apiRequest } from "@/lib/api";
import type { TransitTelemetry, WeatherTelemetry } from "@/lib/types";

interface IntakeResult {
  patient_token: string;
  status: string;
  priority_score: number;
  base_score: number;
  aging_bonus: number;
  red_flag_override: boolean;
  red_flag_reasons: string[];
}

export default function ReceptionPage() {
  // Live external telemetry inputs & state
  const [lat, setLat] = useState<string>("22.9751");
  const [lon, setLon] = useState<string>("88.4345");
  const [destLat, setDestLat] = useState<string>("22.5726");
  const [destLon, setDestLon] = useState<string>("88.3639");

  const [weather, setWeather] = useState<WeatherTelemetry | null>(null);
  const [transit, setTransit] = useState<TransitTelemetry | null>(null);
  const [telemetryLoading, setTelemetryLoading] = useState<boolean>(false);
  const [telemetryError, setTelemetryError] = useState<string | null>(null);

  // Patient intake form state
  const [fullName, setFullName] = useState<string>("");
  const [phone, setPhone] = useState<string>("");
  const [ageYears, setAgeYears] = useState<string>("45");
  const [sex, setSex] = useState<string>("M");
  const [chiefComplaint, setChiefComplaint] = useState<string>("");
  const [complaintSeverity, setComplaintSeverity] = useState<string>("5");
  const [conditionsRaw, setConditionsRaw] = useState<string>("");

  const [spo2, setSpo2] = useState<string>("97");
  const [heartRate, setHeartRate] = useState<string>("82");
  const [systolicBp, setSystolicBp] = useState<string>("122");
  const [diastolicBp, setDiastolicBp] = useState<string>("78");
  const [respiratoryRate, setRespiratoryRate] = useState<string>("16");
  const [temperatureC, setTemperatureC] = useState<string>("36.9");
  const [avpu, setAvpu] = useState<string>("A");
  const [painScore, setPainScore] = useState<string>("3");
  const [resourceDemand, setResourceDemand] = useState<string>("2");
  const [envRiskScore, setEnvRiskScore] = useState<string>("0");
  const [transitEtaMin, setTransitEtaMin] = useState<string>("0");

  const [submitting, setSubmitting] = useState<boolean>(false);
  const [intakeError, setIntakeError] = useState<string | null>(null);
  const [lastCreated, setLastCreated] = useState<IntakeResult | null>(null);

  async function handleFetchLiveTelemetry() {
    setTelemetryLoading(true);
    setTelemetryError(null);
    try {
      const wQuery = `/external/weather?lat=${encodeURIComponent(
        lat
      )}&lon=${encodeURIComponent(lon)}`;
      const tQuery = `/external/transit-eta?origin_lat=${encodeURIComponent(
        lat
      )}&origin_lon=${encodeURIComponent(lon)}&dest_lat=${encodeURIComponent(
        destLat
      )}&dest_lon=${encodeURIComponent(destLon)}`;

      const [wData, tData] = await Promise.all([
        apiRequest<WeatherTelemetry>(wQuery),
        apiRequest<TransitTelemetry>(tQuery),
      ]);

      setWeather(wData);
      setTransit(tData);
      setEnvRiskScore(String(wData.environmental_risk_score));
      setTransitEtaMin(String(tData.transit_eta_minutes));
    } catch (err) {
      setTelemetryError(
        err instanceof ApiError
          ? err.detail
          : "Unable to fetch live weather or routing telemetry."
      );
    } finally {
      setTelemetryLoading(false);
    }
  }

  async function handleIntakeSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setIntakeError(null);

    const conditions = conditionsRaw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    try {
      const created = await apiRequest<IntakeResult>("/triage/intake", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName.trim(),
          phone: phone.trim() ? phone.trim() : null,
          age_years: Number(ageYears),
          sex,
          chief_complaint: chiefComplaint.trim(),
          chief_complaint_severity: Number(complaintSeverity),
          existing_conditions: conditions,
          spo2: Number(spo2),
          heart_rate: Number(heartRate),
          systolic_bp: Number(systolicBp),
          diastolic_bp: Number(diastolicBp),
          respiratory_rate: Number(respiratoryRate),
          temperature_c: Number(temperatureC),
          consciousness_avpu: avpu,
          pain_score: Number(painScore),
          resource_demand_level: Number(resourceDemand),
          environmental_risk_score: Number(envRiskScore),
          transit_eta_minutes: Number(transitEtaMin),
        }),
      });
      setLastCreated(created);
      setFullName("");
      setPhone("");
      setChiefComplaint("");
      setConditionsRaw("");
    } catch (err) {
      setIntakeError(
        err instanceof ApiError ? err.detail : "Failed to submit patient intake."
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <RoleGuardShell
      allowedRoles={["RECEPTION", "TRIAGE_NURSE", "ADMIN"]}
      title="Reception & Emergency Intake Desk"
      subtitle="Register arriving patients with encrypted PII and attach live Open-Meteo & OSRM telemetry."
    >
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left column: Live Open-Meteo & OSRM panel */}
        <section className="space-y-4 rounded border border-[#1e293b] bg-[#0f172a] p-5 lg:col-span-1">
          <div>
            <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
              Live Telemetry
            </p>
            <h2 className="mt-1 text-base font-semibold text-[#f8fafc]">
              Open-Meteo & OSRM Lookup
            </h2>
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <div>
              <label className="block text-[#94a3b8]">Origin Lat</label>
              <input
                type="number"
                step="any"
                value={lat}
                onChange={(e) => setLat(e.target.value)}
                className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
              />
            </div>
            <div>
              <label className="block text-[#94a3b8]">Origin Lon</label>
              <input
                type="number"
                step="any"
                value={lon}
                onChange={(e) => setLon(e.target.value)}
                className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
              />
            </div>
            <div>
              <label className="block text-[#94a3b8]">Hospital Lat</label>
              <input
                type="number"
                step="any"
                value={destLat}
                onChange={(e) => setDestLat(e.target.value)}
                className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
              />
            </div>
            <div>
              <label className="block text-[#94a3b8]">Hospital Lon</label>
              <input
                type="number"
                step="any"
                value={destLon}
                onChange={(e) => setDestLon(e.target.value)}
                className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
              />
            </div>
          </div>

          <button
            type="button"
            onClick={handleFetchLiveTelemetry}
            disabled={telemetryLoading}
            className="w-full rounded border border-[#38bdf8]/50 bg-[#162033] px-3.5 py-2 text-xs font-semibold uppercase tracking-wider text-[#38bdf8] hover:bg-[#1e293b] disabled:opacity-50"
          >
            {telemetryLoading ? "Fetching Live Data..." : "Fetch Live Telemetry"}
          </button>

          {telemetryError && (
            <div className="rounded border border-[#ef4444]/40 bg-[#ef4444]/10 p-3 text-xs text-[#ef4444]">
              {telemetryError}
            </div>
          )}

          {weather && (
            <div className="rounded border border-[#1e293b] bg-[#090d16] p-3.5 text-xs">
              <div className="font-mono uppercase text-[#94a3b8]">
                Open-Meteo Weather
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2 font-mono text-[#f8fafc]">
                <div>Temp: {weather.temperature_c} °C</div>
                <div>Wind: {weather.wind_speed_kmh} km/h</div>
                <div>Rain: {weather.precipitation_mm} mm</div>
                <div className="text-[#38bdf8]">
                  Risk: {weather.environmental_risk_score}
                </div>
              </div>
            </div>
          )}

          {transit && (
            <div className="rounded border border-[#1e293b] bg-[#090d16] p-3.5 text-xs">
              <div className="font-mono uppercase text-[#94a3b8]">
                OSRM Transit Route
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2 font-mono text-[#f8fafc]">
                <div>Dist: {transit.distance_km} km</div>
                <div className="text-[#38bdf8]">
                  ETA: {transit.transit_eta_minutes} min
                </div>
              </div>
            </div>
          )}
        </section>

        {/* Right 2 columns: Patient intake form */}
        <section className="rounded border border-[#1e293b] bg-[#0f172a] p-5 lg:col-span-2">
          <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
            Encrypted Intake
          </p>
          <h2 className="mt-1 text-base font-semibold text-[#f8fafc]">
            New Patient Triage Registration
          </h2>

          {intakeError && (
            <div className="mt-4 rounded border border-[#ef4444]/40 bg-[#ef4444]/10 px-3.5 py-2.5 text-xs text-[#ef4444]">
              {intakeError}
            </div>
          )}

          {lastCreated && (
            <div className="mt-4 rounded border border-[#10b981]/40 bg-[#10b981]/10 p-4 text-xs text-[#f8fafc]">
              <div className="flex flex-wrap items-center justify-between gap-2 font-mono">
                <span className="font-semibold text-[#10b981]">
                  REGISTERED: {lastCreated.patient_token}
                </span>
                <span>PRIORITY: {lastCreated.priority_score.toFixed(2)}</span>
                <span>
                  {lastCreated.red_flag_override ? "RED FLAG OVERRIDE" : "STANDARD"}
                </span>
              </div>
              {lastCreated.red_flag_reasons.length > 0 && (
                <p className="mt-1.5 text-[#fca5a5]">
                  Flags: {lastCreated.red_flag_reasons.join(", ")}
                </p>
              )}
            </div>
          )}

          <form onSubmit={handleIntakeSubmit} className="mt-5 space-y-4 text-xs">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-[#94a3b8]">Full Name (Encrypted)</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 text-sm text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Phone (Encrypted)</label>
                <input
                  type="text"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 text-sm text-[#f8fafc]"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="block text-[#94a3b8]">Age (Years)</label>
                <input
                  type="number"
                  min={0}
                  max={125}
                  required
                  value={ageYears}
                  onChange={(e) => setAgeYears(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 font-mono text-sm text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Sex</label>
                <select
                  value={sex}
                  onChange={(e) => setSex(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 text-sm text-[#f8fafc]"
                >
                  <option value="M">M</option>
                  <option value="F">F</option>
                  <option value="OTHER">OTHER</option>
                </select>
              </div>
              <div>
                <label className="block text-[#94a3b8]">Complaint Severity (1-10)</label>
                <input
                  type="number"
                  min={1}
                  max={10}
                  required
                  value={complaintSeverity}
                  onChange={(e) => setComplaintSeverity(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 font-mono text-sm text-[#f8fafc]"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-[#94a3b8]">Chief Complaint</label>
                <input
                  type="text"
                  required
                  value={chiefComplaint}
                  onChange={(e) => setChiefComplaint(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 text-sm text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">
                  Existing Conditions (comma-separated)
                </label>
                <input
                  type="text"
                  value={conditionsRaw}
                  onChange={(e) => setConditionsRaw(e.target.value)}
                  placeholder="Diabetes, Hypertension"
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-3 py-2 text-sm text-[#f8fafc]"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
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
                <label className="block text-[#94a3b8]">Pain Score (0-10)</label>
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

            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="block text-[#94a3b8]">Resource Demand (1-5)</label>
                <input
                  type="number"
                  min={1}
                  max={5}
                  required
                  value={resourceDemand}
                  onChange={(e) => setResourceDemand(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Env Risk Score</label>
                <input
                  type="number"
                  step="0.01"
                  min={0}
                  max={100}
                  value={envRiskScore}
                  onChange={(e) => setEnvRiskScore(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
              <div>
                <label className="block text-[#94a3b8]">Transit ETA (min)</label>
                <input
                  type="number"
                  step="0.01"
                  min={0}
                  max={600}
                  value={transitEtaMin}
                  onChange={(e) => setTransitEtaMin(e.target.value)}
                  className="mt-1 w-full rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 font-mono text-[#f8fafc]"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="rounded bg-[#38bdf8] px-5 py-2.5 text-xs font-semibold uppercase tracking-wider text-[#090d16] hover:opacity-90 disabled:opacity-50"
            >
              {submitting ? "Submitting Intake..." : "Submit Patient Intake"}
            </button>
          </form>
        </section>
      </div>
    </RoleGuardShell>
  );
}