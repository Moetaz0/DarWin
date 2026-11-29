<script setup lang="ts">
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const auth = useAuthStore()
const ui = useUiStore()

// The icon is one SVG path each (replaces the text glyphs)
const cards = [
  { to: '/explore', title: 'findHome', text: 'dashboardExploreText', d: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14ZM16 16l4.5 4.5' },
  { to: '/map', title: 'exploreMap', text: 'dashboardMapText', d: 'M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11ZM12 12.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4Z' },
  { to: '/settings', title: 'settings', text: 'dashboardSettingsText', d: 'M4 7h9M17 7h3M4 17h3M11 17h9M13 4.5v5M7 14.5v5' },
]
</script>

<template>
  <section class="bg-mist py-12 sm:py-16">
    <div class="mx-auto max-w-6xl px-5">
      <p class="eyebrow text-brand-deep">{{ ui.t('dashboard') }}</p>
      <h1 class="mt-2 text-3xl font-semibold tracking-tight text-ink sm:text-4xl">
        {{ ui.t('welcomeBack') }}, {{ auth.user?.username }}
      </h1>
      <p class="mt-3 max-w-2xl text-muted">{{ ui.t('dashboardIntro') }}</p>

      <div class="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <RouterLink v-for="c in cards" :key="c.to" :to="c.to"
          class="group rounded-2xl border border-line bg-white p-6 transition hover:-translate-y-1 hover:border-brand-deep hover:shadow-xl hover:shadow-ink/10">
          <div class="flex items-start justify-between">
            <span class="grid h-11 w-11 place-items-center rounded-full bg-tint text-brand-deep">
              <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true"><path :d="c.d" /></svg>
            </span>
            <svg class="h-5 w-5 text-muted transition group-hover:translate-x-1 group-hover:text-brand-deep rtl:rotate-180 rtl:group-hover:-translate-x-1"
              fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h13m-5-5 5 5-5 5" /></svg>
          </div>
          <h2 class="mt-6 font-semibold text-ink">{{ ui.t(c.title) }}</h2>
          <p class="mt-2 text-sm leading-6 text-muted">{{ ui.t(c.text) }}</p>
        </RouterLink>
      </div>

      <!-- keep-dark: white text on the blue band, same as the About page -->
      <div class="keep-dark relative mt-8 overflow-hidden rounded-3xl bg-brand-deep p-6 sm:p-8">
        <svg class="pointer-events-none absolute end-6 bottom-0 hidden h-28 w-auto md:block" viewBox="0 0 340 430" aria-hidden="true">
          <path d="M0 430V170A170 170 0 0 1 340 170V430Z" fill="#2f66b8" />
          <path d="M120 430V310a50 50 0 0 1 100 0V430Z" fill="#ffffff" opacity=".9" />
        </svg>
        <div class="relative md:pe-40">
          <h2 class="text-lg font-semibold text-white">{{ ui.t('aboutDarWin') }}</h2>
          <p class="mt-1 max-w-xl text-sm leading-6 text-white/70">{{ ui.t('aboutIntro') }}</p>
          <RouterLink to="/about" class="mt-5 inline-flex rounded-full bg-white px-6 py-2.5 text-sm font-semibold text-ink transition hover:-translate-y-0.5">
            {{ ui.t('learnMore') }}
          </RouterLink>
        </div>
      </div>
    </div>
  </section>
</template>