<template>
  <div class="admin-panel">
    <h2 class="title is-4">Admin</h2>
    <b-tabs v-model="activeTab">
      <b-tab-item label="Users" value="users">
        <UsersTable />
      </b-tab-item>
      <b-tab-item v-if="canManageActiveRoom" label="Categories" value="categories">
        <CategoriesManager />
      </b-tab-item>
      <b-tab-item v-if="canManageActiveRoom" label="Tags" value="tags">
        <TagsManager />
      </b-tab-item>
      <b-tab-item v-if="canManageActiveRoom" label="Sounds" value="sounds">
        <SoundsManager />
      </b-tab-item>
      <b-tab-item v-if="isAdmin || hasAnyRoomRole" label="Rooms" value="rooms">
        <RoomsManager />
      </b-tab-item>
      <b-tab-item v-if="isAdmin" label="Events" value="event-sounds">
        <EventSoundsManager />
      </b-tab-item>
    </b-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { storeToRefs } from "pinia";
import { computed } from "vue";
import UsersTable from "./UsersTable.vue";
import CategoriesManager from "./CategoriesManager.vue";
import TagsManager from "./TagsManager.vue";
import SoundsManager from "./SoundsManager.vue";
import EventSoundsManager from "./EventSoundsManager.vue";
import RoomsManager from "./RoomsManager.vue";
import { useUserStore } from "@/stores/user";
import { useRoomsStore } from "@/stores/rooms";

const { isAdmin } = storeToRefs(useUserStore());
const rooms = useRoomsStore();
const activeTab = ref("users");

// A room admin who isn't a global admin can still manage their own room's
// categories/tags/sounds — these are inherently room-scoped now regardless
// of who's allowed to open the tab.
const canManageActiveRoom = computed(
  () => isAdmin.value || rooms.hasAtLeast(rooms.activeRoomId, "admin"),
);
const hasAnyRoomRole = computed(() =>
  rooms.myMemberships.some((m) => m.role !== "member"),
);
</script>

<style scoped>
.admin-panel {
  background: var(--bulma-scheme-main-bis, white);
  border-radius: 8px;
  padding: 1.5rem;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
}
</style>
