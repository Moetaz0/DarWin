<script setup lang="ts">
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()

// The icon is one SVG path each (replaces the text glyphs)
const values = [
  { title: 'clarityFirst', text: 'clarityFirstText', d: 'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12ZM9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0' },
  { title: 'seeMoreRemotely', text: 'seeMoreRemotelyText', d: 'M3.5 12a8.5 8.5 0 1 0 17 0a8.5 8.5 0 1 0-17 0M3.5 12h17M12 3.5c2.2 2.4 3.3 5.2 3.3 8.5s-1.1 6.1-3.3 8.5c-2.2-2.4-3.3-5.2-3.3-8.5S9.8 5.9 12 3.5Z' },
  { title: 'localByDesign', text: 'localByDesignText', d: 'M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11ZM12 12.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4Z' },
]
</script>

<template>
  <section class="bg-mist py-16 sm:py-24">
    <div class="mx-auto max-w-5xl px-5">
      <div class="grid items-center gap-10 lg:grid-cols-12">
        <div class="lg:col-span-8">
          <p class="eyebrow text-brand-deep">DarWin</p>
          <h1 class="mt-3 text-4xl font-semibold tracking-tight text-ink sm:text-5xl">{{ ui.t('aboutTitle') }}</h1>
          <p class="mt-6 max-w-2xl text-lg leading-8 text-muted">{{ ui.t('aboutIntro') }}</p>
        </div>
        <svg class="hidden w-40 justify-self-end lg:col-span-4 lg:block" viewBox="0 0 340 430" aria-hidden="true">
          <path d="M0 430V170A170 170 0 0 1 340 170V430Z" fill="#d6e3f5" />
          <path d="M120 430V310a50 50 0 0 1 100 0V430Z" fill="#1d4e9e" />
          <circle cx="196" cy="372" r="4" fill="#e3a72f" />
          <rect x="48" y="262" width="52" height="52" rx="10" fill="#fff" />
          <rect x="240" y="262" width="52" height="52" rx="10" fill="#fff" />
        </svg>
      </div>

      <!-- Swiss grid with hairline dividers, same as "How it works" on the home page -->
      <ul class="mt-14 grid gap-px overflow-hidden rounded-3xl border border-line bg-line md:grid-cols-3">
        <li v-for="v in values" :key="v.title" class="bg-white p-6 sm:p-8">
          <span class="grid h-11 w-11 place-items-center rounded-full bg-tint text-brand-deep">
            <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true"><path :d="v.d" /></svg>
          </span>
          <h2 class="mt-6 text-lg font-semibold text-ink">{{ ui.t(v.title) }}</h2>
          <p class="mt-2 text-sm leading-6 text-muted">{{ ui.t(v.text) }}</p>
        </li>
      </ul>

      <!-- keep-dark: white text on the blue band -->
      <div class="keep-dark relative mt-12 overflow-hidden rounded-3xl bg-brand-deep p-8 sm:p-10">
        <svg class="pointer-events-none absolute end-8 bottom-0 hidden h-32 w-auto sm:block" viewBox="0 0 340 430" aria-hidden="true">
          <path d="M0 430V170A170 170 0 0 1 340 170V430Z" fill="#2f66b8" />
          <path d="M120 430V310a50 50 0 0 1 100 0V430Z" fill="#ffffff" opacity=".9" />
        </svg>
        <p class="relative max-w-3xl text-xl leading-8 text-white/80 sm:pe-40">
          “More than a place… it’s a new perspective.” We help renters and property owners make confident decisions before the first visit.
        </p>
        <RouterLink to="/explore" class="relative mt-7 inline-flex rounded-full bg-white px-6 py-3 text-sm font-semibold text-ink transition hover:-translate-y-0.5">
          {{ ui.t('startExploring') }}
        </RouterLink>
      </div>
    </div>
  </section>
</template>