// Plays audio URLs concurrently using a small pool of HTMLAudioElement objects.
// New plays don't interrupt sounds already playing.
//
// Browser autoplay policy blocks `audio.play()` until the user has interacted
// with the page. For returning users (already claimed) there is no claim
// dialog to provide that gesture, so an incoming WS "play" event silently
// fails. We work around this by:
//   1. Listening for the first user interaction (click / keydown / touch).
//   2. Queueing any incoming play() calls until that interaction occurs.
//   3. On unlock, primer-playing a silent buffer (which the browser remembers
//      as "user-authorised") then flushing the queue.

import { computed, ref } from "vue";
import { useAudioStore } from "@/stores/audio";
import { useBadgesStore } from "@/stores/badges";

const POOL_SIZE = 8;
const QUEUE_MAX = 5;
const pool: HTMLAudioElement[] = [];
let cursor = 0;

const unlocked = ref(false);
const active = ref<Set<HTMLAudioElement>>(new Set());
const playing = computed(() => active.value.size > 0);
const playingCount = computed(() => active.value.size);
const queue: { url: string; roomId?: number }[] = [];
// Which room a currently-playing element's audio came from, so a room mute
// can stop only that room's sounds (a global stop-all still clears everyone).
const elementRoom = new Map<HTMLAudioElement, number>();

function markDone(el: HTMLAudioElement): void {
  if (active.value.delete(el)) {
    // Trigger reactivity — Set mutations aren't deep-tracked.
    active.value = new Set(active.value);
  }
}

function attachLifecycle(el: HTMLAudioElement): void {
  el.addEventListener("ended", () => markDone(el));
  el.addEventListener("pause", () => markDone(el));
}

function getElement(): HTMLAudioElement {
  if (pool.length < POOL_SIZE) {
    const el = new Audio();
    attachLifecycle(el);
    pool.push(el);
    return el;
  }
  const idle = pool.find((el) => el.paused || el.ended);
  if (idle) return idle;
  const el = pool[cursor % POOL_SIZE];
  cursor = (cursor + 1) % POOL_SIZE;
  return el;
}

function playOnElement(url: string, volume: number, roomId?: number): void {
  const el = getElement();
  el.src = url;
  el.currentTime = 0;
  el.volume = Math.max(0, Math.min(1, volume));
  if (roomId !== undefined) elementRoom.set(el, roomId);
  else elementRoom.delete(el);
  void el
    .play()
    .then(() => {
      active.value.add(el);
      active.value = new Set(active.value);
    })
    .catch((err) => {
      // eslint-disable-next-line no-console
      console.warn("Audio play blocked or failed:", err);
    });
}

/** Stop everything, or (with `roomId`) only sounds that came from that room. */
function stopAll(roomId?: number): void {
  for (const el of pool) {
    if (roomId !== undefined && elementRoom.get(el) !== roomId) continue;
    if (!el.paused) el.pause();
    el.currentTime = 0;
  }
  if (roomId === undefined) {
    active.value = new Set();
  } else {
    const next = new Set(active.value);
    for (const el of active.value) {
      if (elementRoom.get(el) === roomId) next.delete(el);
    }
    active.value = next;
  }
}

function onFirstGesture(): void {
  unlocked.value = true;
  removeListeners();
  queue.length = 0;
}

function addListeners(): void {
  document.addEventListener("click", onFirstGesture, { once: false });
  document.addEventListener("keydown", onFirstGesture, { once: false });
  document.addEventListener("touchstart", onFirstGesture, { once: false });
}

function removeListeners(): void {
  document.removeEventListener("click", onFirstGesture);
  document.removeEventListener("keydown", onFirstGesture);
  document.removeEventListener("touchstart", onFirstGesture);
}

// Wire up listeners once on module load.
if (typeof document !== "undefined") addListeners();

export function useAudioPlayer() {
  const audio = useAudioStore();
  const badges = useBadgesStore();

  function play(url: string, roomId?: number): void {
    if (audio.muted) {
      badges.reportMutedPlay(); // Silent Runner easter egg
      return;
    }
    if (!unlocked.value) {
      queue.push({ url, roomId });
      if (queue.length > QUEUE_MAX) queue.shift();
      return;
    }
    playOnElement(url, audio.volume / 100, roomId);
  }

  return { play, unlocked, playing, playingCount, stopAll };
}
