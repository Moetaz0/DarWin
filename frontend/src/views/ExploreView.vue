<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import ListingCard from '@/components/ListingCard.vue'
import { sampleListings } from '@/lib/sample'
import { useUiStore } from '@/stores/ui'
import api from '@/lib/api'
import type { Building } from '@/types'

type Sort = 'relevance' | 'price-asc' | 'price-desc' | 'area-desc'

const PRICE_MAX = 3000
const roomOptions = [0, 1, 2, 3, 4]

const route = useRoute()
const ui = useUiStore()
const q = ref(String(route.query.q ?? ''))
const city = ref('')
const minRooms = ref(0)
const maxPrice = ref(PRICE_MAX)
const tourOnly = ref(false)
const sort = ref<Sort>('relevance')
const activeId = ref<number | null>(null)
const favorites = ref<Set<number>>(new Set())
const focusedBuilding = ref<Building | null>(null)
const focusedBuildingLoading = ref(false)

const cities = computed(() => [...new Set(sampleListings.map((l) => l.city))].sort())

// 1. Filters that do not depend on the map
const matches = computed(() => {
  const term = q.value.trim().toLowerCase()
  return sampleListings.filter((l) =>
    (!term || `${l.title} ${l.city}`.toLowerCase().includes(term)) &&
    (!city.value || l.city === city.value) &&
    l.rooms >= minRooms.value &&
    l.price <= maxPrice.value &&
    (!tourOnly.value || l.tour))
})

const results = computed(() => {
  const list = [...matches.value]
  if (sort.value === 'price-asc') list.sort((a, b) => a.price - b.price)
  if (sort.value === 'price-desc') list.sort((a, b) => b.price - a.price)
  if (sort.value === 'area-desc') list.sort((a, b) => b.area - a.area)
  return list
})

const activeFilters = computed(() =>
  [q.value.trim(), city.value, minRooms.value > 0, maxPrice.value < PRICE_MAX, tourOnly.value].filter(Boolean).length)

function reset() {
  q.value = ''; city.value = ''; minRooms.value = 0; maxPrice.value = PRICE_MAX; tourOnly.value = false; sort.value = 'relevance'
}

function toggleFavorite(id: number) {
  const next = new Set(favorites.value)
  if (!next.delete(id)) next.add(id)
  favorites.value = next
}

async function loadFocusedBuilding() {
  const buildingId = Number(route.query.building)
  if (!Number.isInteger(buildingId) || buildingId < 1) return
  focusedBuildingLoading.value = true
  try {
    const response = await api.get<Building>(`/buildings/${buildingId}/`)
    focusedBuilding.value = response.data
  } catch {
    focusedBuilding.value = null
  } finally {
    focusedBuildingLoading.value = false
  }
}

onMounted(loadFocusedBuilding)

// ---- Shared look ----
const control = 'rounded-2xl border border-line bg-mist px-4 py-3 text-sm text-ink outline-none transition focus:border-brand-deep focus:bg-white focus:ring-4 focus:ring-brand-deep/10'
const track = 'relative h-6 w-11 shrink-0 rounded-full bg-line transition peer-checked:bg-brand-deep peer-focus-visible:ring-4 peer-focus-visible:ring-brand-deep/20 after:absolute after:start-0.5 after:top-0.5 after:h-5 after:w-5 after:rounded-full after:bg-white after:shadow after:transition peer-checked:after:translate-x-5 rtl:peer-checked:after:-translate-x-5'
</script>

