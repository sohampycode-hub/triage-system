export type StaffRole = "ADMIN" | "DOCTOR" | "TRIAGE_NURSE" | "RECEPTION";

export interface AuthUser {
  id: string;
  email: string;
  full_name?: string;
  role: StaffRole;
  is_active: boolean;
  mfa_enabled?: boolean;
}

export interface QueueEntry {
  rank: number;
  patient_token: string;
  priority_score: number;
  red_flag_override: boolean;
  arrival_sequence: number;
  age_years: number | null;
  wait_minutes: number;
  resource_demand_level: number;
  red_flag_reasons: string[];
}

export interface TriageAnalytics {
  active_queue_count: number;
  red_flag_queue_count: number;
  average_priority_score: number;
  average_wait_minutes: number;
  max_wait_minutes: number;
  workflow_status_counts: Record<string, number>;
  doctors_total: number;
  doctors_available: number;
  bays_operational: number;
  bays_occupied: number;
  aging_loop_running: boolean;
}

export interface DoctorRecord {
  id: string;
  doctor_code: string;
  display_name: string;
  specialty: string;
  is_available: boolean;
  updated_at: string;
}

export interface BayRecord {
  id: string;
  bay_code: string;
  bay_type: string;
  capacity_tier: number;
  is_occupied: boolean;
  is_operational: boolean;
  updated_at: string;
}

export interface TimelineEventItem {
  event_id: string;
  timestamp: string;
  patient_token: string;
  action_type: string;
  actor_id: string | null;
  summary: string;
  before_state: Record<string, unknown>;
  after_state: Record<string, unknown>;
  undone: boolean;
}

export interface WeatherTelemetry {
  latitude: number;
  longitude: number;
  temperature_c: number;
  wind_speed_kmh: number;
  precipitation_mm: number;
  weather_code: number;
  environmental_risk_score: number;
}

export interface TransitTelemetry {
  origin_lat: number;
  origin_lon: number;
  dest_lat: number;
  dest_lon: number;
  distance_km: number;
  transit_eta_minutes: number;
  route_summary: string;
}