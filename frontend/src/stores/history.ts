import { defineStore } from "pinia";
import { ref } from "vue";

import { api } from "@/api";
import type { PlayOut } from "@/api";
import { usePersonalMutesStore } from "@/stores/personalMutes";

const MAX_ITEMS = 50;

export type FeedItem =
  | { kind: "play"; key: string; playId: number; soundId: number; roomId: number; username: string; soundName: string; at: string; muted: boolean }
  | { kind: "join"; key: string; username: string; at: string }
  | { kind: "leave"; key: string; username: string; at: string }
  | { kind: "sound_added"; key: string; roomId: number; username: string; soundName: string; at: string }
  | { kind: "sound_updated"; key: string; roomId: number; username: string; soundName: string; at: string }
  | { kind: "sound_removed"; key: string; roomId: number; username: string; soundName: string; at: string }
  | { kind: "mute_on"; key: string; username: string; at: string }
  | { kind: "mute_off"; key: string; username: string | null; at: string }
  | { kind: "room_mute_on"; key: string; roomId: number; username: string; at: string }
  | { kind: "room_mute_off"; key: string; roomId: number; username: string | null; at: string }
  | { kind: "ban_on"; key: string; username: string; by: string | null; at: string; durationMinutes: number | null }
  | { kind: "ban_off"; key: string; username: string; by: string | null; at: string }
  | { kind: "badge_earned"; key: string; username: string; badgeName: string; tier: number; icon: string; at: string }
  | { kind: "tts"; key: string; roomId: number; username: string; text: string; at: string; muted: boolean }
  | { kind: "room_joined"; key: string; roomId: number; username: string; at: string }
  | { kind: "room_left"; key: string; roomId: number; username: string; at: string };

export const useHistoryStore = defineStore("history", () => {
  const items = ref<FeedItem[]>([]);

  async function refresh(roomIds: number[]): Promise<void> {
    if (!roomIds.length) {
      items.value = [];
      return;
    }
    const mutes = usePersonalMutesStore();
    const { data } = await api.GET("/api/plays", {
      params: { query: { limit: MAX_ITEMS, room_id: roomIds } },
    });
    if (data) {
      items.value = data.map((p: PlayOut) => ({
        kind: "play" as const,
        key: `play-${p.id}`,
        playId: p.id,
        soundId: p.sound_id,
        roomId: p.room_id,
        username: p.played_by_username,
        soundName: p.sound_display_name,
        at: p.played_at,
        muted: mutes.isMuted(p.played_by_user_id),
      }));
    }
  }

  function prependPlay(entry: PlayOut, muted = false): void {
    items.value = [
      {
        kind: "play" as const,
        key: `play-${entry.id}-${Date.now()}`,
        playId: entry.id,
        soundId: entry.sound_id,
        roomId: entry.room_id,
        username: entry.played_by_username,
        soundName: entry.sound_display_name,
        at: entry.played_at,
        muted,
      },
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependJoin(username: string): void {
    items.value = [
      {
        kind: "join" as const,
        key: `join-${username}-${Date.now()}`,
        username,
        at: new Date().toISOString(),
      },
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependLeave(username: string): void {
    items.value = [
      {
        kind: "leave" as const,
        key: `leave-${username}-${Date.now()}`,
        username,
        at: new Date().toISOString(),
      },
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependSoundEvent(
    kind: "sound_added" | "sound_updated" | "sound_removed",
    roomId: number,
    username: string,
    soundName: string,
  ): void {
    items.value = [
      {
        kind,
        key: `${kind}-${username}-${soundName}-${Date.now()}`,
        roomId,
        username,
        soundName,
        at: new Date().toISOString(),
      } as FeedItem,
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependMuteOn(username: string): void {
    items.value = [
      {
        kind: "mute_on" as const,
        key: `mute-on-${username}-${Date.now()}`,
        username,
        at: new Date().toISOString(),
      },
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependMuteOff(username: string | null): void {
    items.value = [
      {
        kind: "mute_off" as const,
        key: `mute-off-${username ?? "auto"}-${Date.now()}`,
        username,
        at: new Date().toISOString(),
      },
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependBan(
    username: string,
    active: boolean,
    by: string | null,
    durationMinutes: number | null = null,
  ): void {
    const at = new Date().toISOString();
    const item = active
      ? { kind: "ban_on" as const, key: `ban-on-${username}-${Date.now()}`, username, by, at, durationMinutes }
      : { kind: "ban_off" as const, key: `ban-off-${username}-${Date.now()}`, username, by, at };
    items.value = [item, ...items.value].slice(0, MAX_ITEMS);
  }

  function prependBadge(
    username: string,
    badgeName: string,
    tier: number,
    icon: string,
  ): void {
    items.value = [
      {
        kind: "badge_earned" as const,
        key: `badge-${username}-${badgeName}-${tier}-${Date.now()}`,
        username,
        badgeName,
        tier,
        icon,
        at: new Date().toISOString(),
      },
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependTts(roomId: number, username: string, text: string, muted: boolean): void {
    items.value = [
      {
        kind: "tts" as const,
        key: `tts-${username}-${Date.now()}`,
        roomId,
        username,
        text,
        at: new Date().toISOString(),
        muted,
      },
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependRoomMuteOn(roomId: number, username: string): void {
    items.value = [
      {
        kind: "room_mute_on" as const,
        key: `room-mute-on-${roomId}-${Date.now()}`,
        roomId,
        username,
        at: new Date().toISOString(),
      },
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependRoomMuteOff(roomId: number, username: string | null): void {
    items.value = [
      {
        kind: "room_mute_off" as const,
        key: `room-mute-off-${roomId}-${Date.now()}`,
        roomId,
        username,
        at: new Date().toISOString(),
      },
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependRoomJoined(roomId: number, username: string): void {
    items.value = [
      {
        kind: "room_joined" as const,
        key: `room-joined-${roomId}-${username}-${Date.now()}`,
        roomId,
        username,
        at: new Date().toISOString(),
      },
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependRoomLeft(roomId: number, username: string): void {
    items.value = [
      {
        kind: "room_left" as const,
        key: `room-left-${roomId}-${username}-${Date.now()}`,
        roomId,
        username,
        at: new Date().toISOString(),
      },
      ...items.value,
    ].slice(0, MAX_ITEMS);
  }

  function prependSoundAdded(roomId: number, username: string, soundName: string): void {
    prependSoundEvent("sound_added", roomId, username, soundName);
  }
  function prependSoundUpdated(roomId: number, username: string, soundName: string): void {
    prependSoundEvent("sound_updated", roomId, username, soundName);
  }
  function prependSoundRemoved(roomId: number, username: string, soundName: string): void {
    prependSoundEvent("sound_removed", roomId, username, soundName);
  }

  return {
    items,
    refresh,
    prependPlay,
    prependJoin,
    prependLeave,
    prependSoundAdded,
    prependSoundUpdated,
    prependSoundRemoved,
    prependMuteOn,
    prependMuteOff,
    prependRoomMuteOn,
    prependRoomMuteOff,
    prependRoomJoined,
    prependRoomLeft,
    prependBan,
    prependBadge,
    prependTts,
  };
});
