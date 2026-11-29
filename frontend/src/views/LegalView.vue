<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useUiStore } from '@/stores/ui'

const route = useRoute()
const ui = useUiStore()
const isPrivacy = computed(() => route.name === 'privacy')

const sections = computed(() => {
  const keys = isPrivacy.value
    ? ['privacyIntro', 'privacyCollect', 'privacyUse', 'privacyShare', 'privacyRights']
    : ['termsIntro', 'termsUse', 'termsListings', 'termsAccounts', 'termsLiability']
  return keys.map((key, index) => ({
    id: key,
    number: String(index + 1).padStart(2, '0'),
    title: ui.t(`${key}Title`),
    text: ui.t(`${key}Text`),
  }))
})
</script>

<template>
  <section class="legal-page bg-mist px-5 py-10 sm:py-16">
    <div class="mx-auto max-w-6xl">
      <div class="legal-hero keep-dark overflow-hidden rounded-[2rem] bg-navy px-6 py-10 shadow-2xl sm:px-12 sm:py-14">
        <div class="relative z-10 max-w-3xl">
          <div class="flex items-center gap-3 text-brand">
            <span class="grid h-11 w-11 place-items-center rounded-2xl border border-brand/30 bg-brand/10">
              <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="1.7" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M12 3 19 6v5c0 4.5-2.8 7.8-7 10-4.2-2.2-7-5.5-7-10V6l7-3Z" />
                <path d="m9 12 2 2 4-4" />
              </svg>
            </span>
            <span class="eyebrow">{{ ui.t('legal') }}</span>
          </div>
          <h1 class="mt-7 text-4xl font-semibold tracking-tight text-white sm:text-6xl">
            {{ ui.t(isPrivacy ? 'privacyTitle' : 'termsTitle') }}
          </h1>
          <p class="mt-5 max-w-2xl text-base leading-7 text-white/70">{{ ui.t(isPrivacy ? 'privacyIntroText' : 'termsIntroText') }}</p>
          <div class="mt-8 flex flex-wrap items-center gap-3 text-xs text-white/55">
            <span class="rounded-full border border-white/15 bg-white/5 px-4 py-2">{{ ui.t('lastUpdated') }}</span>
            <span class="rounded-full border border-white/15 bg-white/5 px-4 py-2">{{ ui.t('legalReadTime') }}</span>
          </div>
        </div>
      </div>

      <div class="mt-10 grid gap-8 lg:grid-cols-[15rem_1fr] lg:items-start">
        <aside class="lg:sticky lg:top-24">
          <p class="mb-3 px-1 text-xs font-semibold uppercase tracking-[0.18em] text-muted">{{ ui.t('onThisPage') }}</p>
          <nav class="rounded-2xl border border-line bg-white p-2 shadow-sm" :aria-label="ui.t('onThisPage')">
            <a v-for="section in sections" :key="section.id" :href="`#${section.id}`"
              class="flex items-start gap-3 rounded-xl px-3 py-3 text-sm text-muted transition hover:bg-mist hover:text-brand-deep">
              <span class="font-semibold text-brand-deep">{{ section.number }}</span>
              <span>{{ section.title }}</span>
            </a>
          </nav>
          <RouterLink :to="isPrivacy ? '/terms' : '/privacy'" target="_blank"
            class="mt-4 flex items-center justify-between rounded-2xl border border-line bg-tint/40 px-4 py-3 text-sm font-medium text-brand-deep transition hover:bg-tint">
            <span>{{ ui.t(isPrivacy ? 'viewTerms' : 'viewPrivacy') }}</span>
            <span aria-hidden="true">→</span>
          </RouterLink>
        </aside>

        <div class="space-y-5">
          <article v-for="section in sections" :id="section.id" :key="section.id" class="scroll-mt-28 rounded-3xl border border-line bg-white p-6 shadow-sm sm:p-9">
            <div class="flex gap-4">
              <span class="text-sm font-semibold text-brand-deep">{{ section.number }}</span>
              <div>
                <h2 class="text-xl font-semibold tracking-tight text-ink sm:text-2xl">{{ section.title }}</h2>
                <p class="mt-4 max-w-3xl leading-8 text-muted">{{ section.text }}</p>
              </div>
            </div>
          </article>

          <div class="keep-dark rounded-3xl bg-brand-deep p-6 text-white shadow-lg sm:flex sm:items-center sm:justify-between sm:gap-8 sm:p-8">
            <div>
              <p class="text-lg font-semibold">{{ ui.t('legalContact') }}</p>
              <p class="mt-1 text-sm text-white/75">{{ ui.t('legalContactText') }}</p>
            </div>
            <a href="mailto:hello@darwin.tn" class="mt-5 inline-flex shrink-0 rounded-full bg-white px-5 py-2.5 text-sm font-semibold text-ink transition hover:-translate-y-0.5 sm:mt-0">
              hello@darwin.tn
            </a>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
