import { api } from "./apiClient";
import {
  getVoiceStatus,
  setActiveVoiceConversationId,
  setMicMuted,
  setTtsEnabled,
  setWakeWordEnabled,
  stopSpeaking,
  toggleListening,
} from "./desktopBridge";

export const voiceService = {
  getDesktopStatus: () => getVoiceStatus(),
  getBackendStatus: () => api.getVoiceBackendStatus(),
  toggleListening: () => toggleListening(),
  stopSpeaking: () => stopSpeaking(),
  setMuted: (muted) => setMicMuted(muted),
  setTtsEnabled: (enabled) => setTtsEnabled(enabled),
  setWakeWordEnabled: (enabled, wakePhrase) =>
    setWakeWordEnabled(enabled, wakePhrase),
  setActiveConversationId: (conversationId) =>
    setActiveVoiceConversationId(conversationId),
};
