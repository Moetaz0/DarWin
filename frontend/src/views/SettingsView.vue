<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import axios from 'axios'
import api from '@/lib/api'
import { apiErrorMessage } from '@/lib/apiError'
import { useAuthStore } from '@/stores/auth'
import { useUiStore, type Language, type Theme } from '@/stores/ui'
import type { User } from '@/types'

type SettingsSection = 'user' | 'preferences' | 'security' | 'licenses' | 'blogs'

const auth = useAuthStore()
const ui = useUiStore()
const activeSection = ref<SettingsSection>('user')
const avatarInput = ref<HTMLInputElement | null>(null)
const avatarLoading = ref(false)
const avatarError = ref('')
const locating = ref(false)
const locationError = ref('')
const passwordForm = reactive({ currentPassword: '', newPassword: '', confirmPassword: '' })
const passwordSaving = ref(false)
const passwordError = ref('')
const passwordSuccess = ref(false)
const languageNames: Record<Language, string> = {
  en: 'English',
  fr: 'Français',
  ar: 'العربية',
}
const avatarLabel = computed(() => auth.user?.username.trim().slice(0, 2).toUpperCase() ?? '')
const sections: { id: SettingsSection; label: string }[] = [
  { id: 'user', label: 'userSettings' },
  { id: 'preferences', label: 'preferences' },
  { id: 'security', label: 'security' },
  { id: 'licenses', label: 'darwinLicenses' },
  { id: 'blogs', label: 'blogs' },
]

function updateLanguage(event: Event) {
  ui.setLanguage((event.target as HTMLSelectElement).value as Language)
}

function updateTheme(event: Event) {
  ui.setTheme((event.target as HTMLSelectElement).value as Theme)
}

async function changePassword() {
  passwordError.value = ''
  passwordSuccess.value = false
  if (passwordForm.newPassword !== passwordForm.confirmPassword) {
    passwordError.value = ui.t('passwordsDoNotMatch')
    return
  }

  passwordSaving.value = true
  try {
    await api.post('/auth/change-password/', {
      current_password: passwordForm.currentPassword,
      new_password: passwordForm.newPassword,
    })
    passwordForm.currentPassword = ''
    passwordForm.newPassword = ''
    passwordForm.confirmPassword = ''
    passwordSuccess.value = true
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const data = error.response?.data as Record<string, unknown> | undefined
      if (Array.isArray(data?.current_password)) {
        passwordError.value = ui.t('currentPasswordIncorrect')
      } else if (Array.isArray(data?.new_password)) {
        passwordError.value = data.new_password.map(String).join(' ')
      } else {
        passwordError.value = ui.t('passwordChangeFailed')
      }
    } else {
      passwordError.value = ui.t('passwordChangeFailed')
    }
  } finally {
    passwordSaving.value = false
  }
}

async function uploadAvatar(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  avatarError.value = ''
  if (!file.type.startsWith('image/')) {
    avatarError.value = ui.t('avatarInvalidType')
    input.value = ''
    return
  }
  if (file.size > 5 * 1024 * 1024) {
    avatarError.value = ui.t('avatarTooLarge')
    input.value = ''
    return
  }

  const formData = new FormData()
  formData.append('avatar', file)
  avatarLoading.value = true
  try {
    const response = await api.patch<User>('/auth/settings/', formData)
    auth.user = response.data
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const detail = error.response?.data?.avatar
      avatarError.value = Array.isArray(detail)
        ? detail.join(' ')
        : ui.t('avatarUploadFailed')
    } else {
      avatarError.value = ui.t('avatarUploadFailed')
    }
  } finally {
    avatarLoading.value = false
    input.value = ''
  }
}

