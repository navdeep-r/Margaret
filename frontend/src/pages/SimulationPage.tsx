import {
  ChevronDown,
  ChevronUp,
  Hand,
  LogOut,
  MessageSquareText,
  Mic,
  Square,
  Volume2,
  Wrench,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { DiagnosticsPanel } from '../components/DiagnosticsPanel';
import { Header } from '../components/Header';
import { MargaretAvatar } from '../components/MargaretAvatar';
import { TranscriptPanel } from '../components/TranscriptPanel';
import { VoiceWaveform } from '../components/VoiceWaveform';
import type {
  AudioPayload,
  DiagnosticsResponse,
  InteractionStatus,
  TranscriptItem,
} from '../types/simulation';

interface SimulationPageProps {
  margaretName: string;
  margaretAge: number;
  status: InteractionStatus;
  latestMargaretText: string;
  latestAudio: AudioPayload | null;
  transcript: TranscriptItem[];
  turnCount: number;
  maxTurns: number;
  elapsedSeconds: number;
  micLevel: number;
  micError: string;
  turnError: string;
  playbackError: string;
  warnings: string[];
  checkInPrompt: string;
  busy: boolean;
  isRecording: boolean;
  isPlaying: boolean;
  diagnosticsEnabled: boolean;
  diagnostics: DiagnosticsResponse | null;
  diagnosticsLoading: boolean;
  diagnosticsError: string;
  onStartRecording: () => void;
  onStopAndSend: () => void;
  onReplayVoice: () => void;
  onPauseBreak: () => void;
  onDismissCheckIn: () => void;
  onEndSession: () => void;
  onRefreshDiagnostics: () => void;
}

const STATUS_LABELS: Record<InteractionStatus, { label: string; tone: string }> = {
  ready: { label: 'Ready — hold or click to speak', tone: 'bg-[#E6EFE9] text-[#355240]' },
  listening: { label: 'Listening…', tone: 'bg-[#E7EFF4] text-[#325166]' },
  recording: { label: 'Recording your turn…', tone: 'bg-[#E7EFF4] text-[#284A63]' },
  processing: { label: 'Processing…', tone: 'bg-[#F1EDE5] text-[#535048]' },
  speaking: { label: 'Margaret is speaking', tone: 'bg-[#E6EFE9] text-[#2E4D3A]' },
};

export function SimulationPage({
  margaretName,
  margaretAge,
  status,
  latestMargaretText,
  latestAudio,
  transcript,
  turnCount,
  maxTurns,
  elapsedSeconds,
  micLevel,
  micError,
  turnError,
  playbackError,
  warnings,
  checkInPrompt,
  busy,
  isRecording,
  isPlaying,
  diagnosticsEnabled,
  diagnostics,
  diagnosticsLoading,
  diagnosticsError,
  onStartRecording,
  onStopAndSend,
  onReplayVoice,
  onPauseBreak,
  onDismissCheckIn,
  onEndSession,
  onRefreshDiagnostics,
}: SimulationPageProps) {
  const [showTranscript, setShowTranscript] = useState(false);
  const [showDiagnostics, setShowDiagnostics] = useState(false);

  // Keyboard accessibility: Space toggles recording when focus is not inside a button or form field
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.code !== 'Space' || e.repeat) return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'BUTTON' || tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'A') return;
      e.preventDefault();
      if (isRecording) {
        onStopAndSend();
      } else if (!busy && !isPlaying && !checkInPrompt) {
        onStartRecording();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [busy, checkInPrompt, isPlaying, isRecording, onStartRecording, onStopAndSend]);

  const statusInfo = STATUS_LABELS[status];
  const micDisabled = busy || isPlaying || Boolean(checkInPrompt);

  return (
    <div className="min-h-screen flex flex-col bg-[#FAF8F4]">
      <Header
        subtitle={`${margaretName} · Fictional resident, age ${margaretAge}`}
        rightSlot={
          <>
            <button
              type="button"
              onClick={onPauseBreak}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#C9D3DC] bg-[#E7EFF4] hover:bg-[#D7E4EC] text-[#284254] px-3.5 py-2 text-xs sm:text-sm font-medium transition-colors cursor-pointer"
            >
              <Hand className="w-4 h-4" aria-hidden="true" />
              <span>Pause / I need a break</span>
            </button>
            <button
              type="button"
              onClick={onEndSession}
              disabled={busy && !isRecording}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#D7D1C5] bg-white hover:bg-[#F1EDE5] disabled:opacity-60 text-[#38443F] px-3.5 py-2 text-xs sm:text-sm font-medium transition-colors cursor-pointer"
            >
              <LogOut className="w-4 h-4" aria-hidden="true" />
              <span className="hidden sm:inline">End Session</span>
            </button>
          </>
        }
      />

      <main className="flex-1 mx-auto w-full max-w-3xl px-5 py-8 flex flex-col gap-6">
        {/* Check-in modal/banner for ambiguous distress or classifier failure */}
        {checkInPrompt && (
          <div
            role="dialog"
            aria-label="Safety check-in"
            className="rounded-2xl border border-[#BED0DC] bg-[#EEF4F8] p-5 space-y-4 shadow-sm"
          >
            <p className="font-serif text-lg text-[#243B4A] font-medium">Quick check-in</p>
            <p className="text-sm text-[#324A59] leading-relaxed">{checkInPrompt}</p>
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={onPauseBreak}
                className="rounded-full bg-[#527085] hover:bg-[#3F596B] text-white px-5 py-2.5 text-sm font-medium cursor-pointer"
              >
                Pause &amp; speak with trainer
              </button>
              <button
                type="button"
                onClick={onDismissCheckIn}
                className="rounded-full border border-[#B8C9D4] bg-white hover:bg-[#F3F7F9] text-[#2F4757] px-5 py-2.5 text-sm font-medium cursor-pointer"
              >
                Continue simulation
              </button>
            </div>
          </div>
        )}

        {/* Primary persona + live voice stage */}
        <section className="rounded-3xl border border-[#E0DAD0] bg-white p-6 sm:p-10 text-center space-y-6 shadow-[0_1px_4px_rgba(36,48,43,0.05)]">
          <div className="space-y-1">
            <span
              role="status"
              aria-live="polite"
              className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-medium ${statusInfo.tone}`}
            >
              {statusInfo.label}
            </span>
            <h1 className="font-serif text-2xl sm:text-3xl font-semibold text-[#24302B] pt-2">
              {margaretName}
            </h1>
            <p className="text-xs text-[#5A6761]">
              Age {margaretAge} · Fictional AI Resident · Turn {turnCount} of {maxTurns}
            </p>
          </div>

          <MargaretAvatar status={status} />

          <VoiceWaveform status={status} level={micLevel} />

          {/* Live accessible text caption */}
          <div className="max-w-xl mx-auto rounded-2xl bg-[#FAF8F4] border border-[#E8E2D8] px-5 py-4 min-h-[4.5rem] flex flex-col items-center justify-center gap-2">
            <p className="font-serif text-base sm:text-lg text-[#24302B] leading-relaxed">
              &ldquo;{latestMargaretText}&rdquo;
            </p>
            {latestAudio?.available && (
              <button
                type="button"
                onClick={onReplayVoice}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-[#5A7665] hover:text-[#435B4D] cursor-pointer"
              >
                <Volume2 className="w-3.5 h-3.5" aria-hidden="true" />
                Replay voice
              </button>
            )}
          </div>

          {/* Primary microphone control */}
          <div className="flex flex-col items-center gap-3 pt-1">
            {isRecording ? (
              <button
                type="button"
                onClick={onStopAndSend}
                aria-label="Stop recording and send your turn"
                className="inline-flex items-center justify-center gap-2.5 h-16 px-8 rounded-full bg-[#527085] hover:bg-[#3F596B] text-white text-sm font-medium shadow-md transition-all cursor-pointer"
              >
                <Square className="w-5 h-5 fill-current" aria-hidden="true" />
                <span>Stop &amp; Send ({elapsedSeconds}s)</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={onStartRecording}
                disabled={micDisabled}
                aria-label="Start recording your voice response"
                className="inline-flex items-center justify-center gap-2.5 h-16 px-8 rounded-full bg-[#5A7665] hover:bg-[#435B4D] disabled:bg-[#C6CEC8] disabled:text-[#5C6660] text-white text-sm font-medium shadow-md transition-all cursor-pointer disabled:cursor-not-allowed"
              >
                <Mic className="w-5 h-5" aria-hidden="true" />
                <span>
                  {isPlaying
                    ? 'Listening to Margaret…'
                    : busy
                    ? 'Processing turn…'
                    : 'Press to Speak'}
                </span>
              </button>
            )}
            <p className="text-xs text-[#5A6761]">
              Or press <kbd className="px-1.5 py-0.5 rounded border border-[#D7D1C5] bg-[#F5F2EB] text-[11px]">Space</kbd> to start/stop recording.
              Recording pauses automatically while Margaret speaks.
            </p>
          </div>

          {/* Honest error & warning states */}
          {(micError || turnError || playbackError) && (
            <div
              role="alert"
              className="max-w-xl mx-auto rounded-xl border border-[#DFB9B0] bg-[#FBEEEC] px-4 py-3 text-xs sm:text-sm text-[#7A3022] text-left space-y-1"
            >
              {micError && <p>{micError}</p>}
              {turnError && <p>{turnError}</p>}
              {playbackError && <p>{playbackError}</p>}
            </div>
          )}

          {latestAudio && !latestAudio.available && latestAudio.error && (
            <div
              role="status"
              className="max-w-xl mx-auto rounded-xl border border-[#DFC9B5] bg-[#FCF6EF] px-4 py-3 text-xs text-[#6B4326] text-left space-y-1"
            >
              <p>
                <strong>Voice audio unavailable:</strong> {latestAudio.error}
              </p>
              {latestAudio.alternative_hint && <p>{latestAudio.alternative_hint}</p>}
            </div>
          )}

          {warnings.length > 0 && (
            <div className="max-w-xl mx-auto text-[11px] text-[#5A6761]">
              {warnings.join(' · ')}
            </div>
          )}
        </section>

        {/* Secondary collapsible panels */}
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => setShowTranscript((v) => !v)}
            className="inline-flex items-center gap-2 rounded-full border border-[#D7D1C5] bg-white hover:bg-[#F5F2EB] px-4 py-2 text-xs font-medium text-[#38443F] cursor-pointer"
          >
            <MessageSquareText className="w-3.5 h-3.5 text-[#5A7665]" aria-hidden="true" />
            {showTranscript ? 'Hide Transcript' : 'Show Transcript'}
            {showTranscript ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>

          {diagnosticsEnabled && (
            <button
              type="button"
              onClick={() => {
                const next = !showDiagnostics;
                setShowDiagnostics(next);
                if (next) onRefreshDiagnostics();
              }}
              className="inline-flex items-center gap-2 rounded-full border border-[#CBD5CF] bg-[#F5F7F5] hover:bg-[#E9EFEA] px-4 py-2 text-xs font-medium text-[#38443F] cursor-pointer"
            >
              <Wrench className="w-3.5 h-3.5 text-[#527085]" aria-hidden="true" />
              {showDiagnostics ? 'Hide Developer Diagnostics' : 'Developer Diagnostics'}
            </button>
          )}
        </div>

        {showTranscript && <TranscriptPanel items={transcript} />}

        {diagnosticsEnabled && showDiagnostics && (
          <DiagnosticsPanel
            data={diagnostics}
            loading={diagnosticsLoading}
            error={diagnosticsError}
            onRefresh={onRefreshDiagnostics}
          />
        )}
      </main>
    </div>
  );
}
