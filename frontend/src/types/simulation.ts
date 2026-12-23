export type SessionLifecycle = 'active' | 'check_in' | 'paused' | 'ended';
export type SafetyState = 'NORMAL' | 'CHECK_IN' | 'PAUSED_FOR_SUPPORT' | 'ENDED';
export type CompetencyRating =
  | 'Excellent'
  | 'Good'
  | 'Needs improvement'
  | 'Not demonstrated'
  | 'Not assessable';

export interface AudioPayload {
  available: boolean;
  mime_type: string;
  audio_base64: string;
  provider: string;
  voice_role: 'margaret' | 'coach';
  error: string;
  alternative_hint: string;
}

export interface HealthResponse {
  status: string;
  environment: string;
  active_sessions: number;
  developer_diagnostics_enabled: boolean;
  providers: Record<
    string,
    {
      provider?: string;
      model?: string;
      configured?: boolean;
      enabled?: boolean;
      reason?: string;
      device?: string;
      revision?: string;
      coach_voice_configured?: boolean;
    }
  >;
  limits: {
    max_session_turns: number;
    max_session_minutes: number;
    max_audio_seconds: number;
    max_audio_bytes: number;
    allow_paid_fallback: boolean;
  };
}

export interface CreateSessionResponse {
  session_id: string;
  session_status: SessionLifecycle;
  safety_state: SafetyState;
  margaret_name: string;
  margaret_age: number;
  opening_text: string;
  delivery_style: string;
  audio: AudioPayload;
  developer_diagnostics_enabled: boolean;
  ai_notice: string;
  privacy_notice: string;
  max_turns: number;
  max_session_minutes: number;
  max_audio_seconds: number;
}

export interface TurnResponse {
  session_id: string;
  turn_id: string;
  turn_index: number;
  duplicate: boolean;
  cancelled: boolean;
  session_status: SessionLifecycle;
  safety_state: SafetyState;
  student_transcript: string;
  margaret_reply: string;
  delivery_style: string;
  support_message: string;
  check_in_prompt: string;
  needs_repeat: boolean;
  audio: AudioPayload;
  warnings: string[];
  turn_count: number;
  max_turns: number;
}

export interface PauseResponse {
  session_id: string;
  session_status: SessionLifecycle;
  safety_state: SafetyState;
  support_message: string;
  audio: AudioPayload;
}

export interface CompetencyFeedback {
  name: string;
  rating: CompetencyRating;
  feedback: string;
  evidence_quotes: string[];
  improvement_suggestion: string;
}

export interface SessionFeedback {
  disclaimer: string;
  session_outcome: string;
  assessable: boolean;
  shower_consented: boolean;
  duration_seconds: number;
  total_student_turns: number;
  communication: CompetencyFeedback;
  consent: CompetencyFeedback;
  dignity: CompetencyFeedback;
  what_went_well: string;
  key_improvement: string;
  better_example_phrase: string;
  evidence_verification_notes: string[];
}

export interface EndSessionResponse {
  session_id: string;
  session_status: SessionLifecycle;
  safety_state: SafetyState;
  feedback: SessionFeedback | null;
  message: string;
}

export interface DiagnosticsResponse {
  disclaimer: string;
  session_id: string;
  session_status: SessionLifecycle;
  safety_state: SafetyState;
  consent_status: string;
  simulated_state: {
    trust: number;
    comfort: number;
    reluctance: number;
    mood: string;
    consent_status: string;
    concerns: string[];
    coercion_cooldown_remaining: number;
  };
  working_memory: {
    student_commitments: string[];
    preferences_discussed: string[];
    resolved_concerns: string[];
    unresolved_concerns: string[];
    last_explicit_consent: string;
  };
  providers: HealthResponse['providers'];
  usage: {
    audio_seconds_submitted: number;
    classifier_input_tokens: number;
    classifier_output_tokens: number;
    dialogue_input_tokens: number;
    dialogue_output_tokens: number;
    evaluator_input_tokens: number;
    evaluator_output_tokens: number;
    synthesized_characters: number;
    estimated_cost_usd: number;
    latency_summary: {
      median_ms: number;
      p95_ms: number;
    };
    turn_latencies: Array<Record<string, number>>;
  };
  events: Array<{
    turn_index: number;
    student_text: string;
    classification: Record<string, unknown>;
    state_before: Record<string, unknown>;
    state_after: Record<string, unknown>;
    allowed_actions: string[];
    chosen_action: string | null;
    consent_before: string;
    consent_after: string;
    fallback_used: boolean;
    fallback_reason: string;
    acoustic_summary: Record<string, unknown>;
    vocal_expression: {
      available?: boolean;
      degraded_mode?: boolean;
      top_label?: string | null;
      scores?: Record<string, number>;
      reason?: string;
    };
  }>;
}

export interface TranscriptItem {
  id: string;
  speaker: 'student' | 'margaret' | 'system';
  text: string;
  deliveryStyle?: string;
  timestamp: string;
}

export type SimulatorScreen = 'prebriefing' | 'simulation' | 'safety_pause' | 'feedback';
export type InteractionStatus = 'ready' | 'listening' | 'recording' | 'processing' | 'speaking';
