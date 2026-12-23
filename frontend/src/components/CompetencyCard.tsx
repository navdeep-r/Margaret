import { AlertCircle, CheckCircle2, Info, MinusCircle } from 'lucide-react';
import type { CompetencyFeedback } from '../types/simulation';

interface CompetencyCardProps {
  competency: CompetencyFeedback;
}

const RATING_STYLES: Record<string, { bg: string; text: string; border: string; icon: typeof CheckCircle2 }> = {
  Excellent: {
    bg: 'bg-[#E6EFE9]',
    text: 'text-[#2D4F3B]',
    border: 'border-[#B8D0C0]',
    icon: CheckCircle2,
  },
  Good: {
    bg: 'bg-[#E7EFF4]',
    text: 'text-[#2F5066]',
    border: 'border-[#BDD0DC]',
    icon: Info,
  },
  'Needs improvement': {
    bg: 'bg-[#F7ECE6]',
    text: 'text-[#6E3E2A]',
    border: 'border-[#E2C2B2]',
    icon: AlertCircle,
  },
  'Not demonstrated': {
    bg: 'bg-[#F1EDE5]',
    text: 'text-[#4F5753]',
    border: 'border-[#D7D1C5]',
    icon: MinusCircle,
  },
  'Not assessable': {
    bg: 'bg-[#F1EDE5]',
    text: 'text-[#4F5753]',
    border: 'border-[#D7D1C5]',
    icon: MinusCircle,
  },
};

export function CompetencyCard({ competency }: CompetencyCardProps) {
  const style = RATING_STYLES[competency.rating] ?? RATING_STYLES['Not assessable'];
  const Icon = style.icon;

  return (
    <article className="rounded-2xl border border-[#E0DAD0] bg-white p-5 flex flex-col gap-3.5 shadow-[0_1px_2px_rgba(36,48,43,0.04)]">
      <div className="flex items-start justify-between gap-3">
        <h3 className="font-serif text-lg font-semibold text-[#24302B]">{competency.name}</h3>
        <span
          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border shrink-0 ${style.bg} ${style.text} ${style.border}`}
        >
          <Icon className="w-3.5 h-3.5" aria-hidden="true" />
          {competency.rating}
        </span>
      </div>

      <p className="text-sm leading-relaxed text-[#38443F]">{competency.feedback}</p>

      <div className="space-y-1.5">
        <p className="text-xs font-medium uppercase tracking-wide text-[#5A6761]">
          Transcript evidence
        </p>
        {competency.evidence_quotes.length > 0 ? (
          <ul className="space-y-1.5">
            {competency.evidence_quotes.map((quote, idx) => (
              <li
                key={idx}
                className="text-sm italic text-[#2F3D37] bg-[#FAF8F4] border-l-2 border-[#5A7665] pl-3 py-1.5 rounded-r-lg"
              >
                &ldquo;{quote}&rdquo;
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-[#5A6761] italic">No verified direct quote for this item.</p>
        )}
      </div>

      <div className="mt-auto pt-3 border-t border-[#EDE8DF]">
        <p className="text-xs font-medium text-[#527085] mb-1">Practical suggestion</p>
        <p className="text-sm text-[#38443F]">{competency.improvement_suggestion}</p>
      </div>
    </article>
  );
}
