import type { InteractionStatus } from '../types/simulation';

interface VoiceWaveformProps {
  status: InteractionStatus;
  level: number; // 0..1 live microphone amplitude
}

const BAR_WEIGHTS = [0.45, 0.72, 1.0, 0.85, 0.6, 0.92, 0.55, 0.78, 0.42];

export function VoiceWaveform({ status, level }: VoiceWaveformProps) {
  const isRecording = status === 'recording';
  const isSpeaking = status === 'speaking';
  const isProcessing = status === 'processing';

  const colorClass = isRecording
    ? 'bg-[#527085]'
    : isSpeaking
    ? 'bg-[#5A7665]'
    : isProcessing
    ? 'bg-[#9E978B]'
    : 'bg-[#CFC8BC]';

  return (
    <div
      className="flex items-center justify-center gap-1.5 h-10"
      aria-hidden="true"
    >
      {BAR_WEIGHTS.map((weight, idx) => {
        let heightPct = 20;
        if (isRecording) {
          heightPct = Math.max(18, Math.min(100, Math.round(18 + level * 95 * weight)));
        } else if (isSpeaking) {
          heightPct = Math.round(28 + weight * 58);
        } else if (isProcessing) {
          heightPct = 32;
        }
        return (
          <span
            key={idx}
            className={`w-1.5 rounded-full transition-all duration-150 ${colorClass} ${
              isSpeaking || isProcessing ? 'animate-pulse' : ''
            }`}
            style={{
              height: `${heightPct}%`,
              animationDelay: `${idx * 90}ms`,
            }}
          />
        );
      })}
    </div>
  );
}
