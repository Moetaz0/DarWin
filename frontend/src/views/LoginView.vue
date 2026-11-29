<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import axios from 'axios'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const auth = useAuthStore()
const ui = useUiStore()
const router = useRouter()
const route = useRoute()

const form = reactive({ email: '', password: '' })
const error = ref('')
const loading = ref(false)
const showPassword = ref(false)

// Follow ?redirect=/some/page, but only inside the app (blocks //evil.com)
const destination = computed(() => {
  const r = route.query.redirect
  return typeof r === 'string' && r.startsWith('/') && !r.startsWith('//') ? r : '/'
})

const perks = ['saveHomesPerk', 'messageOwnersPerk', 'tourHomesPerk']

async function submit() {
  if (loading.value) return
  error.value = ''
  loading.value = true
  try {
    await auth.login(form.email.trim(), form.password)
    router.push(destination.value)
  } catch (e) {
    if (axios.isAxiosError(e) && !e.response) error.value = ui.t('serverUnavailable')
    else if (axios.isAxiosError(e) && e.response?.status === 401) error.value = ui.t('invalidCredentials')
    else error.value = ui.t('genericError')
  } finally {
    loading.value = false
  }
}

const field = 'w-full rounded-xl border border-line bg-white px-4 py-3 text-sm text-ink outline-none transition placeholder:text-muted focus:border-brand-deep focus:ring-4 focus:ring-brand-deep/10'
</script>

<template>
  <section class="bg-mist px-5 py-12 md:py-20">
    <div class="mx-auto grid max-w-5xl overflow-hidden rounded-3xl border border-line bg-white shadow-xl shadow-ink/10 lg:grid-cols-2">

      <!-- Form -->
      <div class="p-8 sm:p-12">
        <p class="eyebrow text-brand-deep">{{ ui.t('signIn') }}</p>
        <h1 class="mt-3 text-3xl font-semibold tracking-tight text-ink">{{ ui.t('signInTitle') }}</h1>
        <p class="mt-2 text-sm text-muted">{{ ui.t('signInSubtitle') }}</p>

        <!-- keep-dark: the button has white text on a blue fill -->
        <form class="keep-dark mt-8 space-y-5" novalidate @submit.prevent="submit">
          <div>
            <label for="email" class="mb-1.5 block text-sm font-medium text-ink">{{ ui.t('email') }}</label>
            <input id="email" v-model="form.email" :class="field" type="email" name="email" autocomplete="email"
              :placeholder="ui.t('email')" required autofocus />
          </div>

          <div>
            <label for="password" class="mb-1.5 block text-sm font-medium text-ink">{{ ui.t('password') }}</label>
            <div class="relative">
              <input id="password" v-model="form.password" :class="[field, 'pe-12']" :type="showPassword ? 'text' : 'password'"
                name="password" autocomplete="current-password" placeholder="Your password" required />
              <button type="button" class="absolute end-2 top-1/2 grid h-9 w-9 -translate-y-1/2 place-items-center rounded-lg text-muted transition hover:text-brand-deep"
                :aria-label="showPassword ? ui.t('hidePassword') : ui.t('showPassword')" :aria-pressed="showPassword" @click="showPassword = !showPassword">
                <svg v-if="!showPassword" class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" /><circle cx="12" cy="12" r="3" />
                </svg>
                <svg v-else class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M3 3l18 18M10.6 5.1A9.7 9.7 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4M6.5 6.6C3.8 8.4 2 12 2 12s3.6 7 10 7c1.6 0 3-.4 4.3-1M9.9 9.9a3 3 0 0 0 4.2 4.2" />
                </svg>
              </button>
            </div>
          </div>

          <p v-if="error" role="alert" class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{{ error }}</p>

          <RouterLink to="/auth/reset-password" class="block text-end text-sm font-semibold text-brand-deep hover:underline">
            {{ ui.t('forgotPassword') }}
          </RouterLink>

          <button type="submit" :disabled="loading"
            class="flex w-full items-center justify-center gap-2 rounded-xl bg-brand-deep px-5 py-3.5 text-sm font-semibold text-white shadow-lg shadow-brand-deep/20 transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-70">
            <svg v-if="loading" class="h-4 w-4 animate-spin" fill="none" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="3" opacity=".25" />
              <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" stroke-width="3" stroke-linecap="round" />
            </svg>
            {{ loading ? ui.t('signingIn') : ui.t('signIn') }}
          </button>
          <p class="text-center text-xs leading-5 text-muted">
            {{ ui.t('loginConsent') }}
            <RouterLink to="/terms" class="font-medium text-brand-deep hover:underline">{{ ui.t('terms') }}</RouterLink>
            {{ ui.t('and') }}
            <RouterLink to="/privacy" class="font-medium text-brand-deep hover:underline">{{ ui.t('privacy') }}</RouterLink>.
          </p>
        </form>

        <p class="mt-8 text-center text-sm text-muted">
          {{ ui.t('newHere') }} <RouterLink to="/register" class="font-semibold text-brand-deep hover:underline">{{ ui.t('createAccount') }}</RouterLink>
        </p>
      </div>

      <!-- Brand panel (desktop only) -->
      <aside class="keep-dark hidden flex-col bg-brand-deep px-12 pt-12 lg:flex">
        <p class="eyebrow text-white/70">{{ ui.t('discoverLive') }}</p>
        <h2 class="mt-4 text-4xl font-semibold leading-tight tracking-tight text-white">{{ ui.t('heroTitle') }} {{ ui.t('heroTitleAccent') }}</h2>
        <ul class="mt-8 space-y-3 text-sm text-white/70">
          <li v-for="p in perks" :key="p" class="flex items-start gap-3">
            <svg class="mt-0.5 h-5 w-5 shrink-0 text-sun" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5" /></svg>
            {{ ui.t(p) }}
          </li>
        </ul>
        <svg class="mx-auto mt-auto w-56 pt-10" viewBox="0 0 340 430" aria-hidden="true">
          <path d="M0 430V170A170 170 0 0 1 340 170V430Z" fill="#2f66b8" />
          <path d="M120 430V310a50 50 0 0 1 100 0V430Z" fill="#ffffff" />
          <circle cx="196" cy="372" r="4" fill="#e3a72f" />
          <rect x="48" y="262" width="52" height="52" rx="10" fill="#ffffff" opacity=".9" />
          <rect x="240" y="262" width="52" height="52" rx="10" fill="#ffffff" opacity=".9" />
        </svg>
      </aside>
    </div>
  </section>
</template>