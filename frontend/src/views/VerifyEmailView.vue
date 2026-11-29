<script setup lang="ts">
import { onMounted, ref } from 'vue'
import axios from 'axios'
import { useRoute } from 'vue-router'
import api from '@/lib/api'
import { useUiStore } from '@/stores/ui'

const route = useRoute()
const ui = useUiStore()
const loading = ref(true)
const verified = ref(false)
const error = ref('')

onMounted(async () => {
  const uid = typeof route.query.uid === 'string' ? route.query.uid : ''
  const token = typeof route.query.token === 'string' ? route.query.token : ''

  if (!uid || !token) {
    error.value = ui.t('invalidVerificationLink')
    loading.value = false
    return
  }

  try {
    await api.get('/auth/verify-email/', { params: { uid, token } })
    verified.value = true
  } catch (e) {
    error.value = axios.isAxiosError(e) ? String(e.response?.data?.detail ?? ui.t('invalidVerificationLink')) : ui.t('genericError')
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <section class="bg-mist px-5 py-12 md:py-20">
    <div class="mx-auto max-w-lg rounded-3xl border border-line bg-white p-8 text-center shadow-xl shadow-ink/10 sm:p-12">
      <div class="mx-auto grid h-16 w-16 place-items-center rounded-full" :class="verified ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'">
        <svg v-if="verified" class="h-8 w-8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true">
          <path d="m5 12.5 4.5 4.5L19 7.5" />
        </svg>
        <svg v-else class="h-8 w-8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 8v4M12 16h.01" /><circle cx="12" cy="12" r="9" />
        </svg>
      </div>

      <p class="eyebrow mt-6 text-brand-deep">{{ ui.t('emailVerification') }}</p>
      <h1 class="mt-3 text-3xl font-semibold tracking-tight text-ink">
        {{ loading ? ui.t('verifyingEmail') : verified ? ui.t('emailVerifiedTitle') : ui.t('verificationFailedTitle') }}
      </h1>
      <p class="mt-3 text-sm text-muted">
        {{ loading ? ui.t('pleaseWait') : verified ? ui.t('emailVerifiedText') : error }}
      </p>
      <RouterLink v-if="!loading" to="/login" class="mt-8 inline-flex rounded-xl bg-brand-deep px-5 py-3 text-sm font-semibold text-white transition hover:brightness-110">
        {{ ui.t('goToSignIn') }}
      </RouterLink>
    </div>
  </section>
</template>
