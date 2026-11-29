import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import axios from 'axios'
import en from '@/locales/en.json'
import fr from '@/locales/fr.json'
import ar from '@/locales/ar.json'
import api from '@/lib/api'
import type { User } from '@/types'

export type Theme = 'dark' | 'light'
export type Language = 'en' | 'fr' | 'ar'

const supportedLanguages: Language[] = ['en', 'fr', 'ar']

const translations: Record<Language, Record<string, string>> = { en, fr, ar }

export interface UserSettings {
  newsletter: boolean
  language: Language
  theme: Theme
  latitude: number | null
  longitude: number | null
}

function systemTheme(): Theme {
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

function systemLanguage(): Language {
  const language = navigator.language.toLowerCase()
  if (language.startsWith('fr')) return 'fr'
  if (language.startsWith('ar')) return 'ar'
  return 'en'
}

function userCoordinate(value: number | string | null): number | null {
  if (value === null) return null
  const coordinate = Number(value)
  return Number.isFinite(coordinate) ? coordinate : null
}

function roundedCoordinate(value: number | null): number | null {
  return value === null ? null : Number(value.toFixed(6))
}

export const useUiStore = defineStore('ui', () => {
  const theme = ref<Theme>(systemTheme())
  const language = ref<Language>(systemLanguage())
  const newsletter = ref(false)
  const latitude = ref<number | null>(null)
  const longitude = ref<number | null>(null)
  const isLoading = ref(true)
  const isArabic = computed(() => language.value === 'ar')
  const t = (key: string) => translations[language.value][key] ?? translations.en[key] ?? key

  function applyTheme() {
    document.documentElement.classList.toggle('light-theme', theme.value === 'light')
    document.documentElement.style.colorScheme = theme.value
  }

  function applyLanguage() {
    document.documentElement.lang = language.value
    document.documentElement.dir = isArabic.value ? 'rtl' : 'ltr'
    document.documentElement.scrollLeft = isArabic.value ? -document.documentElement.clientWidth : 0
  }

  function setTheme(next: Theme) {
    theme.value = next
    applyTheme()
    void saveSettings({ theme: next })
  }

  function setLanguage(next: Language) {
    language.value = next
    applyLanguage()
    void saveSettings({ language: next })
  }

  function setNewsletter(next: boolean) {
    newsletter.value = next
    void saveSettings({ newsletter: next })
  }

  function setLocation(nextLatitude: number | null, nextLongitude: number | null): Promise<void> {
    nextLatitude = roundedCoordinate(nextLatitude)
    nextLongitude = roundedCoordinate(nextLongitude)
    if (!localStorage.getItem('access')) {
      latitude.value = nextLatitude
      longitude.value = nextLongitude
      return Promise.resolve()
    }

    const changes = { latitude: nextLatitude, longitude: nextLongitude }
    return api.patch<Pick<User, 'latitude' | 'longitude'>>(
      '/auth/location/',
      changes,
    ).catch((error: unknown) => {
      if (axios.isAxiosError(error) && error.response?.status === 404) {
        return api.patch<Pick<User, 'latitude' | 'longitude'>>('/auth/settings/', changes)
      }
      throw error
    }).then(({ data }) => {
      latitude.value = userCoordinate(data.latitude)
      longitude.value = userCoordinate(data.longitude)
    }).catch((error: unknown) => {
      console.error('Unable to save location.', error)
      throw error
    })
  }

  function initialize() {
    applyTheme()
    applyLanguage()
    window.addEventListener('resize', applyLanguage)
    requestSystemLocation()
  }

  function applyUserSettings(user: User) {
    newsletter.value = user.newsletter
    language.value = supportedLanguages.includes(user.language) ? user.language : systemLanguage()
    theme.value = user.theme === 'dark' ? 'dark' : 'light'
    latitude.value = userCoordinate(user.latitude)
    longitude.value = userCoordinate(user.longitude)
    applyTheme()
    applyLanguage()
  }

  function resetToSystemDefaults() {
    theme.value = systemTheme()
    language.value = systemLanguage()
    newsletter.value = false
    latitude.value = null
    longitude.value = null
    applyTheme()
    applyLanguage()
    requestSystemLocation()
  }

  function requestSystemLocation() {
    if (!navigator.geolocation || localStorage.getItem('access')) return
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLocation(coords.latitude, coords.longitude)
      },
      () => {
        // Location is optional and may be denied by the browser.
      },
      { enableHighAccuracy: false, maximumAge: 300000, timeout: 10000 },
    )
  }

  async function saveSettings(changes: Partial<UserSettings>) {
    if (!localStorage.getItem('access')) return
    try {
      await api.patch('/auth/settings/', changes)
    } catch (error) {
      console.error('Unable to save user settings.', error)
    }
  }

  function startLoading() {
    isLoading.value = true
  }

  function stopLoading() {
    isLoading.value = false
  }

  return {
    theme, language, newsletter, latitude, longitude, isArabic, isLoading, t,
    setTheme, setLanguage, setNewsletter, setLocation, applyUserSettings, resetToSystemDefaults, initialize,
    startLoading, stopLoading,
  }
})
