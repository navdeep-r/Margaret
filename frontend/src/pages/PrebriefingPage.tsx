import { AlertTriangle, CheckCircle2, Mic, ShieldCheck, Sparkles, Volume2 } from 'lucide-react';
import { Header } from '../components/Header';
import type { HealthResponse } from '../types/simulation';

interface PrebriefingPageProps {
  health: HealthResponse | null;
  healthError: string;
  starting: boolean;
  startError: string;
  onStart: () => void;
}

export function PrebriefingPage({
  health,
  healthError,
  starting,
  startError,
  onStart,
}: PrebriefingPageProps) {
  const groqReady = Boolean(health?.providers?.stt?.configured && health?.providers?.dialogue?.configured);
  const ttsReady = Boolean(health?.providers?.tts?.configured);

  return (
    <div className="min-h-screen flex flex-col bg-[#FAF8F4]">
      <Header />

      <main className="flex-1 mx-auto w-full max-w-3xl px-5 py-10 sm:py-14 space-y-8">
        <div className="space-y-3">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#E6EFE9] text-[#3B5947] border border-[#C6D8CC] px-3 py-1 text-xs font-medium">
            <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
            Voice-Based Care Communication Practice
          </span>
          <h1 className="font-serif text-3xl sm:text-4xl font-semibold text-[#24302B] tracking-tight">
            Meet Margaret
          </h1>
          <p className="text-base text-[#4A5852] leading-relaxed max-w-2xl">
            It is morning at a fictional residential care home. Margaret (82) has mild memory loss
            and is sitting quietly in her room. She feels reluctant about having a shower right now.
            Have a calm, respectful spoken conversation with her.
          </p>
        </div>

        <section className="rounded-2xl border border-[#E0DAD0] bg-white p-6 space-y-4 shadow-[0_1px_2px_rgba(36,48,43,0.04)]">
          <h2 className="font-serif text-xl font-semibold text-[#24302B]">Learning objectives</h2>
          <ul className="space-y-2.5 text-sm text-[#38443F]">
            {[
              'Listen patiently and acknowledge Margaret’s concerns without rushing or commanding.',
              'Ask permission, offer genuine choices, and respect her right to decline or defer.',
              'Protect her dignity, privacy, and adult autonomy throughout the conversation.',
              'Success does NOT mean persuading Margaret to shower—respecting a refusal can be an excellent outcome.',
            ].map((item, idx) => (
              <li key={idx} className="flex items-start gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-[#5A7665] mt-0.5 shrink-0" aria-hidden="true" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="grid sm:grid-cols-2 gap-4">
          <div className="rounded-2xl border border-[#E0DAD0] bg-[#F5F2EB] p-5 space-y-2">
            <div className="flex items-center gap-2 text-[#24302B] font-medium text-sm">
              <ShieldCheck className="w-4 h-4 text-[#5A7665]" aria-hidden="true" />
              AI &amp; Privacy Notice
            </div>
            <p className="text-xs leading-relaxed text-[#4A5852]">
              Margaret is an AI-generated fictional character using no real student or resident data.
              Your microphone audio is processed transiently to transcribe and analyze your turn and
              is not saved to permanent storage. You can delete your session data at any time.
            </p>
          </div>
          <div className="rounded-2xl border border-[#E0DAD0] bg-[#EEF3F6] p-5 space-y-2">
            <div className="flex items-center gap-2 text-[#24302B] font-medium text-sm">
              <Mic className="w-4 h-4 text-[#527085]" aria-hidden="true" />
              Safe Practice &amp; Voice Setup
            </div>
            <p className="text-xs leading-relaxed text-[#3E4F5B]">
              You may pause, stop, or ask for a break at any point during the conversation—there is
              no penalty for pausing. Use headphones if available so Margaret&rsquo;s voice is not
              captured by your microphone.
            </p>
          </div>
        </section>

        {(healthError || (health && (!groqReady || !ttsReady))) && (
          <div
            role="status"
            className="rounded-2xl border border-[#DFC9B5] bg-[#FCF6EF] p-4 text-sm text-[#6B4326] flex items-start gap-3"
          >
            <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
            <div className="space-y-1">
              {healthError ? (
                <p>Cannot reach backend API: {healthError}</p>
              ) : (
                <>
                  {!groqReady && (
                    <p>
                      <strong>Groq API key not configured:</strong> Add <code>GROQ_API_KEY</code> to{' '}
                      <code>.env</code> for live speech-to-text, behaviour analysis, and Margaret&rsquo;s replies.
                    </p>
                  )}
                  {!ttsReady && (
                    <p>
                      <strong>Voice synthesis not configured:</strong> Text captions remain active,
                      or configure Cartesia / Groq Orpheus in <code>.env</code> for audible voice playback.
                    </p>
                  )}
                </>
              )}
            </div>
          </div>
        )}

        {startError && (
          <div
            role="alert"
            className="rounded-xl border border-[#DFB9B0] bg-[#FBEEEC] px-4 py-3 text-sm text-[#7A3022]"
          >
            {startError}
          </div>
        )}

        <div className="flex flex-col sm:flex-row sm:items-center gap-4 pt-2">
          <button
            type="button"
            onClick={onStart}
            disabled={starting}
            className="inline-flex items-center justify-center gap-2 rounded-full bg-[#5A7665] hover:bg-[#435B4D] disabled:opacity-60 text-white px-7 py-3.5 text-sm font-medium shadow-sm transition-colors cursor-pointer"
          >
            <Volume2 className="w-4 h-4" aria-hidden="true" />
            {starting ? 'Starting simulation…' : 'Start Simulation'}
          </button>
          <p className="text-xs text-[#5A6761]">
            You will be asked for microphone permission when you start speaking.
          </p>
        </div>
      </main>
    </div>
  );
}
