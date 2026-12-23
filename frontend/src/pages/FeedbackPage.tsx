import { Clock, RotateCcw, Sparkles } from 'lucide-react';
import { CompetencyCard } from '../components/CompetencyCard';
import { Header } from '../components/Header';
import type { SessionFeedback } from '../types/simulation';

interface FeedbackPageProps {
  feedback: SessionFeedback | null;
  fallbackMessage: string;
  onStartNew: () => void;
}

function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  return mins > 0 ? `${mins}m ${rem}s` : `${rem}s`;
}

export function FeedbackPage({ feedback, fallbackMessage, onStartNew }: FeedbackPageProps) {
  return (
    <div className="min-h-screen flex flex-col bg-[#FAF8F4]">
      <Header subtitle="Formative Session Feedback" />

      <main className="flex-1 mx-auto w-full max-w-5xl px-5 py-10 space-y-8">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
          <div className="space-y-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#E6EFE9] text-[#355240] border border-[#C6D8CC] px-3 py-1 text-xs font-medium">
              <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
              Session Complete
            </span>
            <h1 className="font-serif text-3xl font-semibold text-[#24302B]">
              Communication Feedback
            </h1>
            {feedback && (
              <p className="text-sm text-[#4A5852]">{feedback.session_outcome}</p>
            )}
          </div>

          {feedback && (
            <div className="inline-flex items-center gap-2 rounded-full border border-[#E0DAD0] bg-white px-4 py-2 text-xs text-[#4A5852] shrink-0">
              <Clock className="w-3.5 h-3.5 text-[#5A7665]" aria-hidden="true" />
              <span>
                {formatDuration(feedback.duration_seconds)} · {feedback.total_student_turns} student turns
              </span>
            </div>
          )}
        </div>

        {!feedback ? (
          <section className="rounded-2xl border border-[#E0DAD0] bg-white p-6 space-y-3">
            <p className="text-sm text-[#38443F]">
              {fallbackMessage || 'This session has ended without graded feedback.'}
            </p>
          </section>
        ) : (
          <>
            <section className="grid md:grid-cols-3 gap-5">
              <CompetencyCard competency={feedback.communication} />
              <CompetencyCard competency={feedback.consent} />
              <CompetencyCard competency={feedback.dignity} />
            </section>

            <section className="grid md:grid-cols-2 gap-5">
              <div className="rounded-2xl border border-[#C6D8CC] bg-[#EDF4EF] p-5 space-y-2">
                <h2 className="font-serif text-lg font-semibold text-[#294534]">What went well</h2>
                <p className="text-sm leading-relaxed text-[#2F4739]">{feedback.what_went_well}</p>
              </div>
              <div className="rounded-2xl border border-[#CBD9E3] bg-[#EEF3F7] p-5 space-y-2">
                <h2 className="font-serif text-lg font-semibold text-[#2A4354]">One key improvement</h2>
                <p className="text-sm leading-relaxed text-[#2F4655]">{feedback.key_improvement}</p>
              </div>
            </section>

            <section className="rounded-2xl border border-[#E0DAD0] bg-white p-6 space-y-2">
              <h2 className="font-serif text-lg font-semibold text-[#24302B]">
                Example phrase to try
              </h2>
              <blockquote className="font-serif italic text-base text-[#2D3C36] border-l-2 border-[#5A7665] pl-4 py-1">
                &ldquo;{feedback.better_example_phrase}&rdquo;
              </blockquote>
            </section>

            <div className="rounded-xl bg-[#F1EDE5] border border-[#E0DAD0] px-4 py-3 text-xs text-[#4F5B55] space-y-1">
              <p>{feedback.disclaimer}</p>
              {feedback.evidence_verification_notes.length > 0 && (
                <p className="text-[#6B5A45]">
                  Note: {feedback.evidence_verification_notes.join(' ')}
                </p>
              )}
            </div>
          </>
        )}

        <div className="pt-2">
          <button
            type="button"
            onClick={onStartNew}
            className="inline-flex items-center gap-2 rounded-full bg-[#5A7665] hover:bg-[#435B4D] text-white px-7 py-3 text-sm font-medium shadow-sm transition-colors cursor-pointer"
          >
            <RotateCcw className="w-4 h-4" aria-hidden="true" />
            Start New Session
          </button>
        </div>
      </main>
    </div>
  );
}
