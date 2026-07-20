import { defineStore } from "pinia";
import { ref, watch } from "vue";

const STORAGE_KEY = "byteblaster:party";

export const usePartyStore = defineStore("party", () => {
  const active = ref<boolean>(localStorage.getItem(STORAGE_KEY) === "1");

  function toggle(): void {
    active.value = !active.value;
  }

  // The html class is how page-wide party CSS hooks in — the same approach the
  // theme store uses for data-theme/data-skin. `immediate` matters because the
  // initial value comes from localStorage, so party can already be on at load.
  watch(
    active,
    (v) => {
      localStorage.setItem(STORAGE_KEY, v ? "1" : "0");
      document.documentElement.classList.toggle("party-on", v);
    },
    { immediate: true },
  );

  return { active, toggle };
});
