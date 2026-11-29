<script setup lang="ts">
import { useRouter } from 'vue-router'
import type { Listing } from '@/types'
import { useUiStore } from '@/stores/ui'

const props = withDefaults(defineProps<{ item: Listing; favorited?: boolean }>(), { favorited: false })
defineEmits<{ 'toggle-favorite': [id: number] }>()
const router = useRouter()
const ui = useUiStore()

function showOnMap() {
  router.push({ path: '/map', query: { listing: String(props.item.id) } })
}
</script>

<template>
  <article class="group overflow-hidden rounded-2xl border border-line bg-white shadow-sm transition hover:-translate-y-1 hover:shadow-xl hover:shadow-ink/10">
    <div class="relative h-44 overflow-hidden">
      <!-- placeholder gradient; swap for <img :src="item.image" class="h-full w-full object-cover"> when photos exist -->
      <div class="absolute inset-0 transition duration-500 group-hover:scale-105" :style="{ background: item.gradient }"></div>

      <span v-if="item.tour"
        class="absolute start-3 top-3 flex items-center gap-1.5 rounded-full border border-white bg-white/80 px-3 py-1 text-xs font-medium text-ink backdrop-blur-md">
        <svg class="h-3.5 w-3.5 text-brand-deep" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="8.5" /><path d="M3.5 12h17M12 3.5c2.2 2.4 3.3 5.2 3.3 8.5s-1.1 6.1-3.3 8.5c-2.2-2.4-3.3-5.2-3.3-8.5S9.8 5.9 12 3.5Z" />
        </svg>
        {{ ui.t('tourLabel') }}
      </span>

      <button type="button"
        class="absolute end-3 top-3 grid h-9 w-9 place-items-center rounded-full border border-white bg-white/90 text-brand-deep transition hover:scale-110"
        :aria-pressed="favorited" :aria-label="favorited ? ui.t('removeFavorite') : ui.t('saveFavorite')"
        @click.stop.prevent="$emit('toggle-favorite', item.id)">
        <svg class="h-[18px] w-[18px]" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"
          :fill="favorited ? 'currentColor' : 'none'" aria-hidden="true">
          <path d="M20.8 8.8c0 5.3-8.8 10.2-8.8 10.2S3.2 14.1 3.2 8.8A4.6 4.6 0 0 1 12 6.5a4.6 4.6 0 0 1 8.8 2.3Z" />
        </svg>
      </button>
      <button type="button"
        class="absolute bottom-3 end-3 grid h-9 w-9 place-items-center rounded-full border border-white bg-white/90 text-brand-deep shadow-sm transition hover:scale-110"
        :aria-label="ui.t('showOnMap')" :title="ui.t('showOnMap')" @click.stop.prevent="showOnMap">
        <svg class="h-[18px] w-[18px]" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"
          viewBox="0 0 24 24" aria-hidden="true">
          <path d="m9 18-6 3V6l6-3 6 3 6-3v15l-6 3-6-3Z" />
          <path d="M9 3v15M15 6v15" />
        </svg>
      </button>
    </div>

    <div class="p-4">
      <h3 class="truncate font-semibold text-ink">{{ item.title }}</h3>
      <p class="mt-0.5 text-sm text-muted">{{ item.city }} · {{ item.rooms }} rooms · {{ item.area }} m²</p>
      <p class="mt-3 text-lg font-semibold text-brand-deep">
        {{ item.price }} DT <span class="text-xs font-normal text-muted">/ {{ ui.t('month') }}</span>
      </p>
    </div>
  </article>
</template>