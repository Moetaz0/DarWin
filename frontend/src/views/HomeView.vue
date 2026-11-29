<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import ListingCard from '@/components/ListingCard.vue'
import { sampleListings } from '@/lib/sample'
import { useUiStore } from '@/stores/ui'

const router = useRouter()
const ui = useUiStore()
const q = ref('')
const mode = ref<'rent' | 'sale'>('rent')
const modes = [
  { value: 'rent', key: 'rent' },
  { value: 'sale', key: 'buy' },
] as const
const cities = ['Tunis', 'La Marsa', 'Sousse', 'Hammamet']

const go = (query: Record<string, string>) => router.push({ path: '/explore', query })
const search = () => go({ q: q.value, type: mode.value })   // "type" is for the listings API later

const steps = [
  { n: '01', title: 'sayWhatYouWant', text: 'sayWhatYouWantText' },
  { n: '02', title: 'walkThroughIt', text: 'walkThroughItText' },
  { n: '03', title: 'askWhoLivesThere', text: 'askWhoLivesThereText' },
]

const features = [
  { title: 'immersiveTours', text: 'immersiveToursText', d: 'M3.5 12a8.5 8.5 0 1 0 17 0a8.5 8.5 0 1 0-17 0M3.5 12h17M12 3.5c2.2 2.4 3.3 5.2 3.3 8.5s-1.1 6.1-3.3 8.5c-2.2-2.4-3.3-5.2-3.3-8.5S9.8 5.9 12 3.5Z' },
  { title: 'aiSearch', text: 'aiSearchText', d: 'm12 3 1.3 4.7L18 9l-4.7 1.3L12 15l-1.3-4.7L6 9l4.7-1.3L12 3ZM19 15l.6 2.4L22 18l-2.4.6L19 21l-.6-2.4L16 18l2.4-.6L19 15Z' },
  { title: 'personalMatches', text: 'personalMatchesText', d: 'M20.8 8.8c0 5.3-8.8 10.2-8.8 10.2S3.2 14.1 3.2 8.8A4.6 4.6 0 0 1 12 6.5a4.6 4.6 0 0 1 8.8 2.3Z' },
  { title: 'verifiedPhotos', text: 'verifiedPhotosText', d: 'M12 3 20 6v5.5c0 4.7-3.2 7.8-8 9.5-4.8-1.7-8-4.8-8-9.5V6l8-3ZM8.5 12l2.2 2.2 4.8-4.8' },
  { title: 'askNeighbor', text: 'askNeighborText', d: 'M20 11.5a7.5 7.5 0 0 1-8 7.5 8.8 8.8 0 0 1-3.2-.6L4 20l1.6-4A7.2 7.2 0 0 1 4 11.5 7.5 7.5 0 0 1 12 4a7.5 7.5 0 0 1 8 7.5Z' },
  { title: 'inYourLanguage', text: 'inYourLanguageText', d: 'M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11ZM12 12.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4Z' },
]
</script>

