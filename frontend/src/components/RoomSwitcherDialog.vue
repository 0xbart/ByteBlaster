<template>
  <div class="modal is-active">
    <div class="modal-background" @click="emit('close')" />
    <div class="modal-card">
      <header class="modal-card-head">
        <p class="modal-card-title">Change active room</p>
        <button class="delete" aria-label="close" @click="emit('close')" />
      </header>
      <section class="modal-card-body">
        <p class="menu-label">My rooms</p>
        <ul class="room-list">
          <li
            v-for="m in rooms.subscribedRooms"
            :key="m.room_id"
            class="room-row"
            :class="{ 'is-active': m.is_active }"
          >
            <a class="room-row__name" @click="switchTo(m.room_id)">
              <b-icon
                :icon="m.is_active ? 'circle-check' : 'circle'"
                pack="fas"
                size="is-small"
                class="mr-2"
              />
              {{ m.room_name }}
              <span v-if="m.role !== 'member'" class="tag is-small ml-2">{{ m.role }}</span>
            </a>
            <span class="room-row__count" :title="`${memberCount(m.room_id)} member(s)`">
              <b-icon icon="users" pack="fas" size="is-small" class="mr-1" />
              {{ memberCount(m.room_id) }}
            </span>
            <a
              v-if="m.room_name !== 'General'"
              class="room-row__leave"
              title="Leave room"
              @click="leaveRoom(m.room_id, m.room_name)"
            >
              <b-icon icon="right-from-bracket" pack="fas" size="is-small" />
            </a>
          </li>
        </ul>

        <hr class="room-divider" />
        <p class="menu-label">Other rooms</p>
        <ul class="room-list">
          <li v-for="r in otherRooms" :key="r.id" class="room-row">
            <span class="room-row__name">{{ r.name }}</span>
            <span class="room-row__count" :title="`${r.member_count} member(s)`">
              <b-icon icon="users" pack="fas" size="is-small" class="mr-1" />
              {{ r.member_count }}
            </span>
            <a class="room-row__join" title="Join room" @click="joinAndSwitch(r.id)">
              <b-icon icon="right-to-bracket" pack="fas" size="is-small" />
            </a>
          </li>
          <li v-if="!otherRooms.length" class="has-text-grey is-size-7">No other rooms yet.</li>
        </ul>

        <hr class="room-divider" />
        <p class="menu-label">Create room</p>
        <b-field grouped>
          <b-input
            v-model="newRoomName"
            size="is-small"
            placeholder="New room name…"
            maxlength="20"
            expanded
            @keyup.enter="createRoom"
          />
          <p class="control">
            <b-button size="is-small" type="is-primary" icon-left="plus" icon-pack="fas" @click="createRoom">
              Create
            </b-button>
          </p>
        </b-field>
        <p v-if="rooms.error" class="has-text-danger">{{ rooms.error }}</p>
      </section>
      <footer class="modal-card-foot">
        <b-button @click="emit('close')">Close</b-button>
      </footer>
    </div>
  </div>

  <ConfirmDialog
    v-if="leaveTarget"
    title="Delete room?"
    :message="`Are you sure you want to leave '${leaveTarget.name}'? You are the last member — the room and all its sounds will be permanently deleted.`"
    confirm-label="Delete room"
    @confirm="confirmLeave"
    @close="leaveTarget = null"
  />
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoomsStore } from "@/stores/rooms";
import { useEscapeClose } from "@/composables/useEscapeClose";
import ConfirmDialog from "./ConfirmDialog.vue";

const emit = defineEmits<(e: "close") => void>();
useEscapeClose(() => emit("close"));

const rooms = useRoomsStore();
const newRoomName = ref("");
const leaveTarget = ref<{ id: number; name: string } | null>(null);

const otherRooms = computed(() => rooms.rooms.filter((r) => !rooms.joinedRoomIds.has(r.id)));

function memberCount(roomId: number): number {
  return rooms.rooms.find((r) => r.id === roomId)?.member_count ?? 0;
}

async function switchTo(roomId: number): Promise<void> {
  if (roomId === rooms.activeRoomId) return;
  await rooms.activate(roomId);
}

async function joinAndSwitch(roomId: number): Promise<void> {
  const ok = await rooms.join(roomId);
  if (ok) await rooms.activate(roomId);
}

async function leaveRoom(roomId: number, roomName: string): Promise<void> {
  // Leaving as the last member permanently deletes the room (and its
  // sounds) server-side — confirm that destructive case explicitly instead
  // of just letting it happen on a stray click.
  if (memberCount(roomId) <= 1) {
    leaveTarget.value = { id: roomId, name: roomName };
    return;
  }
  await rooms.leave(roomId);
}

async function confirmLeave(): Promise<void> {
  if (!leaveTarget.value) return;
  await rooms.leave(leaveTarget.value.id);
  leaveTarget.value = null;
}

async function createRoom(): Promise<void> {
  const name = newRoomName.value.trim();
  if (!name) return;
  const room = await rooms.create(name);
  if (room) {
    newRoomName.value = "";
    await rooms.activate(room.id);
  }
}
</script>

<style scoped>
.menu-label {
  font-size: 0.75rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--bulma-text-weak, #7a7a7a);
  margin: 0.75rem 0 0.35rem;
}
.menu-label:first-child {
  margin-top: 0;
}
.room-divider {
  margin: 0.75rem 0 0;
  border: none;
  border-top: 1px solid var(--bulma-border, #ededed);
}
.room-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.room-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.4rem 0.5rem;
  border-radius: 4px;
}
.room-row:hover {
  background: var(--bulma-scheme-main-bis, #f5f5f5);
}
.room-row__name {
  cursor: pointer;
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.room-row__count {
  flex: 0 0 auto;
  color: var(--bulma-text-weak, #7a7a7a);
  font-size: 0.85rem;
  white-space: nowrap;
}
.room-row__leave,
.room-row__join {
  cursor: pointer;
  flex: 0 0 auto;
  color: var(--bulma-text-weak, #7a7a7a);
}
.room-row__leave:hover {
  color: hsl(348, 86%, 51%);
}
.room-row__join:hover {
  color: hsl(204, 86%, 45%);
}
</style>
