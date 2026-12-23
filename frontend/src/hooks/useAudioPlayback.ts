import { useCallback, useEffect, useRef, useState } from 'react';
import type { AudioPayload } from '../types/simulation';

function base64ToBlob(base64: string, mimeType: string): Blob {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return new Blob([bytes], { type: mimeType || 'audio/wav' });
}

export function useAudioPlayback() {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playbackError, setPlaybackError] = useState('');

  const cleanupUrl = useCallback(() => {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
  }, []);

  const stopPlayback = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current.onended = null;
      audioRef.current.onerror = null;
      audioRef.current = null;
    }
    cleanupUrl();
    setIsPlaying(false);
  }, [cleanupUrl]);

  const playAudio = useCallback(
    async (payload: AudioPayload | null | undefined): Promise<void> => {
      stopPlayback();
      setPlaybackError('');

      if (!payload?.available || !payload.audio_base64) {
        return;
      }

      try {
        const blob = base64ToBlob(payload.audio_base64, payload.mime_type);
        const url = URL.createObjectURL(blob);
        objectUrlRef.current = url;

        const audio = new Audio(url);
        audioRef.current = audio;

        audio.onended = () => {
          cleanupUrl();
          setIsPlaying(false);
        };
        audio.onerror = () => {
          cleanupUrl();
          setIsPlaying(false);
          setPlaybackError('Audio could not be played in this browser. Read the text caption below.');
        };

        setIsPlaying(true);
        await audio.play();
      } catch {
        cleanupUrl();
        setIsPlaying(false);
        setPlaybackError(
          'Browser blocked automatic audio playback. Click "Replay voice" or read the text caption.',
        );
      }
    },
    [cleanupUrl, stopPlayback],
  );

  useEffect(() => {
    return () => {
      stopPlayback();
    };
  }, [stopPlayback]);

  return { isPlaying, playbackError, playAudio, stopPlayback };
}
