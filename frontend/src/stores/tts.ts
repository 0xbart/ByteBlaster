import { defineStore } from "pinia";
import { computed, ref } from "vue";

import { api } from "@/api";
import type { TtsSpeakOut, TtsVoiceOut } from "@/api";

export const useTtsStore = defineStore("tts", () => {
  const voices = ref<TtsVoiceOut[]>([]);
  const defaultVoice = ref<string | null>(null);
  // Server-owned cap (BYTEBLASTER_TTS_MAX_CHARS); 0 until /voices has loaded.
  const maxChars = ref(0);
  const voicesLoaded = ref(false);
  const loading = ref(false);
  const error = ref<string | null>(null);
  const lastResult = ref<TtsSpeakOut | null>(null);

  const available = computed(() => voices.value.length > 0);

  // Voices grouped by language so a newly added language shows up on its own
  // without any language list existing in the frontend.
  const byLanguage = computed(() => {
    const groups = new Map<string, TtsVoiceOut[]>();
    for (const v of voices.value) {
      const list = groups.get(v.language_name);
      if (list) list.push(v);
      else groups.set(v.language_name, [v]);
    }
    return [...groups.entries()].map(([language, items]) => ({ language, items }));
  });

  async function loadVoices(): Promise<void> {
    if (voicesLoaded.value) return;
    const { data } = await api.GET("/api/tts/voices");
    if (data) {
      voices.value = data.voices;
      defaultVoice.value = data.default_voice;
      maxChars.value = data.max_chars;
      voicesLoaded.value = true;
    } else {
      error.value = "Failed to load voices.";
    }
  }

  async function speak(text: string, voice: string | null): Promise<boolean> {
    loading.value = true;
    error.value = null;
    lastResult.value = null;
    const { data, error: err, response } = await api.POST("/api/tts/speak", {
      body: { text, voice },
    });
    if (data) {
      lastResult.value = data;
    } else {
      let msg: string | null = null;
      const detail = (err as { detail?: unknown } | undefined)?.detail;
      if (typeof detail === "string") {
        msg = detail;
      } else if (Array.isArray(detail) && detail.length > 0) {
        msg = (detail[0] as { msg?: string }).msg ?? null;
      }
      if (!msg) {
        if (response.status === 503) {
          msg = "Text-to-speech is not configured on the server.";
        } else if (response.status === 504) {
          msg = "Speech generation took too long. Try a shorter text.";
        } else {
          msg = `Speak failed (HTTP ${response.status}).`;
        }
      }
      error.value = msg;
    }
    loading.value = false;
    return !!data;
  }

  function reset(): void {
    lastResult.value = null;
    error.value = null;
  }

  return {
    voices,
    byLanguage,
    defaultVoice,
    maxChars,
    available,
    loading,
    error,
    lastResult,
    loadVoices,
    speak,
    reset,
  };
});
