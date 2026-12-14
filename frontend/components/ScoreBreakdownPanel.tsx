"use client";

interface ScoreHistoryEntry {
  id: string;
  priority_score: number;
  base_score: number;
  aging_bonus: number;
  red_flag_override: boolean;
  red_flag_reasons: string[];
  factor_breakdown: Record<string, number>;
  calculated_at: string;
}

interface ScoreBreakdownPanelProps {
  latestScore: ScoreHistoryEntry | undefined;
}

export function ScoreBreakdownPanel({ latestScore }: ScoreBreakdownPanelProps) {
  if (!latestScore) {
    return (
      <div className="rounded border border-[#1e293b] bg-[#162033] p-4 text-xs text-[#94a3b8]">
        No triage score breakdown recorded yet for this patient.
      </div>
    );
  }

  const factors = Object.entries(latestScore.factor_breakdown || {});

  return (
    <div className="rounded border border-[#1e293b] bg-[#162033] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1e293b] pb-3">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-wider text-[#38bdf8]">
            Explainable 14-Factor Scoring
          </p>
          <p className="mt-0.5 text-xs text-[#94a3b8]">
            Priority:{" "}
            <span className="font-mono font-semibold text-[#f8fafc]">
              {latestScore.priority_score}
            </span>{" "}
            (Base:{" "}
            <span className="font-mono text-[#f8fafc]">{latestScore.base_score}</span> + Aging:{" "}
            <span className="font-mono text-[#f8fafc]">{latestScore.aging_bonus}</span>)
          </p>
        </div>
        {latestScore.red_flag_override ? (
          <span className="rounded bg-[#ef4444]/15 px-2.5 py-1 font-mono text-[11px] font-semibold text-[#ef4444]">
            RED FLAG OVERRIDE
          </span>
        ) : (
          <span className="rounded bg-[#1e293b] px-2.5 py-1 font-mono text-[11px] text-[#94a3b8]">
            STANDARD ACUITY
          </span>
        )}
      </div>

      {latestScore.red_flag_reasons.length > 0 && (
        <div className="mt-3 rounded border border-[#ef4444]/30 bg-[#ef4444]/10 p-3">
          <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#ef4444]">
            Triggered Red Flags
          </p>
          <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-[#f8fafc]">
            {latestScore.red_flag_reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-3">
        <p className="font-mono text-[11px] uppercase tracking-wider text-[#94a3b8]">
          Factor Contributions ({factors.length})
        </p>
        {factors.length === 0 ? (
          <p className="mt-1.5 text-xs text-[#94a3b8]">No individual factor weights returned.</p>
        ) : (
          <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
            {factors.map(([key, value]) => (
              <div
                key={key}
                className="flex items-center justify-between rounded border border-[#1e293b] bg-[#090d16] px-2.5 py-1.5 text-xs"
              >
                <span className="truncate pr-2 text-[#94a3b8]" title={key}>
                  {key.replaceAll("_", " ")}
                </span>
                <span className="font-mono font-medium text-[#f8fafc]">
                  {typeof value === "number" ? value.toFixed(2) : String(value)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}