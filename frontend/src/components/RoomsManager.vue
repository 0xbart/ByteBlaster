<template>
  <div>
    <div class="is-flex is-align-items-center is-justify-content-space-between mb-3">
      <h3 class="title is-5 mb-0">Rooms</h3>
      <b-button
        v-if="canManage"
        size="is-small"
        :type="roomMuted ? 'is-danger' : 'is-warning'"
        icon-left="gavel"
        icon-pack="fas"
        :disabled="!canMute"
        @click="toggleRoomMute"
      >
        {{ roomMuted ? "Lift room mute" : "Mute this room" }}
      </b-button>
    </div>

    <b-field label="Managing room">
      <b-select v-model.number="selectedRoomId" @update:model-value="loadMembers">
        <option v-for="r in rooms.rooms" :key="r.id" :value="r.id">
          {{ r.name }} ({{ r.member_count }})
        </option>
      </b-select>
    </b-field>

    <table class="table is-fullwidth is-striped">
      <thead>
        <tr>
          <th>User</th>
          <th>Role</th>
          <th>Joined</th>
          <th class="has-text-right">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="m in members" :key="m.user_id">
          <td>{{ m.username }}</td>
          <td>
            <b-select
              v-if="canManage"
              size="is-small"
              :model-value="m.role"
              @update:model-value="(role: string) => changeRole(m, role)"
            >
              <option value="member">member</option>
              <option value="kickmaster">kickmaster</option>
              <option value="mutemaster">mutemaster</option>
              <option value="admin">admin</option>
            </b-select>
            <span v-else class="tag">{{ m.role }}</span>
          </td>
          <td>{{ new Date(m.joined_at).toLocaleString() }}</td>
          <td class="has-text-right">
            <b-button
              v-if="canKick"
              size="is-small"
              type="is-danger"
              icon-left="user-slash"
              icon-pack="fas"
              @click="kickMember(m)"
            >
              Kick
            </b-button>
          </td>
        </tr>
        <tr v-if="!members.length">
          <td colspan="4" class="has-text-grey has-text-centered">No members.</td>
        </tr>
      </tbody>
    </table>
    <p v-if="rooms.error" class="has-text-danger">{{ rooms.error }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { storeToRefs } from "pinia";
import { useRoomsStore } from "@/stores/rooms";
import { useUserStore } from "@/stores/user";
import type { RoomMemberOut } from "@/api";

const rooms = useRoomsStore();
const { isSuperadmin } = storeToRefs(useUserStore());

const selectedRoomId = ref<number | null>(rooms.activeRoomId);
const members = ref<RoomMemberOut[]>([]);

const canManage = computed(
  () => isSuperadmin.value || rooms.hasAtLeast(selectedRoomId.value, "admin"),
);
const canMute = computed(
  () => isSuperadmin.value || rooms.hasAtLeast(selectedRoomId.value, "mutemaster"),
);
const canKick = computed(
  () => isSuperadmin.value || rooms.hasAtLeast(selectedRoomId.value, "kickmaster"),
);
const roomMuted = computed(() =>
  selectedRoomId.value != null ? rooms.isRoomMuted(selectedRoomId.value) : false,
);

async function loadMembers(): Promise<void> {
  if (selectedRoomId.value == null) return;
  members.value = await rooms.listMembers(selectedRoomId.value);
}

async function changeRole(m: RoomMemberOut, role: string): Promise<void> {
  if (selectedRoomId.value == null) return;
  const ok = await rooms.setRole(selectedRoomId.value, m.user_id, role as never);
  if (ok) await loadMembers();
}

async function kickMember(m: RoomMemberOut): Promise<void> {
  if (selectedRoomId.value == null) return;
  const ok = await rooms.kick(selectedRoomId.value, m.user_id);
  if (ok) await loadMembers();
}

async function toggleRoomMute(): Promise<void> {
  if (selectedRoomId.value == null) return;
  await rooms.setRoomMute(selectedRoomId.value, !roomMuted.value, roomMuted.value ? null : 2);
}

watch(
  () => rooms.rooms.length,
  () => {
    if (selectedRoomId.value == null && rooms.rooms.length) {
      selectedRoomId.value = rooms.activeRoomId ?? rooms.rooms[0].id;
      void loadMembers();
    }
  },
);

onMounted(() => {
  if (!rooms.rooms.length) void rooms.refresh();
  void loadMembers();
});
</script>
