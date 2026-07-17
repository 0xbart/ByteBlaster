// Personal mutes: users whose sounds this client must not play.
// Distinct from `globalMute` (which silences everything for everyone).
// The server is the source of truth and pushes a full snapshot over WS
// ("personal_mutes"); the local timers below only cover a WS blip across the
// expiry instant.

import { defineStore } from "pinia";
import { computed, ref } from "vue";

import { api } from "@/api";
import type { UserMuteOut } from "@/api";

export const usePersonalMutesStore = defineStore("personalMutes", () => {
  const mutes = ref<UserMuteOut[]>([]);
  const error = ref<string | null>(null);
  const timers = new Map<number, number>();

  const mutedIds = computed(() => new Set(mutes.value.map((m) => m.muted_user_id)));

  function isMuted(userId: number): boolean {
    return mutedIds.value.has(userId);
  }

  function expiresAt(userId: number): string | null {
    return mutes.value.find((m) => m.muted_user_id === userId)?.expires_at ?? null;
  }

  function clearTimers(): void {
    for (const id of timers.values()) window.clearTimeout(id);
    timers.clear();
  }

  function setMutes(list: UserMuteOut[]): void {
    clearTimers();
    mutes.value = list;
    // Self-heal: drop each entry locally at its expiry in case the server's
    // push doesn't arrive (the server still decides — this only re-syncs the UI).
    for (const m of list) {
      const delay = new Date(m.expires_at).getTime() - Date.now();
      const drop = (): void => {
        mutes.value = mutes.value.filter((x) => x.muted_user_id !== m.muted_user_id);
        timers.delete(m.muted_user_id);
      };
      if (delay <= 0) drop();
      else timers.set(m.muted_user_id, window.setTimeout(drop, delay));
    }
  }

  async function refresh(): Promise<void> {
    const { data } = await api.GET("/api/me/mutes");
    if (data) setMutes(data);
  }

  async function mute(userId: number, durationMinutes: number): Promise<boolean> {
    const { data, response } = await api.PUT("/api/me/mutes/{user_id}", {
      params: { path: { user_id: userId } },
      body: { duration_minutes: durationMinutes },
    });
    if (data) {
      // Optimistic: the "personal_mutes" push overwrites this a moment later.
      setMutes([...mutes.value.filter((m) => m.muted_user_id !== userId), data]);
      error.value = null;
      return true;
    }
    error.value = response.status === 400 ? "You cannot mute yourself." : "Mute failed.";
    return false;
  }

  async function unmute(userId: number): Promise<boolean> {
    const { response } = await api.DELETE("/api/me/mutes/{user_id}", {
      params: { path: { user_id: userId } },
    });
    if (response.status === 204) {
      setMutes(mutes.value.filter((m) => m.muted_user_id !== userId));
      error.value = null;
      return true;
    }
    error.value = "Unmute failed.";
    return false;
  }

  function reset(): void {
    clearTimers();
    mutes.value = [];
    error.value = null;
  }

  return { mutes, mutedIds, error, isMuted, expiresAt, setMutes, refresh, mute, unmute, reset };
});
