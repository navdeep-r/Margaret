import type { TranscriptItem } from '../types/simulation';

interface TranscriptPanelProps {
  items: TranscriptItem[];
  onClose?: () => void;
}

export function TranscriptPanel({ items }: TranscriptPanelProps) {
  return (
    <section
      aria-label="Conversation transcript"
      className="rounded-2xl border border-[#E0DAD0] bg-white/90 overflow-hidden"
    >
      <div className="px-4 py-3 border-b border-[#EDE8DF] flex items-center justify-between">
        <h3 className="text-sm font-medium text-[#24302B]">Session Transcript</h3>
        <span className="text-xs text-[#5A6761]">{items.length} entries</span>
      </div>
      <div className="max-h-72 overflow-y-auto p-4 space-y-3">
        {items.length === 0 ? (
          <p className="text-sm text-[#5A6761] italic">No conversation entries yet.</p>
        ) : (
          items.map((item) => {
            if (item.speaker === 'system') {
              return (
                <div
                  key={item.id}
                  className="rounded-xl bg-[#E7EFF4] border border-[#CBD9E3] px-3.5 py-2.5 text-sm text-[#2A4354]"
                >
                  <span className="text-xs font-medium uppercase tracking-wide block mb-0.5 text-[#527085]">
                    Trainer Interface
                  </span>
                  {item.text}
                </div>
              );
            }
            const isStudent = item.speaker === 'student';
            return (
              <div
                key={item.id}
                className={`flex flex-col ${isStudent ? 'items-end' : 'items-start'}`}
              >
                <span className="text-[11px] font-medium text-[#5A6761] mb-1 px-1">
                  {isStudent ? 'You' : 'Margaret'}
                </span>
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                    isStudent
                      ? 'bg-[#527085] text-white rounded-br-sm'
                      : 'bg-[#F1EDE5] text-[#24302B] rounded-bl-sm'
                  }`}
                >
                  {item.text}
                </div>
              </div>
            );
          })
        )}
      </div>
    </section>
  );
}
