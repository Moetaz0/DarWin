import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '@/lib/api'
import type { User, Role } from '@/types'
import { useUiStore, type Language, type Theme } from '@/stores/ui'

export interface RegisterPayload {
  username: string
  email: string
  phone: string
  password: string
  role: Role
  newsletter: boolean
  language: Language
  theme: Theme
  latitude: number | null
  longitude: number | null
}

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const isAuthed = computed(() => !!user.value)
  const isLandlord = computed(() => user.value?.role === 'landlord')

  async function fetchMe(): Promise<boolean> {
    try {
      user.value = (await api.get<User>('/auth/me/')).data
      useUiStore().applyUserSettings(user.value)
      return true
    } catch {
      logout()
      return false
    }
  }

  async function login(email: string, password: string) {
    const { data } = await api.post<{ access: string; refresh: string }>('/auth/login/', { email, password })
    localStorage.setItem('access', data.access)
    localStorage.setItem('refresh', data.refresh)
    if (!await fetchMe()) throw new Error('Unable to load the authenticated user profile.')
  }

  async function register(payload: RegisterPayload) {
    await api.post('/auth/register/', payload)
    await login(payload.email, payload.password)
  }

  function logout() {
    localStorage.removeItem('access')
    localStorage.removeItem('refresh')
    user.value = null
    useUiStore().resetToSystemDefaults()
  }

  return { user, isAuthed, isLandlord, fetchMe, login, register, logout }
})