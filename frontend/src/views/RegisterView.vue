<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import axios from 'axios'
import { useRouter } from 'vue-router'
import { useAuthStore, type RegisterPayload } from '@/stores/auth'
import type { Role } from '@/types'
import { useUiStore } from '@/stores/ui'

type FieldName = 'username' | 'email' | 'phone' | 'password'

const auth = useAuthStore()
const ui = useUiStore()
const router = useRouter()

const form = reactive<RegisterPayload>({
  username: '',
  email: '',
  phone: '',
  password: '',
  role: 'client',
  newsletter: false,
  language: ui.language,
  theme: ui.theme,
  latitude: ui.latitude,
  longitude: ui.longitude,
})
const fieldErrors = reactive<Partial<Record<FieldName, string>>>({})
const error = ref('')
const loading = ref(false)
const showPassword = ref(false)

const roles: { value: Role; title: string; text: string; d: string }[] = [
  { value: 'client', title: 'lookingForHome', text: 'lookingForHomeText', d: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14ZM16 16l4.5 4.5' },
  { value: 'landlord', title: 'landlord', text: 'landlordText', d: 'M3.5 11 12 4l8.5 7M5.5 9.5V20h13V9.5M10 20v-5.5h4V20' },
]

const perksByRole: Record<Role, string[]> = {
  client: ['saveHomesPerk', 'messageOwnersPerk', 'tourHomesPerk'],
  landlord: ['tourDescriptionPerk', 'aiDescriptionPerk', 'rentersMessagePerk'],
}
const perks = computed(() => perksByRole[form.role])
const passwordOk = computed(() => form.password.length >= 8)

function clear(name: FieldName) {
  delete fieldErrors[name]
}

// Django REST returns {"username": ["..."], "email": ["..."]}: show each message under its field
function applyServerErrors(data: unknown) {
  if (!data || typeof data !== 'object') {
    error.value = ui.t('genericError')
    return
  }
  const rest: string[] = []
  for (const [key, value] of Object.entries(data as Record<string, unknown>)) {
    const message = (Array.isArray(value) ? value : [value]).map(String).join(' ')
    if (key === 'username' || key === 'email' || key === 'phone' || key === 'password') fieldErrors[key] = message
    else rest.push(message)
  }
  error.value = rest.join(' ')
}

async function submit() {
  if (loading.value) return
  error.value = ''
  for (const key of Object.keys(fieldErrors) as FieldName[]) delete fieldErrors[key]
  loading.value = true
  try {
    await auth.register({
      ...form,
      username: form.username.trim(),
      email: form.email.trim(),
      phone: form.phone.trim(),
      language: ui.language,
      theme: ui.theme,
      latitude: ui.latitude,
      longitude: ui.longitude,
    })
    router.push('/')
  } catch (e) {
    if (axios.isAxiosError(e) && !e.response) error.value = ui.t('serverUnavailable')
    else applyServerErrors(axios.isAxiosError(e) ? e.response?.data : null)
  } finally {
    loading.value = false
  }
}

const field = 'w-full rounded-xl border border-line bg-white px-4 py-3 text-sm text-ink outline-none transition placeholder:text-muted focus:border-brand-deep focus:ring-4 focus:ring-brand-deep/10'
const invalid = 'border-red-500 focus:border-red-500 focus:ring-red-500/10'
const label = 'mb-1.5 block text-sm font-medium text-ink'
</script>

<template>
  <section class="bg-mist px-5 py-12 md:py-20">
    <div class="mx-auto grid max-w-5xl overflow-hidden rounded-3xl border border-line bg-white shadow-xl shadow-ink/10 lg:grid-cols-2">

      <!-- Form -->
      <div class="p-8 sm:p-12">
        <p class="eyebrow text-brand-deep">{{ ui.t('createAccount') }}</p>
        <h1 class="mt-3 text-3xl font-semibold tracking-tight text-ink">{{ ui.t('registerTitle') }}</h1>
        <p class="mt-2 text-sm text-muted">{{ ui.t('registerSubtitle') }}</p>

        <!-- keep-dark: the button has white text on a blue fill -->
        <form class="keep-dark mt-8 space-y-5" @submit.prevent="submit">
          <div role="radiogroup" aria-label="I am" class="grid grid-cols-2 gap-3">
            <button v-for="r in roles" :key="r.value" type="button" role="radio" :aria-checked="form.role === r.value"
              class="rounded-2xl border p-4 text-start transition"
              :class="form.role === r.value ? 'border-brand-deep bg-tint/40 ring-4 ring-brand-deep/10' : 'border-line bg-white hover:border-brand-deep/50'"
              @click="form.role = r.value">
              <span class="grid h-9 w-9 place-items-center rounded-full" :class="form.role === r.value ? 'bg-brand-deep text-white' : 'bg-mist text-muted'">
                <svg class="h-[18px] w-[18px]" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true"><path :d="r.d" /></svg>
              </span>
              <span class="mt-3 block text-sm font-semibold text-ink">{{ ui.t(r.title) }}</span>
              <span class="mt-0.5 block text-xs text-muted">{{ ui.t(r.text) }}</span>
            </button>
          </div>

          <div>
            <label for="username" :class="label">{{ ui.t('username') }}</label>
            <input id="username" v-model="form.username" :class="[field, fieldErrors.username && invalid]" type="text" name="username"
              autocomplete="username" :placeholder="ui.t('chooseUsername')" required :aria-invalid="!!fieldErrors.username"
              :aria-describedby="fieldErrors.username ? 'username-error' : undefined" @input="clear('username')" />
            <p v-if="fieldErrors.username" id="username-error" class="mt-1.5 text-xs text-red-700">{{ fieldErrors.username }}</p>
          </div>

          <div>
            <label for="email" :class="label">{{ ui.t('email') }}</label>
            <input id="email" v-model="form.email" :class="[field, fieldErrors.email && invalid]" type="email" name="email"
              autocomplete="email" placeholder="you@example.com" required :aria-invalid="!!fieldErrors.email"
              :aria-describedby="fieldErrors.email ? 'email-error' : undefined" @input="clear('email')" />
            <p v-if="fieldErrors.email" id="email-error" class="mt-1.5 text-xs text-red-700">{{ fieldErrors.email }}</p>
          </div>

          <div>
            <label for="phone" :class="label">{{ ui.t('phone') }} <span class="font-normal text-muted">({{ ui.t('optional') }})</span></label>
            <input id="phone" v-model="form.phone" :class="[field, fieldErrors.phone && invalid]" type="tel" name="phone"
              autocomplete="tel" placeholder="e.g. 20 123 456" :aria-invalid="!!fieldErrors.phone"
              :aria-describedby="fieldErrors.phone ? 'phone-error' : undefined" @input="clear('phone')" />
            <p v-if="fieldErrors.phone" id="phone-error" class="mt-1.5 text-xs text-red-700">{{ fieldErrors.phone }}</p>
          </div>

          <div>
            <label for="password" :class="label">{{ ui.t('password') }}</label>
            <div class="relative">
              <input id="password" v-model="form.password" :class="[field, 'pe-12', fieldErrors.password && invalid]" :type="showPassword ? 'text' : 'password'"
                name="password" autocomplete="new-password" minlength="8" :placeholder="ui.t('passwordHint')" required
                :aria-invalid="!!fieldErrors.password" aria-describedby="password-hint" @input="clear('password')" />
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
            <p v-if="fieldErrors.password" class="mt-1.5 text-xs text-red-700" role="alert">{{ fieldErrors.password }}</p>
            <p id="password-hint" class="mt-1.5 text-xs" :class="passwordOk ? 'font-medium text-brand-deep' : 'text-muted'">
              {{ passwordOk ? '✓ ' : '' }}{{ ui.t('passwordHint') }}
            </p>
          </div>

          <label class="flex items-start gap-3 text-sm text-muted">
            <input v-model="form.newsletter" type="checkbox" class="mt-0.5 h-4 w-4 shrink-0 accent-brand-deep" />
            <span>{{ ui.t('newsletterOptIn') }}</span>
          </label>

          <p v-if="error" role="alert" class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{{ error }}</p>

          <button type="submit" :disabled="loading"
            class="flex w-full items-center justify-center gap-2 rounded-xl bg-brand-deep px-5 py-3.5 text-sm font-semibold text-white shadow-lg shadow-brand-deep/20 transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-70">
            <svg v-if="loading" class="h-4 w-4 animate-spin" fill="none" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="3" opacity=".25" />
              <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" stroke-width="3" stroke-linecap="round" />
            </svg>
            {{ loading ? ui.t('creatingAccount') : ui.t('createAccount') }}
          </button>
        </form>

        <p class="mt-8 text-center text-sm text-muted">
          {{ ui.t('alreadyRegistered') }} <RouterLink to="/login" class="font-semibold text-brand-deep hover:underline">{{ ui.t('signIn') }}</RouterLink>
        </p>
      </div>

      <!-- Brand panel (desktop only): the list changes with the chosen role -->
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