async function locateUser() {
  locationError.value = ''
  if (!navigator.geolocation) {
    locationError.value = 'locationUnavailable'
    return
  }

  locating.value = true
  navigator.geolocation.getCurrentPosition(
    async ({ coords }) => {
      try {
        await ui.setLocation(coords.latitude, coords.longitude)
      } catch (error) {
        locationError.value = apiErrorMessage(
          error,
          ui.t('locationSaveFailed'),
          ui.t('locationConnectionFailed'),
          ui.t('locationServerError'),
        )
      } finally {
        locating.value = false
      }
    },
    (error) => {
      locationError.value = error.code === error.PERMISSION_DENIED
        ? 'locationPermissionDenied'
        : 'locationUnavailable'
      locating.value = false
    },
    { enableHighAccuracy: false, maximumAge: 300000, timeout: 10000 },
  )
}

async function clearLocation() {
  locationError.value = ''
  try {
    await ui.setLocation(null, null)
  } catch (error) {
    locationError.value = apiErrorMessage(
      error,
      ui.t('locationSaveFailed'),
      ui.t('locationConnectionFailed'),
      ui.t('locationServerError'),
    )
  }
}

const field = 'mt-2 w-full rounded-xl border border-line bg-white px-4 py-3 text-sm text-ink outline-none transition focus:border-brand-deep focus:ring-4 focus:ring-brand-deep/10'
// Same switch as the Explore filters
const track = 'relative h-6 w-11 shrink-0 rounded-full bg-line transition peer-checked:bg-brand-deep peer-focus-visible:ring-4 peer-focus-visible:ring-brand-deep/20 after:absolute after:start-0.5 after:top-0.5 after:h-5 after:w-5 after:rounded-full after:bg-white after:shadow after:transition peer-checked:after:translate-x-5 rtl:peer-checked:after:-translate-x-5'
const outlineBtn = 'rounded-full border border-line bg-white px-5 py-2.5 text-sm font-medium text-ink transition hover:border-brand-deep hover:text-brand-deep'
</script>

