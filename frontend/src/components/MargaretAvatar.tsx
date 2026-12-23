import type { InteractionStatus } from '../types/simulation';

interface MargaretAvatarProps {
  status: InteractionStatus;
}

/**
 * Original, dignified, calm fictional avatar illustration for Margaret (age 82).
 * No caricature or exaggerated aging cues.
 */
export function MargaretAvatar({ status }: MargaretAvatarProps) {
  const isSpeaking = status === 'speaking';
  const isListening = status === 'recording' || status === 'listening';

  return (
    <div className="relative flex items-center justify-center w-40 h-40 sm:w-48 sm:h-48 mx-auto">
      {/* Subtle status halo */}
      {(isSpeaking || isListening) && (
        <div
          className={`absolute inset-0 rounded-full animate-gentle-pulse ${
            isSpeaking ? 'bg-[#5A7665]/20' : 'bg-[#527085]/18'
          }`}
          aria-hidden="true"
        />
      )}
      <div
        className={`relative w-32 h-32 sm:w-40 sm:h-40 rounded-full border-2 transition-colors duration-300 flex items-center justify-center overflow-hidden shadow-sm ${
          isSpeaking
            ? 'border-[#5A7665] bg-[#E6EFE9]'
            : isListening
            ? 'border-[#527085] bg-[#E7EFF4]'
            : 'border-[#D7D1C5] bg-[#F1EDE5]'
        }`}
      >
        <svg
          viewBox="0 0 160 160"
          className="w-full h-full"
          role="img"
          aria-label="Fictional portrait illustration of Margaret"
        >
          {/* Soft botanical background */}
          <circle cx="80" cy="80" r="80" fill="#ECE7DC" />
          <path
            d="M28 118 Q55 96 80 120 Q105 96 132 118 L140 160 L20 160 Z"
            fill="#DCE6DF"
          />
          {/* Cardigan / shoulders */}
          <path
            d="M34 160 C34 126, 54 114, 80 114 C106 114, 126 126, 126 160 Z"
            fill="#5A7665"
          />
          {/* Blouse collar */}
          <path d="M64 115 L80 132 L96 115 L80 111 Z" fill="#FAF8F4" />
          {/* Neck */}
          <rect x="71" y="96" width="18" height="20" rx="8" fill="#E8CFC0" />
          {/* Hair back */}
          <circle cx="80" cy="64" r="34" fill="#B9B8B4" />
          <circle cx="54" cy="70" r="14" fill="#C9C8C3" />
          <circle cx="106" cy="70" r="14" fill="#C9C8C3" />
          {/* Face */}
          <ellipse cx="80" cy="72" rx="26" ry="30" fill="#F0D8C8" />
          {/* Soft silver hair sweep */}
          <path
            d="M52 66 C52 40, 108 38, 108 66 C100 50, 74 47, 52 66 Z"
            fill="#D8D7D2"
          />
          {/* Eyebrows */}
          <path d="M64 64 Q70 61 75 63" stroke="#8A8985" strokeWidth="1.8" fill="none" strokeLinecap="round" />
          <path d="M85 63 Q90 61 96 64" stroke="#8A8985" strokeWidth="1.8" fill="none" strokeLinecap="round" />
          {/* Eyes */}
          <circle cx="70" cy="70" r="2.3" fill="#3B4540" />
          <circle cx="90" cy="70" r="2.3" fill="#3B4540" />
          {/* Gentle glasses */}
          <circle cx="70" cy="70" r="9" stroke="#6E7873" strokeWidth="1.5" fill="none" opacity="0.65" />
          <circle cx="90" cy="70" r="9" stroke="#6E7873" strokeWidth="1.5" fill="none" opacity="0.65" />
          <line x1="79" y1="70" x2="81" y2="70" stroke="#6E7873" strokeWidth="1.5" opacity="0.65" />
          {/* Nose */}
          <path d="M80 73 Q82 80 78 82" stroke="#CFAFA0" strokeWidth="1.5" fill="none" strokeLinecap="round" />
          {/* Gentle natural mouth */}
          <path
            d="M73 89 Q80 93 87 89"
            stroke="#9B6E64"
            strokeWidth="1.8"
            fill="none"
            strokeLinecap="round"
          />
          {/* Subtle blush */}
          <circle cx="62" cy="80" r="4" fill="#E3B3A6" opacity="0.35" />
          <circle cx="98" cy="80" r="4" fill="#E3B3A6" opacity="0.35" />
        </svg>
      </div>
    </div>
  );
}
