<template>
  <div>
    <div class="is-flex is-align-items-center is-justify-content-space-between mb-3">
      <h3 class="title is-5 mb-0">Sounds</h3>
      <b-button
        type="is-warning"
        size="is-small"
        icon-left="broom"
        :disabled="!sounds.playCountsLoaded || !isAdmin"
        @click="openCleanup"
      >
        Cleanup sounds
      </b-button>
    </div>
    <b-input
      v-model="filter"
      placeholder="Search by name, uploader, or tag"
      icon="magnify"
      clearable
      class="mb-3"
    />
    <table class="table is-fullwidth is-striped is-hoverable">
      <thead>
        <tr>
          <th class="is-clickable" @click="toggleSort('name')">
            Name<span v-if="sortKey === 'name'">{{ sortArrow }}</span>
          </th>
          <th class="is-clickable has-text-right" @click="toggleSort('plays')">
            Plays<span v-if="sortKey === 'plays'">{{ sortArrow }}</span>
          </th>
          <th class="is-clickable" @click="toggleSort('uploader')">
            Uploader<span v-if="sortKey === 'uploader'">{{ sortArrow }}</span>
          </th>
          <th>Tags</th>
          <th class="has-text-right">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="s in filtered" :key="s.id">
          <td>
            {{ s.display_name }}
            <span v-if="s.category_name" class="tag is-info is-light ml-2">
              {{ s.category_name }}
            </span>
          </td>
          <td class="has-text-right">
            <span :class="playsOf(s) === 0 ? 'has-text-danger has-text-weight-bold' : ''">
              {{ playsOf(s) }}
            </span>
          </td>
          <td>{{ s.uploader_username }}</td>
          <td>
            <b-taglist v-if="s.tags.length">
              <b-tag v-for="t in s.tags" :key="t" type="is-light">#{{ t }}</b-tag>
            </b-taglist>
            <span v-else class="has-text-grey-light">—</span>
          </td>
          <td class="has-text-right">
            <b-button
              size="is-small"
              type="is-info"
              icon-left="pencil"
              class="mr-2"
              @click="editing = s"
            >
              Edit
            </b-button>
            <b-button
              size="is-small"
              type="is-danger"
              icon-left="delete"
              @click="deleting = s"
            >
              Delete
            </b-button>
          </td>
        </tr>
        <tr v-if="!filtered.length">
          <td colspan="5" class="has-text-centered has-text-grey py-4">
            No sounds match.
          </td>
        </tr>
      </tbody>
    </table>

    <EditSoundDialog v-if="editing" :sound="editing" @close="editing = null" />
    <ConfirmDialog
      v-if="cleanupOpen"
      title="Cleanup sounds"
      :message="cleanupMessage"
      :confirm-label="`Delete ${neverPlayed.length} sounds`"
      :confirm-disabled="!neverPlayed.length"
      @confirm="confirmCleanup"
      @close="cleanupOpen = false"
    />
    <ConfirmDialog
      v-if="deleting"
      title="Delete sound"
      :message="`Delete '${deleting.display_name}'? This cannot be undone.`"
      @confirm="confirmDelete"
      @close="deleting = null"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import EditSoundDialog from "./EditSoundDialog.vue";
import ConfirmDialog from "./ConfirmDialog.vue";
import { storeToRefs } from "pinia";
import { useSoundsStore } from "@/stores/sounds";
import { useUserStore } from "@/stores/user";
import type { SoundOut } from "@/api";

const sounds = useSoundsStore();
// The Sounds tab is already admin-gated in AdminPanel; this is a second layer
// so bulk delete can never fire from a non-admin session.
const { isAdmin } = storeToRefs(useUserStore());
const filter = ref("");
const editing = ref<SoundOut | null>(null);
const deleting = ref<SoundOut | null>(null);

type SortKey = "name" | "plays" | "uploader";
const sortKey = ref<SortKey>("name");
// Ascending by default for both: A-Z for names, least-played first for plays
// (the whole point is surfacing sounds nobody plays so they can be pruned).
const sortAsc = ref(true);
const sortArrow = computed(() => (sortAsc.value ? " ▲" : " ▼"));

function toggleSort(key: SortKey): void {
  if (sortKey.value === key) sortAsc.value = !sortAsc.value;
  else {
    sortKey.value = key;
    sortAsc.value = true;
  }
}

function playsOf(s: SoundOut): number {
  return sounds.playCounts.get(s.id) ?? 0;
}

onMounted(() => {
  if (!sounds.sounds.length) void sounds.refresh();
  void sounds.fetchPlayCounts();
});

// Every sort falls back to display_name so the order stays stable when the
// primary key ties (same play count, same uploader).
const COMPARATORS: Record<SortKey, (a: SoundOut, b: SoundOut) => number> = {
  name: (a, b) => a.display_name.localeCompare(b.display_name),
  plays: (a, b) => playsOf(a) - playsOf(b),
  uploader: (a, b) => a.uploader_username.localeCompare(b.uploader_username),
};

const sorted = computed<SoundOut[]>(() => {
  const cmp = COMPARATORS[sortKey.value];
  const dir = sortAsc.value ? 1 : -1;
  return [...sounds.sounds].sort(
    (a, b) => dir * cmp(a, b) || a.display_name.localeCompare(b.display_name),
  );
});

const filtered = computed<SoundOut[]>(() => {
  const f = filter.value.trim().toLowerCase();
  const list = sorted.value;
  if (!f) return list;
  return list.filter(
    (s) =>
      s.display_name.toLowerCase().includes(f) ||
      s.uploader_username.toLowerCase().includes(f) ||
      s.tags.some((t) => t.toLowerCase().includes(f)) ||
      (s.category_name?.toLowerCase().includes(f) ?? false),
  );
});

const cleanupOpen = ref(false);

const neverPlayed = computed<SoundOut[]>(() =>
  sounds.playCountsLoaded ? sounds.sounds.filter((s) => playsOf(s) === 0) : [],
);

const cleanupMessage = computed(() =>
  neverPlayed.value.length
    ? `This deletes every sound that has never been played — ${neverPlayed.value.length} of ${sounds.sounds.length}. This cannot be undone.`
    : "Every sound has been played at least once. Nothing to clean up.",
);

async function openCleanup(): Promise<void> {
  if (!isAdmin.value) return;
  // Counts are a snapshot from mount; refresh before deleting so a sound
  // played in the meantime isn't wrongly treated as never played.
  if (!(await sounds.fetchPlayCounts())) return;
  cleanupOpen.value = true;
}

async function confirmCleanup(): Promise<void> {
  // Sequential, not Promise.all: a bulk parallel burst against the per-sound
  // DELETE endpoint is needless load, and sequential lets a failure stop early.
  const doomed = [...neverPlayed.value]; // snapshot: the computed shrinks as we delete
  for (const s of doomed) {
    if (!(await sounds.remove(s.id))) break;
  }
  void sounds.fetchPlayCounts();
}

async function confirmDelete(): Promise<void> {
  const s = deleting.value;
  if (!s) return;
  await sounds.remove(s.id);
}
</script>