<template>
  <section class="bg-mist py-10 sm:py-14">
    <div class="mx-auto max-w-7xl px-5">
      <p class="eyebrow text-brand-deep">{{ ui.t('settings') }}</p>
      <h1 class="mt-2 text-3xl font-semibold tracking-tight text-ink sm:text-4xl">{{ ui.t('settingsTitle') }}</h1>
      <p class="mt-3 max-w-2xl text-muted">{{ ui.t('settingsIntro') }}</p>

      <div class="mt-8 grid items-start gap-6 lg:grid-cols-[15rem_minmax(0,1fr)]">
        <aside class="rounded-3xl border border-line bg-white p-2 lg:sticky lg:top-24">
          <nav class="grid grid-cols-2 gap-1 sm:grid-cols-3 lg:grid-cols-1" :aria-label="ui.t('settingsNavigation')">
            <button v-for="section in sections" :key="section.id" type="button"
              class="rounded-2xl px-4 py-3 text-start text-sm transition"
              :class="activeSection === section.id ? 'bg-tint/40 font-semibold text-brand-deep' : 'font-medium text-muted hover:bg-mist hover:text-ink'"
              :aria-current="activeSection === section.id ? 'page' : undefined"
              @click="activeSection = section.id">
              {{ ui.t(section.label) }}
            </button>
          </nav>
        </aside>

        <div class="min-w-0">
          <section v-if="activeSection === 'user'" class="rounded-3xl border border-line bg-white p-5 sm:p-8">
            <h2 class="text-xl font-semibold text-ink">{{ ui.t('userSettings') }}</h2>
            <p class="mt-2 text-sm text-muted">{{ ui.t('userSettingsDescription') }}</p>

            <div class="mt-7 flex flex-wrap items-center gap-5">
              <span class="grid h-24 w-24 shrink-0 place-items-center overflow-hidden rounded-full bg-tint text-2xl font-semibold text-brand-deep ring-4 ring-mist">
                <img v-if="auth.user?.avatar" :src="auth.user.avatar" :alt="auth.user.username" class="h-full w-full object-cover" />
                <span v-else>{{ avatarLabel }}</span>
              </span>
              <div>
                <p class="font-medium text-ink">{{ ui.t('profilePhoto') }}</p>
                <p class="mt-1 max-w-md text-sm text-muted">{{ ui.t('avatarHelp') }}</p>
                <input ref="avatarInput" class="sr-only" type="file" accept="image/*" :aria-label="ui.t('profilePhoto')" @change="uploadAvatar" />
                <button type="button" class="btn btn-brand mt-3 disabled:cursor-wait disabled:opacity-70"
                  :disabled="avatarLoading" @click="avatarInput?.click()">
                  {{ avatarLoading ? ui.t('uploading') : ui.t('changePhoto') }}
                </button>
                <p v-if="avatarError" role="alert" class="mt-2 text-sm text-red-700">{{ avatarError }}</p>
              </div>
            </div>

            <dl class="mt-8 grid gap-5 border-t border-line pt-6 sm:grid-cols-2">
              <div>
                <dt class="text-xs font-medium uppercase tracking-wide text-muted">{{ ui.t('username') }}</dt>
                <dd class="mt-1 font-medium text-ink">{{ auth.user?.username }}</dd>
              </div>
              <div>
                <dt class="text-xs font-medium uppercase tracking-wide text-muted">{{ ui.t('email') }}</dt>
                <dd class="mt-1 break-all font-medium text-ink">{{ auth.user?.email }}</dd>
              </div>
            </dl>
          </section>

          <section v-else-if="activeSection === 'preferences'" class="divide-y divide-line overflow-hidden rounded-3xl border border-line bg-white">
            <div class="p-5 sm:p-8">
              <h2 class="text-xl font-semibold text-ink">{{ ui.t('preferences') }}</h2>
              <p class="mt-2 text-sm text-muted">{{ ui.t('preferencesDescription') }}</p>
            </div>

            <label class="block p-5 sm:px-8">
              <span class="block font-medium text-ink">{{ ui.t('language') }}</span>
              <span class="mt-1 block text-sm text-muted">{{ ui.t('languageDescription') }}</span>
              <select :value="ui.language" :class="field" @change="updateLanguage">
                <option v-for="(name, code) in languageNames" :key="code" :value="code">{{ name }}</option>
              </select>
            </label>

            <label class="block p-5 sm:px-8">
              <span class="block font-medium text-ink">{{ ui.t('appearance') }}</span>
              <span class="mt-1 block text-sm text-muted">{{ ui.t('appearanceDescription') }}</span>
              <select :value="ui.theme" :class="field" @change="updateTheme">
                <option value="light">{{ ui.t('light') }}</option>
                <option value="dark">{{ ui.t('dark') }}</option>
              </select>
            </label>

            <label class="flex cursor-pointer items-center justify-between gap-5 p-5 sm:px-8">
              <span>
                <span class="block font-medium text-ink">{{ ui.t('newsletter') }}</span>
                <span class="mt-1 block text-sm text-muted">{{ ui.t('newsletterDescription') }}</span>
              </span>
              <input type="checkbox" class="peer sr-only" :checked="ui.newsletter"
                @change="ui.setNewsletter(($event.target as HTMLInputElement).checked)" />
              <span :class="track"></span>
            </label>

            <div class="p-5 sm:px-8">
              <p class="font-medium text-ink">{{ ui.t('location') }}</p>
              <p class="mt-1 text-sm text-muted">{{ ui.t('locationDescription') }}</p>
              <p v-if="ui.latitude !== null && ui.longitude !== null" class="mt-3 rounded-xl bg-mist px-4 py-3 text-sm tabular-nums text-ink">
                {{ ui.latitude.toFixed(5) }}, {{ ui.longitude.toFixed(5) }}
              </p>
              <p v-else class="mt-3 text-sm text-muted">{{ ui.t('locationNotSet') }}</p>
              <div class="mt-4 flex flex-wrap gap-3">
                <button type="button" class="btn btn-brand disabled:cursor-wait disabled:opacity-70" :disabled="locating" @click="locateUser">
                  {{ locating ? ui.t('processing') : ui.t('useCurrentLocation') }}
                </button>
                <button v-if="ui.latitude !== null || ui.longitude !== null" type="button" :class="outlineBtn"
                  @click="clearLocation">{{ ui.t('clearLocation') }}</button>
              </div>
              <p v-if="locationError" role="alert" class="mt-3 text-sm text-red-700">{{ locationError }}</p>
            </div>
          </section>

          <section v-else-if="activeSection === 'security'" class="rounded-3xl border border-line bg-white p-5 sm:p-8">
            <h2 class="text-xl font-semibold text-ink">{{ ui.t('security') }}</h2>
            <p class="mt-2 text-sm text-muted">{{ ui.t('securityDescription') }}</p>

            <form class="mt-7 max-w-xl space-y-5" @submit.prevent="changePassword">
              <label class="block text-sm font-medium text-ink">
                {{ ui.t('currentPassword') }}
                <input v-model="passwordForm.currentPassword" :class="field" type="password"
                  name="current-password" autocomplete="current-password" required />
              </label>
              <label class="block text-sm font-medium text-ink">
                {{ ui.t('newPassword') }}
                <input v-model="passwordForm.newPassword" :class="field" type="password"
                  name="new-password" autocomplete="new-password" required />
              </label>
              <label class="block text-sm font-medium text-ink">
                {{ ui.t('confirmPassword') }}
                <input v-model="passwordForm.confirmPassword" :class="field" type="password"
                  name="confirm-password" autocomplete="new-password" required />
              </label>

              <p v-if="passwordError" role="alert" class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                {{ passwordError }}
              </p>
              <p v-if="passwordSuccess" role="status" class="rounded-xl border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-800">
                {{ ui.t('passwordChangeSuccess') }}
              </p>
              <button type="submit" class="btn btn-brand disabled:cursor-wait disabled:opacity-70"
                :disabled="passwordSaving">
                {{ passwordSaving ? ui.t('processing') : ui.t('changePassword') }}
              </button>
            </form>
          </section>

          <section v-else-if="activeSection === 'licenses'" class="rounded-3xl border border-line bg-white p-5 sm:p-8">
            <h2 class="text-xl font-semibold text-ink">{{ ui.t('darwinLicenses') }}</h2>
            <p class="mt-3 leading-7 text-muted">{{ ui.t('licensesDescription') }}</p>
            <div class="mt-6 rounded-2xl bg-mist p-5">
              <h3 class="font-semibold text-ink">{{ ui.t('thirdPartyLicenses') }}</h3>
              <p class="mt-2 text-sm leading-6 text-muted">{{ ui.t('thirdPartyLicensesDescription') }}</p>
              <a href="https://github.com/Moetaz0/DarWin" target="_blank" rel="noreferrer"
                class="mt-3 inline-flex text-sm font-semibold text-brand-deep hover:underline">{{ ui.t('viewProjectDependencies') }}</a>
            </div>
            <nav class="mt-6 flex flex-wrap gap-4 text-sm font-medium text-brand-deep">
              <RouterLink to="/terms" class="hover:underline">{{ ui.t('terms') }}</RouterLink>
              <RouterLink to="/privacy" class="hover:underline">{{ ui.t('privacy') }}</RouterLink>
            </nav>
          </section>

          <section v-else class="rounded-3xl border border-line bg-white p-5 sm:p-8">
            <h2 class="text-xl font-semibold text-ink">{{ ui.t('blogs') }}</h2>
            <div class="mt-6 rounded-2xl bg-mist p-6 text-center">
              <p class="font-semibold text-ink">{{ ui.t('blogsComingSoon') }}</p>
              <p class="mt-2 text-sm text-muted">{{ ui.t('blogsDescription') }}</p>
            </div>
          </section>
        </div>
      </div>
    </div>
  </section>
</template>