<template>
  <section class="bg-mist py-10">
    <div class="mx-auto max-w-7xl px-5">
      <p class="eyebrow text-brand-deep">{{ ui.t('explore') }}</p>
      <h1 class="mt-2 text-3xl font-semibold tracking-tight text-ink md:text-4xl">{{ ui.t('explorePageTitle') }}</h1>
      <RouterLink
        to="/similar-homes"
        class="mt-4 inline-flex rounded-full border border-brand-deep px-5 py-2.5 text-sm font-semibold text-brand-deep transition hover:bg-brand-deep hover:text-white"
      >
        {{ ui.t('visualSearch') }}
      </RouterLink>

      <article
        v-if="focusedBuildingLoading"
        class="mt-6 rounded-3xl border border-line bg-white p-6 text-sm text-muted"
        role="status"
      >
        {{ ui.t('assistantLoadingRecommendation') }}
      </article>
      <article
        v-else-if="focusedBuilding"
        class="mt-6 grid overflow-hidden rounded-3xl border border-line bg-white shadow-sm sm:grid-cols-[12rem_1fr]"
      >
        <img
          v-if="focusedBuilding.cover_photo?.url"
          :src="focusedBuilding.cover_photo.url"
          :alt="focusedBuilding.title"
          class="h-44 w-full object-cover sm:h-full"
        />
        <div v-else class="grid h-44 place-items-center bg-tint/40 text-brand-deep sm:h-full">
          <svg viewBox="0 0 24 24" class="size-10 fill-none stroke-current" stroke-width="1.5" aria-hidden="true">
            <path d="M3 21V8l9-5 9 5v13M7 21v-8h10v8M9 9h.01M15 9h.01" />
          </svg>
        </div>
        <div class="p-5 sm:p-6">
          <p class="text-xs font-semibold uppercase tracking-[0.16em] text-brand-deep">
            {{ ui.t('assistantRecommendedBuilding') }}
          </p>
          <h2 class="mt-2 text-xl font-semibold text-ink">{{ focusedBuilding.title }}</h2>
          <p class="mt-1 text-sm text-muted">{{ focusedBuilding.address }}</p>
          <p v-if="focusedBuilding.description" class="mt-3 max-w-2xl line-clamp-3 text-sm leading-6 text-muted">
            {{ focusedBuilding.description }}
          </p>
        </div>
      </article>

      <div class="keep-dark mt-6 rounded-3xl border border-line bg-white p-3 shadow-sm md:p-4" role="search">
        <div class="flex flex-col gap-3 md:flex-row">
          <label class="relative flex-1">
            <span class="sr-only">{{ ui.t('searchHomes') }}</span>
            <svg class="pointer-events-none absolute start-4 top-1/2 h-5 w-5 -translate-y-1/2 text-muted" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="11" cy="11" r="6.5" /><path d="m16 16 4.5 4.5" />
            </svg>
            <input v-model="q" type="search" :placeholder="ui.t('searchPlaceholder')" :class="[control, 'w-full ps-11 placeholder:text-muted']" />
          </label>
          <select v-model="city" aria-label="City" :class="control">
            <option value="">{{ ui.t('allCities') }}</option>
            <option v-for="c in cities" :key="c" :value="c">{{ c }}</option>
          </select>
          <select v-model="sort" aria-label="Sort by" :class="control">
            <option value="relevance">{{ ui.t('sortFeatured') }}</option>
            <option value="price-asc">{{ ui.t('priceLowHigh') }}</option>
            <option value="price-desc">{{ ui.t('priceHighLow') }}</option>
            <option value="area-desc">{{ ui.t('largestFirst') }}</option>
          </select>
        </div>

        <div class="mt-3 flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-line pt-3 text-sm">
          <div class="flex items-center gap-2">
            <span class="text-muted">{{ ui.t('rooms') }}</span>
            <div role="group" aria-label="Minimum rooms" class="flex gap-1 rounded-full bg-mist p-1">
              <button v-for="n in roomOptions" :key="n" type="button" :aria-pressed="minRooms === n"
                class="rounded-full px-3 py-1 text-xs font-medium transition"
                :class="minRooms === n ? 'bg-ink text-white' : 'text-muted hover:text-ink'" @click="minRooms = n">
                {{ n === 0 ? ui.t('any') : `${n}+` }}
              </button>
            </div>
          </div>

          <label class="flex items-center gap-3 text-ink">
            <span class="text-muted">{{ ui.t('maxPrice') }}</span>
            <input v-model.number="maxPrice" type="range" min="300" :max="PRICE_MAX" step="100" class="w-32 accent-brand-deep" aria-label="Maximum price per month" />
            <span class="w-20 font-medium tabular-nums">{{ maxPrice }} DT</span>
          </label>

          <label class="flex cursor-pointer items-center gap-2 text-ink">
            <input v-model="tourOnly" type="checkbox" class="peer sr-only" />
            <span :class="track"></span>
            {{ ui.t('tourOnly') }}
          </label>

          <button v-if="activeFilters" type="button" class="ms-auto text-sm font-semibold text-brand-deep hover:underline" @click="reset">
            {{ ui.t('resetFilters') }} ({{ activeFilters }})
          </button>
        </div>
      </div>

      <div class="mt-6">
        <p class="mb-4 text-sm text-muted" aria-live="polite">
          <span class="font-semibold text-ink">{{ results.length }}</span> {{ results.length === 1 ? ui.t('home') : ui.t('homes') }}
        </p>

        <div v-if="results.length" class="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          <div v-for="l in results" :key="l.id" class="rounded-2xl transition"
            :class="activeId === l.id ? 'ring-2 ring-brand-deep ring-offset-2 ring-offset-mist' : ''"
            @mouseenter="activeId = l.id" @mouseleave="activeId = null">
            <ListingCard :item="l" :favorited="favorites.has(l.id)" @toggle-favorite="toggleFavorite" />
          </div>
        </div>

        <div v-else class="rounded-3xl border border-dashed border-line bg-white p-10 text-center">
          <p class="font-semibold text-ink">{{ ui.t('noHomes') }}</p>
          <p class="mt-1 text-sm text-muted">{{ ui.t('tryHigherPrice') }}</p>
          <button type="button" class="mt-5 rounded-full border border-line px-5 py-2 text-sm font-medium text-ink transition hover:border-brand-deep hover:text-brand-deep" @click="reset">
            {{ ui.t('resetFilters') }}
          </button>
        </div>
      </div>
    </div>
  </section>
</template>