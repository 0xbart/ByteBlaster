import { defineStore } from "pinia";
import { ref, computed } from "vue";

import { api } from "@/api";
import type { RoomOut, RoomMembershipOut, RoomMemberOut, RoomRole } from "@/api";
import { useSoundsStore } from "@/stores/sounds";
import { useCategoriesStore } from "@/stores/categories";
import { useTagsStore } from "@/stores/tags";

const ROOM_ROLE_RANK: Record<RoomRole, number> = {
  member: 0,
  kickmaster: 1,
  mutemaster: 2,
  admin: 3,
};

interface RoomMuteState {
  active: boolean;
  by: string | null;
  at: string | null;
  expiresAt: string | null;
}

export const useRoomsStore = defineStore("rooms", () => {
  const rooms = ref<RoomOut[]>([]);
  const myMemberships = ref<RoomMembershipOut[]>([]);
  const error = ref<string | null>(null);
  // Per-room mute state, keyed by room_id — separate from the sitewide
  // global-mute store, both layers coexist (global always wins).
  const roomMutes = ref<Map<number, RoomMuteState>>(new Map());

  function isRoomMuted(roomId: number): boolean {
    return roomMutes.value.get(roomId)?.active ?? false;
  }

  function applyRoomMuteEvent(ev: {
    room_id: number;
    active: boolean;
    by: string | null;
    at?: string | null;
    expires_at?: string | null;
  }): void {
    const next = new Map(roomMutes.value);
    next.set(ev.room_id, {
      active: ev.active,
      by: ev.by,
      at: ev.at ?? null,
      expiresAt: ev.expires_at ?? null,
    });
    roomMutes.value = next;
  }

  async function setRoomMute(
    roomId: number,
    active: boolean,
    durationMinutes?: number | null,
  ): Promise<boolean> {
    const body = active
      ? { active: true, duration_minutes: durationMinutes ?? null }
      : { active: false };
    const { data, response } = await api.POST("/api/rooms/{room_id}/mute", {
      params: { path: { room_id: roomId } },
      body,
    });
    if (data) {
      applyRoomMuteEvent({
        room_id: roomId,
        active: data.active,
        by: data.by ?? null,
        at: data.at ?? null,
        expires_at: data.expires_at ?? null,
      });
      return true;
    }
    error.value = response.status === 403 ? "Room mutemaster privileges required." : "Toggle failed.";
    return false;
  }

  const activeRoomId = computed(
    () => myMemberships.value.find((m) => m.is_active)?.room_id ?? null,
  );
  const activeRoomName = computed(
    () => myMemberships.value.find((m) => m.is_active)?.room_name ?? null,
  );
  const joinedRoomIds = computed(() => new Set(myMemberships.value.map((m) => m.room_id)));
  const subscribedRooms = computed(() =>
    [...myMemberships.value].sort((a, b) => {
      if (a.is_active !== b.is_active) return a.is_active ? -1 : 1;
      return a.room_name.localeCompare(b.room_name);
    }),
  );

  function myRoleIn(roomId: number | null): RoomRole | null {
    if (roomId == null) return null;
    return (myMemberships.value.find((m) => m.room_id === roomId)?.role as RoomRole | undefined) ?? null;
  }

  function hasAtLeast(roomId: number | null, min: RoomRole): boolean {
    const role = myRoleIn(roomId);
    if (role == null) return false;
    return ROOM_ROLE_RANK[role] >= ROOM_ROLE_RANK[min];
  }

  async function refresh(): Promise<void> {
    const [r, m] = await Promise.all([api.GET("/api/rooms"), api.GET("/api/rooms/mine")]);
    if (r.data) rooms.value = r.data;
    if (m.data) myMemberships.value = m.data;
  }

  async function refreshMine(): Promise<void> {
    const { data } = await api.GET("/api/rooms/mine");
    if (data) myMemberships.value = data;
  }

  async function create(name: string): Promise<RoomOut | null> {
    const { data, response } = await api.POST("/api/rooms", { body: { name } });
    if (data) {
      rooms.value = [...rooms.value, data].sort((a, b) => a.name.localeCompare(b.name));
      await refreshMine();
      error.value = null;
      return data;
    }
    if (response.status === 409) error.value = "A room with that name already exists.";
    else if (response.status === 429) error.value = "Slow down — too many rooms created.";
    else error.value = "Create failed.";
    return null;
  }

  async function join(roomId: number): Promise<boolean> {
    const { data, response } = await api.POST("/api/rooms/{room_id}/join", {
      params: { path: { room_id: roomId } },
    });
    if (data) {
      await refreshMine();
      return true;
    }
    error.value = response.status === 403 ? "You were recently kicked from this room." : "Join failed.";
    return false;
  }

  async function leave(roomId: number): Promise<boolean> {
    const { response } = await api.POST("/api/rooms/{room_id}/leave", {
      params: { path: { room_id: roomId } },
    });
    if (response.status === 204) {
      // A full refresh (not just a local filter) so that, when this was the
      // last member and the room got deleted server-side, it also drops out
      // of the "other rooms" browse list and every other room's member_count
      // stays correct.
      await refresh();
      return true;
    }
    try {
      const body = (await response.clone().json()) as { detail?: string };
      error.value = body.detail ?? "Leave failed.";
    } catch {
      error.value = "Leave failed.";
    }
    return false;
  }

  async function activate(roomId: number): Promise<boolean> {
    const { data, response } = await api.POST("/api/rooms/{room_id}/activate", {
      params: { path: { room_id: roomId } },
    });
    if (!data) {
      error.value = "Switch failed.";
      return false;
    }
    await refreshMine();
    // Board repopulates for the new active room.
    await Promise.all([
      useSoundsStore().refresh(),
      useCategoriesStore().refresh(),
      useTagsStore().refresh(),
    ]);
    error.value = null;
    return true;
  }

  async function listMembers(roomId: number): Promise<RoomMemberOut[]> {
    const { data } = await api.GET("/api/rooms/{room_id}/members", {
      params: { path: { room_id: roomId } },
    });
    return data ?? [];
  }

  async function kick(roomId: number, userId: number): Promise<boolean> {
    const { response } = await api.POST("/api/rooms/{room_id}/members/{user_id}/kick", {
      params: { path: { room_id: roomId, user_id: userId } },
    });
    if (response.status === 204) return true;
    error.value = "Kick failed.";
    return false;
  }

  async function setRole(roomId: number, userId: number, role: RoomRole): Promise<boolean> {
    const { data, response } = await api.PATCH("/api/rooms/{room_id}/members/{user_id}", {
      params: { path: { room_id: roomId, user_id: userId } },
      body: { role },
    });
    if (data) return true;
    if (response.status === 409) error.value = "Cannot demote the only admin.";
    else error.value = "Role change failed.";
    return false;
  }

  return {
    rooms,
    myMemberships,
    error,
    activeRoomId,
    activeRoomName,
    joinedRoomIds,
    subscribedRooms,
    myRoleIn,
    hasAtLeast,
    refresh,
    refreshMine,
    create,
    join,
    leave,
    activate,
    listMembers,
    kick,
    setRole,
    roomMutes,
    isRoomMuted,
    applyRoomMuteEvent,
    setRoomMute,
  };
});
