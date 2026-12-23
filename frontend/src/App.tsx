import { useCallback, useEffect, useRef, useState } from 'react';
import { useAudioPlayback } from './hooks/useAudioPlayback';
import { useAudioRecorder } from './hooks/useAudioRecorder';
import { FeedbackPage } from './pages/FeedbackPage';
import { PrebriefingPage } from './pages/PrebriefingPage';
import { SafetyPausePage } from './pages/SafetyPausePage';
import { SimulationPage } from './pages/SimulationPage';
import {
  createSession,
  deleteSession,
  endSession,
  fetchDiagnostics,
  fetchHealth,
  pauseSession,
  submitAudioTurn,
} from './services/api';
import type {
  AudioPayload,
  DiagnosticsResponse,
  HealthResponse,
  InteractionStatus,
  SessionFeedback,
  SimulatorScreen,
  TranscriptItem,
} from './types/simulation';

function makeId(): string {
  return typeof crypto !== 'undefined' && crypto.randomUUID
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export default function App() {
  const [screen, setScreen] = useState<SimulatorScreen>('prebriefing');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState('');

  const [sessionId, setSessionId] = useState('');
  const [margaretName, setMargaretName] = useState('Margaret');
  const [margaretAge, setMargaretAge] = useState(82);
  const [maxTurns, setMaxTurns] = useState(30);
  const [maxAudioSeconds, setMaxAudioSeconds] = useState(60);
  const [turnCount, setTurnCount] = useState(0);
  const [latestMargaretText, setLatestMargaretText] = useState('');
  const [latestAudio, setLatestAudio] = useState<AudioPayload | null>(null);
  const [transcript, setTranscript] = useState<TranscriptItem[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [checkInPrompt, setCheckInPrompt] = useState('');
  const [pauseMessage, setPauseMessage] = useState('');
  const [pauseAudio, setPauseAudio] = useState<AudioPayload | null>(null);

  const [feedback, setFeedback] = useState<SessionFeedback | null>(null);
  const [endFallbackMessage, setEndFallbackMessage] = useState('');

  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState('');
  const [processingTurn, setProcessingTurn] = useState(false);
  const [turnError, setTurnError] = useState('');

  const [diagnosticsEnabled, setDiagnosticsEnabled] = useState(false);
  const [diagnostics, setDiagnostics] = useState<DiagnosticsResponse | null>(null);
  const [diagnosticsLoading, setDiagnosticsLoading] = useState(false);
  const [diagnosticsError, setDiagnosticsError] = useState('');

  const abortRef = useRef<AbortController | null>(null);
  const sessionActiveRef = useRef(false);

  const recorder = useAudioRecorder(maxAudioSeconds);
  const playback = useAudioPlayback();

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((res) => {
        setHealth(res);
        setHealthError('');
      })
      .catch((err) => {
        if (err?.name !== 'AbortError') {
          setHealthError(err instanceof Error ? err.message : 'Unable to reach backend.');
        }
      });
    return () => controller.abort();
  }, []);

  const refreshDiagnostics = useCallback(async () => {
    if (!sessionId || !diagnosticsEnabled) return;
    setDiagnosticsLoading(true);
    setDiagnosticsError('');
    try {
      const data = await fetchDiagnostics(sessionId);
      setDiagnostics(data);
    } catch (err) {
      setDiagnosticsError(err instanceof Error ? err.message : 'Could not load diagnostics.');
    } finally {
      setDiagnosticsLoading(false);
    }
  }, [diagnosticsEnabled, sessionId]);

  const handleStartSession = useCallback(async () => {
    setStarting(true);
    setStartError('');
    try {
      const res = await createSession();
      sessionActiveRef.current = true;
      setSessionId(res.session_id);
      setMargaretName(res.margaret_name);
      setMargaretAge(res.margaret_age);
      setMaxTurns(res.max_turns);
      setMaxAudioSeconds(res.max_audio_seconds);
      setTurnCount(0);
      setLatestMargaretText(res.opening_text);
      setLatestAudio(res.audio);
      setDiagnosticsEnabled(res.developer_diagnostics_enabled);
      setDiagnostics(null);
      setWarnings([]);
      setTurnError('');
      setCheckInPrompt('');
      setPauseMessage('');
      setPauseAudio(null);
      setFeedback(null);
      setTranscript([
        {
          id: makeId(),
          speaker: 'margaret',
          text: res.opening_text,
          deliveryStyle: res.delivery_style,
          timestamp: new Date().toISOString(),
        },
      ]);
      setScreen('simulation');
      if (res.audio.available) {
        await playback.playAudio(res.audio);
      }
    } catch (err) {
      setStartError(err instanceof Error ? err.message : 'Failed to start session.');
    } finally {
      setStarting(false);
    }
  }, [playback]);

  const sendClip = useCallback(
    async (clip: { blob: Blob; filename: string }) => {
      if (!sessionId || !sessionActiveRef.current) return;
      if (processingTurn) return;

      const controller = new AbortController();
      abortRef.current = controller;
      setProcessingTurn(true);
      setTurnError('');

      try {
        const res = await submitAudioTurn({
          sessionId,
          turnId: makeId(),
          audioBlob: clip.blob,
          filename: clip.filename,
          signal: controller.signal,
        });

        // Guard against delayed responses arriving after pause/exit.
        if (!sessionActiveRef.current || res.cancelled) {
          return;
        }

        setTurnCount(res.turn_count);
        setWarnings(res.warnings);

        if (res.student_transcript) {
          setTranscript((prev) => [
            ...prev,
            {
              id: makeId(),
              speaker: 'student',
              text: res.student_transcript,
              timestamp: new Date().toISOString(),
            },
          ]);
        }

        if (res.safety_state === 'PAUSED_FOR_SUPPORT') {
          sessionActiveRef.current = false;
          playback.stopPlayback();
          recorder.cancelRecording();
          setPauseMessage(res.support_message);
          setPauseAudio(res.audio);
          setTranscript((prev) => [
            ...prev,
            {
              id: makeId(),
              speaker: 'system',
              text: res.support_message,
              timestamp: new Date().toISOString(),
            },
          ]);
          setScreen('safety_pause');
          if (res.audio.available) {
            await playback.playAudio(res.audio);
          }
          return;
        }

        if (res.safety_state === 'CHECK_IN' && res.check_in_prompt) {
          setCheckInPrompt(res.check_in_prompt);
          setTranscript((prev) => [
            ...prev,
            {
              id: makeId(),
              speaker: 'system',
              text: res.check_in_prompt,
              timestamp: new Date().toISOString(),
            },
          ]);
          if (res.audio.available) {
            await playback.playAudio(res.audio);
          }
          return;
        }

        if (res.margaret_reply) {
          setLatestMargaretText(res.margaret_reply);
          setLatestAudio(res.audio);
          setTranscript((prev) => [
            ...prev,
            {
              id: makeId(),
              speaker: 'margaret',
              text: res.margaret_reply,
              deliveryStyle: res.delivery_style,
              timestamp: new Date().toISOString(),
            },
          ]);
          if (res.audio.available && sessionActiveRef.current) {
            await playback.playAudio(res.audio);
          }
        }

        if (diagnosticsEnabled) {
          refreshDiagnostics().catch(() => {});
        }
      } catch (err) {
        if ((err as Error)?.name === 'AbortError') {
          return;
        }
        setTurnError(err instanceof Error ? err.message : 'Could not process audio turn.');
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
        setProcessingTurn(false);
      }
    },
    [diagnosticsEnabled, playback, processingTurn, recorder, refreshDiagnostics, sessionId],
  );

  const handleStartRecording = useCallback(async () => {
    if (processingTurn || playback.isPlaying) return;
    setTurnError('');
    await recorder.startRecording((autoClip) => {
      void sendClip(autoClip);
    });
  }, [playback.isPlaying, processingTurn, recorder, sendClip]);

  const handleStopAndSend = useCallback(async () => {
    const clip = await recorder.stopRecording();
    if (clip) {
      await sendClip(clip);
    }
  }, [recorder, sendClip]);

  const handlePauseBreak = useCallback(async () => {
    // Immediately interrupt local audio, recording, and pending HTTP turn BEFORE awaiting backend.
    sessionActiveRef.current = false;
    abortRef.current?.abort();
    abortRef.current = null;
    recorder.cancelRecording();
    playback.stopPlayback();
    setProcessingTurn(false);
    setCheckInPrompt('');
    setPauseMessage(
      "The simulation has been paused. It's okay to take a break. Please speak with your trainer for support before continuing.",
    );
    setPauseAudio(null);
    setScreen('safety_pause');

    if (sessionId) {
      try {
        const res = await pauseSession(sessionId, 'student_requested');
        setPauseMessage(res.support_message);
        setPauseAudio(res.audio);
        if (res.audio.available) {
          await playback.playAudio(res.audio);
        }
      } catch {
        // Text support message is already displayed even if network/TTS fails.
      }
    }
  }, [playback, recorder, sessionId]);

  const handleEndSession = useCallback(async () => {
    sessionActiveRef.current = false;
    abortRef.current?.abort();
    abortRef.current = null;
    recorder.cancelRecording();
    playback.stopPlayback();
    setProcessingTurn(true);
    try {
      const res = await endSession(sessionId, false);
      setFeedback(res.feedback);
      setEndFallbackMessage(res.message);
      setScreen('feedback');
    } catch (err) {
      setFeedback(null);
      setEndFallbackMessage(err instanceof Error ? err.message : 'Session ended.');
      setScreen('feedback');
    } finally {
      setProcessingTurn(false);
    }
  }, [playback, recorder, sessionId]);

  const handleExitAndReset = useCallback(async () => {
    sessionActiveRef.current = false;
    abortRef.current?.abort();
    recorder.cancelRecording();
    playback.stopPlayback();
    const toDelete = sessionId;
    setSessionId('');
    setTranscript([]);
    setFeedback(null);
    setDiagnostics(null);
    setCheckInPrompt('');
    setTurnError('');
    setScreen('prebriefing');
    if (toDelete) {
      deleteSession(toDelete).catch(() => {});
    }
  }, [playback, recorder, sessionId]);

  const status: InteractionStatus = recorder.isRecording
    ? 'recording'
    : processingTurn
    ? 'processing'
    : playback.isPlaying
    ? 'speaking'
    : 'ready';

  if (screen === 'prebriefing') {
    return (
      <PrebriefingPage
        health={health}
        healthError={healthError}
        starting={starting}
        startError={startError}
        onStart={handleStartSession}
      />
    );
  }

  if (screen === 'safety_pause') {
    return (
      <SafetyPausePage
        message={pauseMessage}
        audio={pauseAudio}
        onReplayAudio={() => {
          void playback.playAudio(pauseAudio);
        }}
        onExit={handleExitAndReset}
      />
    );
  }

  if (screen === 'feedback') {
    return (
      <FeedbackPage
        feedback={feedback}
        fallbackMessage={endFallbackMessage}
        onStartNew={handleExitAndReset}
      />
    );
  }

  return (
    <SimulationPage
      margaretName={margaretName}
      margaretAge={margaretAge}
      status={status}
      latestMargaretText={latestMargaretText}
      latestAudio={latestAudio}
      transcript={transcript}
      turnCount={turnCount}
      maxTurns={maxTurns}
      elapsedSeconds={recorder.elapsedSeconds}
      micLevel={recorder.level}
      micError={recorder.micError}
      turnError={turnError}
      playbackError={playback.playbackError}
      warnings={warnings}
      checkInPrompt={checkInPrompt}
      busy={processingTurn}
      isRecording={recorder.isRecording}
      isPlaying={playback.isPlaying}
      diagnosticsEnabled={diagnosticsEnabled}
      diagnostics={diagnostics}
      diagnosticsLoading={diagnosticsLoading}
      diagnosticsError={diagnosticsError}
      onStartRecording={() => {
        void handleStartRecording();
      }}
      onStopAndSend={() => {
        void handleStopAndSend();
      }}
      onReplayVoice={() => {
        void playback.playAudio(latestAudio);
      }}
      onPauseBreak={() => {
        void handlePauseBreak();
      }}
      onDismissCheckIn={() => {
        playback.stopPlayback();
        setCheckInPrompt('');
      }}
      onEndSession={() => {
        void handleEndSession();
      }}
      onRefreshDiagnostics={() => {
        void refreshDiagnostics();
      }}
    />
  );
}
