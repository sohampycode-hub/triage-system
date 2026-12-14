"use client";

export interface ActivityTickerEvent {
  id: string;
  eventType: string;
  summary: string;
  timestamp: string;
}

interface ClinicalActivityTickerProps {
  events: ActivityTickerEvent[];
  onClear?: () => void;
}

export function ClinicalActivityTicker({
  events,
  onClear,
}: ClinicalActivityTickerProps) {
  return (
    <section
      aria-label="Clinical Activity Ticker"
      className="rounded border border-[#1e293b] bg-[#0f172a] p-5"
    >
      <div className="flex items-center justify-between gap-2 border-b border-[#1e293b] pb-3">
        <div>
          <p className="font-mono text-xs uppercase tracking-wider text-[#38bdf8]">
            Live Telemetry Stream
          </p>
          <h2 className="mt-0.5 text-base font-semibold text-[#f8fafc]">
            Clinical Activity Ticker ({events.length})
          </h2>
        </div>

        {onClear && events.length > 0 && (
          <button
            type="button"
            onClick={onClear}
            className="rounded border border-[#1e293b] bg-[#162033] px-2.5 py-1 text-xs text-[#94a3b8] hover:text-[#f8fafc]"
          >
            Clear Log
          </button>
        )}
      </div>

      <div className="mt-3 max-h-64 divide-y divide-[#1e293b] overflow-y-auto rounded border border-[#1e293b] bg-[#090d16]">
        {events.length === 0 ? (
          <p className="p-4 text-xs text-[#94a3b8]">
            Waiting for live WebSocket triage or operations events...
          </p>
        ) : (
          events.map((ev) => (
            <div
              key={ev.id}
              className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 text-xs"
            >
              <div className="min-w-0 flex-1">
                <span className="rounded bg-[#162033] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#38bdf8]">
                  {ev.eventType}
                </span>
                <span className="ml-2.5 text-[#f8fafc]">{ev.summary}</span>
              </div>
              <span className="shrink-0 font-mono text-[11px] text-[#94a3b8]">
                {ev.timestamp}
              </span>
            </div>
          ))
        )}
      </div>
    </section>
  );
}