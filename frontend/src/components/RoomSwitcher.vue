<template>
  <a
    class="navbar-item room-switcher-trigger has-text-white"
    title="Switch or manage rooms"
    @click="open = true"
  >
    <span class="mr-2">Current room</span>
    <strong class="has-text-white room-switcher-trigger__name">{{ rooms.activeRoomName ?? "…" }}</strong>
  </a>
  <RoomSwitcherDialog v-if="open" @close="open = false" />
</template>

<script setup lang="ts">
import { ref } from "vue";
import { useRoomsStore } from "@/stores/rooms";
import RoomSwitcherDialog from "./RoomSwitcherDialog.vue";

const rooms = useRoomsStore();
const open = ref(false);
</script>

<style scoped>
.room-switcher-trigger {
  cursor: pointer;
  display: inline-flex;
  align-items: center;
}
.room-switcher-trigger__name {
  max-width: 12rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