<template>
  <div class="home-page">
  <!-- 1. Hero: light, Swiss grid, glass chip, arch-shaped doorway -->
  <section class="bg-mist">
    <div class="mx-auto grid max-w-7xl items-center gap-14 px-5 py-16 lg:grid-cols-12 lg:py-24">
      <div class="lg:col-span-7">
        <p class="eyebrow text-brand-deep">{{ ui.t('discoverLive') }}</p>
        <h1 class="mt-5 text-5xl font-semibold leading-[1.05] tracking-tight text-ink md:text-6xl lg:text-7xl">
          {{ ui.t('heroTitle') }} <span class="text-brand-deep">{{ ui.t('heroTitleAccent') }}</span>
        </h1>
        <p class="mt-6 max-w-lg text-base leading-7 text-muted md:text-lg">
          {{ ui.t('heroSubtitle') }}
        </p>

        <!-- keep-dark: the Rent pill and Search button have white text on a dark fill -->
        <form class="keep-dark mt-9 max-w-2xl rounded-3xl border border-line bg-white p-2 shadow-xl shadow-ink/10" @submit.prevent="search">
          <div class="flex gap-1 p-1 text-sm">
            <button v-for="m in modes" :key="m.value" type="button" class="rounded-full px-4 py-1.5 transition"
              :class="mode === m.value ? 'bg-ink text-white' : 'text-muted hover:text-ink'" @click="mode = m.value">
              {{ ui.t(m.key) }}
            </button>
          </div>
          <div class="flex items-center">
            <svg class="ms-3 h-5 w-5 shrink-0 text-muted" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="11" cy="11" r="6.5" /><path d="m16 16 4.5 4.5" />
            </svg>
            <input v-model="q" class="min-w-0 flex-1 bg-transparent px-3 py-3.5 text-sm text-ink outline-none placeholder:text-muted md:px-4"
              :placeholder="ui.t('searchPlaceholder')" :aria-label="ui.t('searchHomes')" />
            <button class="grid h-12 shrink-0 place-items-center rounded-2xl bg-brand-deep px-4 text-white transition hover:brightness-110 md:px-6" aria-label="Search">
              <span class="hidden text-sm font-semibold md:inline">{{ ui.t('searchHomes') }}</span>
              <svg class="h-5 w-5 md:hidden rtl:rotate-180" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h13m-5-5 5 5-5 5" /></svg>
            </button>
          </div>
        </form>

        <div class="mt-5 flex flex-wrap items-center gap-2 text-xs text-muted">
          <span class="me-1">{{ ui.t('popular') }}</span>
          <button v-for="c in cities" :key="c" type="button"
            class="rounded-full border border-line bg-white px-3 py-1 transition hover:border-brand-deep hover:text-brand-deep" @click="go({ q: c })">{{ c }}</button>
        </div>
      </div>

      <div class="relative mx-auto w-full max-w-sm lg:col-span-5">
        <!-- To use a photo instead: <img src="/hero.jpg" alt="" class="aspect-[4/5] w-full rounded-t-full rounded-b-3xl object-cover" /> -->
        <svg class="w-full" viewBox="0 0 340 430" role="img" aria-label="Arched doorway illustration">
          <path d="M0 430V170A170 170 0 0 1 340 170V430Z" fill="#d6e3f5" />
          <path d="M120 430V310a50 50 0 0 1 100 0V430Z" fill="#1d4e9e" />
          <circle cx="196" cy="372" r="4" fill="#e3a72f" />
          <rect x="48" y="262" width="52" height="52" rx="10" fill="#fff" />
          <rect x="240" y="262" width="52" height="52" rx="10" fill="#fff" />
        </svg>
        <div class="absolute -start-4 bottom-24 flex items-center gap-3 rounded-2xl border border-white bg-white/70 px-4 py-3 shadow-lg shadow-ink/10 backdrop-blur-xl md:-start-10">
          <span class="grid h-9 w-9 place-items-center rounded-full bg-brand-deep text-[11px] font-bold text-white">360°</span>
          <div><p class="text-sm font-semibold text-ink">{{ ui.t('virtualTour') }}</p><p class="text-xs text-muted">{{ ui.t('walkBeforeVisit') }}</p></div>
        </div>
      </div>
    </div>
  </section>

  <!-- 2. How it works: Swiss grid with hairline dividers -->
  <section class="border-y border-line bg-white">
    <div class="mx-auto grid max-w-7xl gap-10 px-5 py-20 lg:grid-cols-12">
      <div class="lg:col-span-4">
        <p class="eyebrow text-brand-deep">{{ ui.t('howItWorks') }}</p>
        <h2 class="mt-3 text-3xl font-semibold tracking-tight text-ink md:text-4xl">{{ ui.t('threeSteps') }}</h2>
      </div>
      <ol class="grid gap-px overflow-hidden rounded-3xl border border-line bg-line sm:grid-cols-3 lg:col-span-8">
        <li v-for="s in steps" :key="s.n" class="bg-white p-6">
          <span class="text-sm font-semibold text-brand-deep">{{ s.n }}</span>
          <h3 class="mt-6 text-lg font-medium text-ink">{{ ui.t(s.title) }}</h3>
          <p class="mt-2 text-sm leading-6 text-muted">{{ ui.t(s.text) }}</p>
        </li>
      </ol>
    </div>
  </section>

  <!-- 3. Featured homes -->
  <section class="bg-mist py-20">
    <div class="mx-auto max-w-7xl px-5">
      <div class="flex items-end justify-between gap-6">
        <div>
          <p class="eyebrow text-brand-deep">{{ ui.t('curatedForYou') }}</p>
          <h2 class="mt-3 text-3xl font-semibold tracking-tight text-ink md:text-4xl">{{ ui.t('moreThanListings') }}</h2>
          <p class="mt-3 max-w-md text-muted">{{ ui.t('handpickedHomes') }}</p>
        </div>
        <RouterLink to="/explore" class="hidden shrink-0 items-center gap-2 text-sm font-semibold text-brand-deep transition hover:gap-3 md:flex">
          {{ ui.t('exploreAllHomes') }} <span aria-hidden="true" class="rtl:rotate-180">→</span>
        </RouterLink>
      </div>
      <div class="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        <ListingCard v-for="l in sampleListings.slice(0, 3)" :key="l.id" :item="l" />
      </div>
    </div>
  </section>

  <!-- 4. Features -->
  <section class="bg-white">
    <div class="mx-auto max-w-7xl px-5 py-20">
      <p class="eyebrow text-brand-deep">{{ ui.t('builtForTunisia') }}</p>
      <h2 class="mt-3 max-w-xl text-3xl font-semibold tracking-tight text-ink md:text-4xl">{{ ui.t('everythingBeforeVisit') }}</h2>
      <div class="mt-12 grid gap-x-10 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
        <div v-for="f in features" :key="f.title" class="flex gap-4 border-t border-line pt-6">
          <div class="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-tint text-brand-deep">
            <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true"><path :d="f.d" /></svg>
          </div>
          <div>
            <h3 class="font-medium text-ink">{{ ui.t(f.title) }}</h3>
            <p class="mt-1 text-sm leading-6 text-muted">{{ ui.t(f.text) }}</p>
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- 5. Landlord call to action: white on deep blue (8:1 contrast) -->
  <section class="keep-dark bg-brand-deep">
    <div class="mx-auto flex max-w-7xl flex-col items-start justify-between gap-6 px-5 py-14 md:flex-row md:items-center">
      <div>
        <h2 class="text-2xl font-semibold tracking-tight text-white md:text-3xl">{{ ui.t('ownHomeTitle') }}</h2>
        <p class="mt-2 max-w-xl text-white/70">{{ ui.t('ownHomeText') }}</p>
      </div>
      <RouterLink to="/register" class="shrink-0 rounded-full bg-white px-6 py-3 text-sm font-semibold text-ink transition hover:-translate-y-0.5">List your property</RouterLink>
    </div>
  </section>
  </div>
</template>
