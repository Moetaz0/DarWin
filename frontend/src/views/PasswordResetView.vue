<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import axios from 'axios'
import { useRoute } from 'vue-router'
import api from '@/lib/api'
import { useUiStore } from '@/stores/ui'

const route = useRoute()
const ui = useUiStore()
const form = reactive({ email: '', password: '', confirmation: '' })
const loading = ref(false)
const submitted = ref(false)
const success = ref('')
const error = ref('')
const showPassword = ref(false)

const uid = computed(() => typeof route.query.uid === 'string' ? route.query.uid : '')
const token = computed(() => typeof route.query.token === 'string' ? route.query.token : '')
const hasResetToken = computed(() => !!uid.value && !!token.value)
const field = 'w-full rounded-xl border border-line bg-white px-4 py-3 text-sm text-ink outline-none transition placeholder:text-muted focus:border-brand-deep focus:ring-4 focus:ring-brand-deep/10'

function serverMessage(e: unknown, fallback: string) {
  if (axios.isAxiosError(e)) {
    const detail = e.response?.data?.detail
    return Array.isArray(detail) ? detail.join(' ') : String(detail ?? fallback)
  }
  return fallback
}

async function requestReset() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    await api.post('/auth/password-reset/', { email: form.email.trim() })
    submitted.value = true
  } catch (e) {
    error.value = serverMessage(e, ui.t('genericError'))
  } finally {
    loading.value = false
  }
}

async function confirmReset() {
  if (loading.value) return
  error.value = ''
  success.value = ''
  if (form.password.length < 8) {
    error.value = ui.t('passwordHint')
    return
  }
  if (form.password !== form.confirmation) {
    error.value = ui.t('passwordsDoNotMatch')
    return
  }

  loading.value = true
  try {
    await api.post('/auth/password-reset/confirm/', {
      uid: uid.value,
      token: token.value,
      password: form.password,
    })
    success.value = ui.t('passwordResetSuccess')
  } catch (e) {
    error.value = serverMessage(e, ui.t('genericError'))
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="bg-mist px-5 py-12 md:py-20">
    <div class="mx-auto max-w-lg rounded-3xl border border-line bg-white p-8 shadow-xl shadow-ink/10 sm:p-12">
      <p class="eyebrow text-brand-deep">{{ ui.t('passwordReset') }}</p>
      <h1 class="mt-3 text-3xl font-semibold tracking-tight text-ink">
        {{ hasResetToken ? ui.t('chooseNewPassword') : ui.t('forgotPasswordTitle') }}
      </h1>
      <p class="mt-2 text-sm text-muted">
        {{ hasResetToken ? ui.t('chooseNewPasswordText') : ui.t('forgotPasswordText') }}
      </p>

      <p v-if="submitted" class="mt-8 rounded-xl border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-700">{{ ui.t('resetEmailSent') }}</p>
      <p v-else-if="success" class="mt-8 rounded-xl border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-700">{{ success }}</p>

      <form v-if="!submitted && !success" class="mt-8 space-y-5" novalidate @submit.prevent="hasResetToken ? confirmReset() : requestReset()">
        <div v-if="!hasResetToken">
          <label for="reset-email" class="mb-1.5 block text-sm font-medium text-ink">{{ ui.t('email') }}</label>
          <input id="reset-email" v-model="form.email" :class="field" type="email" name="email" autocomplete="email"
            :placeholder="ui.t('emailAddress')" required autofocus />
        </div>

        <template v-else>
          <div>
            <label for="new-password" class="mb-1.5 block text-sm font-medium text-ink">{{ ui.t('newPassword') }}</label>
            <div class="relative">
              <input id="new-password" v-model="form.password" :class="[field, 'pe-12']" :type="showPassword ? 'text' : 'password'"
                name="new-password" autocomplete="new-password" minlength="8" :placeholder="ui.t('passwordHint')" required autofocus />
              <button type="button" class="absolute end-2 top-1/2 grid h-9 w-9 -translate-y-1/2 place-items-center rounded-lg text-muted transition hover:text-brand-deep"
                :aria-label="showPassword ? ui.t('hidePassword') : ui.t('showPassword')" @click="showPassword = !showPassword">
                {{ showPassword ? '◉' : '◌' }}
              </button>
            </div>
          </div>
          <div>
            <label for="confirm-password" class="mb-1.5 block text-sm font-medium text-ink">{{ ui.t('confirmPassword') }}</label>
            <input id="confirm-password" v-model="form.confirmation" :class="field" type="password" name="confirm-password"
              autocomplete="new-password" :placeholder="ui.t('confirmPassword')" required />
          </div>
        </template>

        <p v-if="error" role="alert" class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{{ error }}</p>
        <button type="submit" :disabled="loading"
          class="flex w-full items-center justify-center rounded-xl bg-brand-deep px-5 py-3.5 text-sm font-semibold text-white transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-70">
          {{ loading ? ui.t('processing') : hasResetToken ? ui.t('resetPassword') : ui.t('sendResetLink') }}
        </button>
      </form>

      <RouterLink to="/login" class="mt-8 block text-center text-sm font-semibold text-brand-deep hover:underline">{{ ui.t('backToSignIn') }}</RouterLink>
    </div>
  </section>
</template>
