<template>
  <div class="modal is-active">
    <div class="modal-background" @click="emit('close')" />
    <div class="modal-card">
      <header class="modal-card-head">
        <p class="modal-card-title">Say something</p>
        <button class="delete" aria-label="close" @click="emit('close')" />
      </header>
      <section class="modal-card-body">
        <template v-if="tts.available">
          <b-field label="Text">
            <b-input
              v-model="text"
              type="textarea"
              rows="3"
              :maxlength="tts.maxChars"
              placeholder="e.g. Goodmorning everyone"
              @keydown.ctrl.enter="onSpeak"
            />
          </b-field>
          <b-field label="Voice">
            <b-select v-model="voice" expanded>
              <optgroup
                v-for="group in tts.byLanguage"
                :key="group.language"
                :label="group.language"
              >
                <option v-for="v in group.items" :key="v.id" :value="v.id">
                  {{ v.name }}
                </option>
              </optgroup>
            </b-select>
          </b-field>
          <p v-if="mutedOut" class="has-text-danger is-size-7">
            Sounds are globally muted{{ globalMute.by ? ` by ${globalMute.by}` : "" }}.
            Speaking is disabled until the mute is lifted.
          </p>
          <p v-else class="has-text-grey is-size-7">
            Everyone hears it once. Save it to the board if you want to keep it.
          </p>
          <p v-if="tts.error" class="has-text-danger mt-2">{{ tts.error }}</p>
          <div v-if="tts.lastResult" class="preview-row mt-3">
            <b-button
              icon-left="play"
              size="is-small"
              @click="replay"
            >
              Replay
            </b-button>
            <b-button
              type="is-info"
              icon-left="content-save"
              size="is-small"
              @click="saveDialog = true"
            >
              Save to board
            </b-button>
          </div>
        </template>
        <p v-else class="has-text-grey">
          No voices installed. Run
          <code>./scripts/fetch-voices.sh</code> on the server and restart the
          backend.
        </p>
      </section>
      <footer class="modal-card-foot is-justify-content-flex-end">
        <div class="buttons dialog-buttons mb-0">
          <b-button @click="emit('close')">Close</b-button>
          <b-button
            type="is-primary"
            icon-left="account-voice"
            :loading="tts.loading"
            :disabled="!canSpeak"
            @click="onSpeak"
          >
            Speak
          </b-button>
        </div>
      </footer>
    </div>
  </div>

  <UploadDialog
    v-if="saveDialog && tts.lastResult"
    :initial-url="tts.lastResult.preview_url"
    :initial-name="suggestedName"
    @close="saveDialog = false"
  />
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import UploadDialog from "./UploadDialog.vue";
import { useTtsStore } from "@/stores/tts";
import { useGlobalMuteStore } from "@/stores/globalMute";
import { useUserStore } from "@/stores/user";
import { useEscapeClose } from "@/composables/useEscapeClose";
import { useAudioPlayer } from "@/composables/useAudioPlayer";

const emit = defineEmits<(e: "close") => void>();
useEscapeClose(() => emit("close"));

const tts = useTtsStore();
const globalMute = useGlobalMuteStore();
const user = useUserStore();
const audio = useAudioPlayer();
const text = ref("");
const voice = ref<string | null>(null);
const saveDialog = ref(false);

// The backend rejects speech under a global mute (423) for everyone but the
// superadmin; mirror that here so the button matches what the server allows.
const mutedOut = computed(() => globalMute.active && !user.isSuperadmin);

const canSpeak = computed(
  () =>
    tts.available &&
    !tts.loading &&
    !mutedOut.value &&
    text.value.trim().length > 0,
);

// The board shows display names, so keep the suggestion short.
const suggestedName = computed(() => {
  const t = text.value.trim();
  return t.length > 40 ? `${t.slice(0, 40)}…` : t;
});

onMounted(async () => {
  await tts.loadVoices();
  voice.value = tts.defaultVoice ?? tts.voices[0]?.id ?? null;
});

// A fresh edit invalidates the previous preview — drop the save button so it
// can't save audio that no longer matches the text on screen.
watch(text, () => {
  if (tts.lastResult) tts.reset();
});

async function onSpeak(): Promise<void> {
  if (!canSpeak.value) return;
  // The server broadcasts the result over WS, so this client plays it through
  // the same handler as everyone else — nothing to play locally here.
  await tts.speak(text.value.trim(), voice.value);
}

function replay(): void {
  if (tts.lastResult) audio.play(tts.lastResult.preview_url);
}
</script>

<style scoped>
.preview-row {
  display: flex;
  gap: 0.5rem;
  flex-wrap: wrap;
}
</style>
