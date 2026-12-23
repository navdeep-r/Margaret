import { useCallback, useEffect, useRef, useState } from 'react';

function pickSupportedMimeType(): { mimeType: string; extension: string } {
  const candidates = [
    { mimeType: 'audio/webm;codecs=opus', extension: 'webm' },
    { mimeType: 'audio/webm', extension: 'webm' },
    { mimeType: 'audio/ogg;codecs=opus', extension: 'ogg' },
    { mimeType: 'audio/mp4', extension: 'mp4' },
  ];
  if (typeof MediaRecorder === 'undefined') {
    return { mimeType: '', extension: 'webm' };
  }
  for (const c of candidates) {
    if (MediaRecorder.isTypeSupported(c.mimeType)) {
      return c;
    }
  }
  return { mimeType: '', extension: 'webm' };
}

export interface RecordedClip {
  blob: Blob;
  filename: string;
  durationSeconds: number;
}

export function useAudioRecorder(maxSeconds = 60) {
  const [isRecording, setIsRecording] = useState(false);
  const [permissionState, setPermissionState] = useState<'unknown' | 'granted' | 'denied'>('unknown');
  const [micError, setMicError] = useState('');
  const [level, setLevel] = useState(0);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const startTimeRef = useRef<number>(0);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const timerRef = useRef<number | null>(null);
  const stopResolverRef = useRef<((clip: RecordedClip | null) => void) | null>(null);
  const extRef = useRef('webm');

  const releaseMedia = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setLevel(0);
    setElapsedSeconds(0);
  }, []);

  const requestPermission = useCallback(async (): Promise<boolean> => {
    setMicError('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setMicError('This browser does not support microphone recording.');
      setPermissionState('denied');
      return false;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((t) => t.stop());
      setPermissionState('granted');
      return true;
    } catch {
      setPermissionState('denied');
      setMicError(
        'Microphone access was denied. Please enable microphone permission in your browser settings and try again.',
      );
      return false;
    }
  }, []);

  const stopRecording = useCallback(async (): Promise<RecordedClip | null> => {
    const recorder = recorderRef.current;
    if (!recorder || recorder.state === 'inactive') {
      return null;
    }
    return new Promise<RecordedClip | null>((resolve) => {
      stopResolverRef.current = resolve;
      try {
        recorder.stop();
      } catch {
        releaseMedia();
        setIsRecording(false);
        stopResolverRef.current = null;
        resolve(null);
      }
    });
  }, [releaseMedia]);

  const cancelRecording = useCallback(() => {
    stopResolverRef.current = null;
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== 'inactive') {
      recorder.onstop = null;
      try {
        recorder.stop();
      } catch {
        // Ignore stop errors during cancel
      }
    }
    recorderRef.current = null;
    chunksRef.current = [];
    releaseMedia();
    setIsRecording(false);
  }, [releaseMedia]);

  const startRecording = useCallback(
    async (onAutoStop?: (clip: RecordedClip) => void): Promise<boolean> => {
      setMicError('');
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        return false;
      }
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
        setMicError('Audio recording is not supported in this browser.');
        return false;
      }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: false, // Preserve relative loudness characteristics
          },
        });
        setPermissionState('granted');
        streamRef.current = stream;

        const { mimeType, extension } = pickSupportedMimeType();
        extRef.current = extension;
        const recorder = mimeType
          ? new MediaRecorder(stream, { mimeType })
          : new MediaRecorder(stream);
        recorderRef.current = recorder;
        chunksRef.current = [];

        // Web Audio API level meter
        const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        if (AudioCtx) {
          const ctx = new AudioCtx();
          audioCtxRef.current = ctx;
          const source = ctx.createMediaStreamSource(stream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 256;
          source.connect(analyser);
          const data = new Uint8Array(analyser.frequencyBinCount);

          const tick = () => {
            analyser.getByteTimeDomainData(data);
            let sum = 0;
            for (let i = 0; i < data.length; i += 1) {
              const v = (data[i] - 128) / 128;
              sum += v * v;
            }
            const rms = Math.sqrt(sum / data.length);
            setLevel(Math.min(1, rms * 3.8));
            rafRef.current = requestAnimationFrame(tick);
          };
          rafRef.current = requestAnimationFrame(tick);
        }

        recorder.ondataavailable = (ev: BlobEvent) => {
          if (ev.data && ev.data.size > 0) {
            chunksRef.current.push(ev.data);
          }
        };

        recorder.onstop = () => {
          const durationSeconds = Math.max(0, (Date.now() - startTimeRef.current) / 1000);
          const finalMime = recorder.mimeType || mimeType || 'audio/webm';
          const blob = new Blob(chunksRef.current, { type: finalMime });
          const clip: RecordedClip = {
            blob,
            filename: `student_turn.${extRef.current}`,
            durationSeconds,
          };
          chunksRef.current = [];
          recorderRef.current = null;
          releaseMedia();
          setIsRecording(false);

          const resolver = stopResolverRef.current;
          stopResolverRef.current = null;
          if (resolver) {
            resolver(blob.size > 0 ? clip : null);
          } else if (blob.size > 0 && onAutoStop) {
            onAutoStop(clip);
          }
        };

        startTimeRef.current = Date.now();
        recorder.start(200);
        setIsRecording(true);
        setElapsedSeconds(0);

        timerRef.current = window.setInterval(() => {
          const secs = Math.floor((Date.now() - startTimeRef.current) / 1000);
          setElapsedSeconds(secs);
          if (secs >= maxSeconds && recorderRef.current?.state === 'recording') {
            recorderRef.current.stop();
          }
        }, 250);

        return true;
      } catch {
        releaseMedia();
        setPermissionState('denied');
        setMicError(
          'Could not access microphone. Check browser permissions and ensure no other app is locking it.',
        );
        return false;
      }
    },
    [maxSeconds, releaseMedia],
  );

  useEffect(() => {
    return () => {
      cancelRecording();
    };
  }, [cancelRecording]);

  return {
    isRecording,
    permissionState,
    micError,
    level,
    elapsedSeconds,
    requestPermission,
    startRecording,
    stopRecording,
    cancelRecording,
  };
}
