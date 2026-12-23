import { HeartHandshake, Volume2 } from 'lucide-react';
import { Header } from '../components/Header';
import type { AudioPayload } from '../types/simulation';

interface SafetyPausePageProps {
  message: string;
  audio: AudioPayload | null;
  onReplayAudio: () => void;
  onExit: () => void;
}

/**
 * Calm, non-alarming Safety Pause screen directing the learner to their trainer.
 * Never claims to have contacted a trainer or diagnosed distress.
 */
export function SafetyPausePage({
  message,
  audio,
  onReplayAudio,
  onExit,
}: SafetyPausePageProps) {
  return (
    <div className="min-h-screen flex flex-col bg-[#F5F8FA]">
      <Header subtitle="Simulation paused" />

      <main className="flex-1 flex items-center justify-center px-5 py-12">
        <section
          role="region"
          aria-label="Simulation paused for support"
          className="w-full max-w-xl rounded-3xl border border-[#CEDBE4] bg-white p-8 sm:p-10 text-center space-y-6 shadow-sm"
        >
          <div className="w-14 h-14 mx-auto rounded-full bg-[#E7EFF4] text-[#527085] flex items-center justify-center">
            <HeartHandshake className="w-7 h-7" aria-hidden="true" />
          </div>

          <div className="space-y-3">
            <h1 className="font-serif text-2xl sm:text-3xl font-semibold text-[#24302B]">
              Simulation Paused
            </h1>
            <p className="text-base leading-relaxed text-[#384A57]">
              {message ||
                "The simulation has been paused. It's okay to take a break. Please speak with your trainer for support before continuing."}
            </p>
            <p className="text-xs text-[#5A6761] leading-relaxed">
              Margaret&rsquo;s role-play has stopped and any pending responses have been cancelled.
              No penalty is applied for pausing or asking for a break. This tool has not contacted
              your trainer automatically—please reach out to them directly before resuming practice.
            </p>
          </div>

          {audio?.available && (
            <div>
              <button
                type="button"
                onClick={onReplayAudio}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-[#527085] hover:text-[#3B5466] cursor-pointer"
              >
                <Volume2 className="w-4 h-4" aria-hidden="true" />
                Play support message
              </button>
            </div>
          )}

          <div className="pt-2">
            <button
              type="button"
              onClick={onExit}
              className="rounded-full bg-[#527085] hover:bg-[#3F596B] text-white px-7 py-3 text-sm font-medium transition-colors cursor-pointer"
            >
              Exit Simulation
            </button>
          </div>
        </section>
      </main>
    </div>
  );
}
