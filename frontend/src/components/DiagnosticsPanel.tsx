import { RefreshCw } from 'lucide-react';
import type { DiagnosticsResponse } from '../types/simulation';

interface DiagnosticsPanelProps {
  data: DiagnosticsResponse | null;
  loading: boolean;
  error: string;
  onRefresh: () => void;
}

/**
 * Optional developer-only diagnostics panel. NEVER rendered in standard learner mode.
 * Clearly labels all fictional numerical states as nonclinical engineering parameters.
 */
export function DiagnosticsPanel({ data, loading, error, onRefresh }: DiagnosticsPanelProps) {
  return (
    <aside
      aria-label="Developer diagnostics"
      className="rounded-2xl border border-[#CBD5CF] bg-[#F5F7F5] p-4 space-y-4 text-xs text-[#2E3A35]"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold text-sm text-[#24302B]">
            Developer Diagnostics (Nonclinical)
          </h3>
          <p className="text-[11px] text-[#5A6761] mt-0.5">
            Simulated character parameters, latencies, acoustic cues, and cost estimates for demo/testing only.
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-[#C9D2CC] bg-white hover:bg-[#ECEFED] disabled:opacity-60 font-medium"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {error && <p className="text-[#8A3B2B]">{error}</p>}

      {data && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <div className="rounded-xl bg-white border border-[#DCE1DD] p-2.5">
              <div className="text-[10px] uppercase text-[#5A6761]">Trust (sim)</div>
              <div className="text-base font-semibold">{data.simulated_state.trust}/100</div>
            </div>
            <div className="rounded-xl bg-white border border-[#DCE1DD] p-2.5">
              <div className="text-[10px] uppercase text-[#5A6761]">Comfort (sim)</div>
              <div className="text-base font-semibold">{data.simulated_state.comfort}/100</div>
            </div>
            <div className="rounded-xl bg-white border border-[#DCE1DD] p-2.5">
              <div className="text-[10px] uppercase text-[#5A6761]">Reluctance (sim)</div>
              <div className="text-base font-semibold">{data.simulated_state.reluctance}/100</div>
            </div>
            <div className="rounded-xl bg-white border border-[#DCE1DD] p-2.5">
              <div className="text-[10px] uppercase text-[#5A6761]">Consent / Mood</div>
              <div className="text-xs font-semibold mt-1">
                {data.consent_status} · {data.simulated_state.mood}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="rounded-xl bg-white border border-[#DCE1DD] p-3 space-y-1">
              <p className="font-semibold text-[#24302B]">Latency & Estimated Cost</p>
              <p>Median turn: {data.usage.latency_summary.median_ms} ms</p>
              <p>p95 turn: {data.usage.latency_summary.p95_ms} ms</p>
              <p>Audio submitted: {data.usage.audio_seconds_submitted.toFixed(1)} s</p>
              <p>Synthesized chars: {data.usage.synthesized_characters}</p>
              <p>Estimated cost: ${data.usage.estimated_cost_usd.toFixed(5)} USD</p>
            </div>
            <div className="rounded-xl bg-white border border-[#DCE1DD] p-3 space-y-1">
              <p className="font-semibold text-[#24302B]">Working Memory</p>
              <p>
                Commitments:{' '}
                {data.working_memory.student_commitments.length
                  ? data.working_memory.student_commitments.join('; ')
                  : 'None'}
              </p>
              <p>
                Resolved:{' '}
                {data.working_memory.resolved_concerns.length
                  ? data.working_memory.resolved_concerns.join(', ')
                  : 'None'}
              </p>
              <p>
                Unresolved:{' '}
                {data.working_memory.unresolved_concerns.length
                  ? data.working_memory.unresolved_concerns.join(', ')
                  : 'None'}
              </p>
            </div>
          </div>

          {data.events.length > 0 && (
            <div className="space-y-2">
              <p className="font-semibold text-[#24302B]">Recent Turn Events</p>
              <div className="max-h-56 overflow-y-auto space-y-2">
                {data.events.map((ev) => (
                  <div
                    key={ev.turn_index}
                    className="rounded-xl bg-white border border-[#DCE1DD] p-3 space-y-1"
                  >
                    <p className="font-medium">
                      Turn {ev.turn_index}: {ev.consent_before} → {ev.consent_after} (action:{' '}
                      {ev.chosen_action ?? 'none'})
                      {ev.fallback_used ? ` [fallback: ${ev.fallback_reason}]` : ''}
                    </p>
                    <p className="text-[#5A6761]">
                      Acoustic quality: {String(ev.acoustic_summary.audio_quality ?? 'n/a')} · WPM:{' '}
                      {String(ev.acoustic_summary.speech_rate_wpm_voiced ?? 'n/a')} · RMS dB:{' '}
                      {String(ev.acoustic_summary.rms_db ?? 'n/a')}
                    </p>
                    <p className="text-[#5A6761]">
                      SpeechBrain:{' '}
                      {ev.vocal_expression.available
                        ? `${ev.vocal_expression.top_label} (${JSON.stringify(ev.vocal_expression.scores)})`
                        : `degraded mode (${ev.vocal_expression.reason ?? 'unavailable'})`}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </aside>
  );
}
