import type { ReactNode } from 'react';

interface HeaderProps {
  subtitle?: string;
  rightSlot?: ReactNode;
}

export function Header({ subtitle = 'Adaptive Care Communication Simulator', rightSlot }: HeaderProps) {
  return (
    <header className="border-b border-[#E0DAD0] bg-[#FAF8F4]/90 backdrop-blur-sm sticky top-0 z-20">
      <div className="mx-auto max-w-5xl px-5 py-3.5 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <div
            className="h-8 w-8 rounded-full bg-[#5A7665] text-white flex items-center justify-center font-serif text-base font-semibold shrink-0"
            aria-hidden="true"
          >
            M
          </div>
          <div className="min-w-0">
            <p className="font-serif text-lg leading-tight text-[#24302B] font-semibold">
              Margaret
            </p>
            <p className="text-xs text-[#5A6761] truncate">{subtitle}</p>
          </div>
        </div>
        {rightSlot && <div className="flex items-center gap-2 shrink-0">{rightSlot}</div>}
      </div>
    </header>
  );
}
