<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import api from '@/lib/api'
import logo from '@/assets/images/logo.png'
import { useUiStore, type Language, type Theme } from '@/stores/ui'

const auth = useAuthStore()
const ui = useUiStore()
const router = useRouter()
const route = useRoute()
const open = ref(false)
const sidebarOpen = ref(false)
const languageOpen = ref(false)
const themeOpen = ref(false)
const messageAlertCount = ref(0)
const closeBtn = ref<HTMLButtonElement | null>(null)
const avatarBtn = ref<HTMLButtonElement | null>(null)
const avatarLabel = computed(() => auth.user?.username.trim().slice(0, 2).toUpperCase() ?? '')
let messagePoll: number | undefined

const languageNames: Record<Language, string> = { en: 'English', fr: 'Français', ar: 'العربية' }
const languages = Object.keys(languageNames) as Language[]
const links = computed(() => [
  { to: '/explore', key: 'explore' },
  { to: '/map', key: 'map' },
  { to: '/tours', key: 'tours' },
  { to: '/assistant', key: 'assistant' },
])

async function refreshMessageAlertCount() {
  if (!auth.isAuthed) {
    messageAlertCount.value = 0
    return
  }
  try {
    const { data } = await api.get<Array<{ unread_count: number; status: string; created_by: number }>>(
      '/messages/conversations/',
    )
    messageAlertCount.value = data.reduce((total, conversation) =>
      total + conversation.unread_count
      + (conversation.status === 'pending' && conversation.created_by !== auth.user?.id ? 1 : 0), 0)
  } catch (error) {
    console.error('Unable to refresh message alerts.', error)
  }
}

// Account sidebar entries (the icon is one SVG path each)
const menu = computed(() => [
  { to: '/dashboard', label: ui.t('dashboard'), d: 'M4 4h6.5v6.5H4zM13.5 4H20v6.5h-6.5zM4 13.5h6.5V20H4zM13.5 13.5H20V20h-6.5z' },
  { to: '/messages', label: ui.t('messages'), d: 'M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v9a2.5 2.5 0 0 1-2.5 2.5H10l-5 4v-4.2a2.5 2.5 0 0 1-1-2.3z', badge: messageAlertCount.value },
  { to: '/settings', label: ui.t('settings'), d: 'M4 7h9M17 7h3M4 17h3M11 17h9M13 4.5v5M7 14.5v5' },
  { to: '/about', label: ui.t('aboutDarWin'), d: 'M3.5 12a8.5 8.5 0 1 0 17 0a8.5 8.5 0 1 0-17 0M12 11v5M12 8h.01' },
  ...(auth.isLandlord ? [{ to: '/add-property', label: ui.t('addProperty'), d: 'M12 5v14M5 12h14' }] : []),
])

const isActive = (to: string) => route.path === to || route.path.startsWith(`${to}/`)

// Keyboard: focus moves into the sidebar when it opens (so Esc works) and back to the avatar when it closes
watch(sidebarOpen, async (isOpen) => {
  await nextTick()
  if (isOpen) closeBtn.value?.focus()
  else avatarBtn.value?.focus()
})

function handleMessagesUpdated() {
  void refreshMessageAlertCount()
}

watch(() => auth.isAuthed, (isAuthed) => {
  if (messagePoll !== undefined) window.clearInterval(messagePoll)
  messagePoll = undefined
  if (isAuthed) {
    void refreshMessageAlertCount()
    messagePoll = window.setInterval(() => { void refreshMessageAlertCount() }, 5000)
  } else {
    messageAlertCount.value = 0
  }
}, { immediate: true })

watch(() => route.fullPath, handleMessagesUpdated)
window.addEventListener('darwin-messages-updated', handleMessagesUpdated)

onBeforeUnmount(() => {
  if (messagePoll !== undefined) window.clearInterval(messagePoll)
  window.removeEventListener('darwin-messages-updated', handleMessagesUpdated)
})

function logout() {
  sidebarOpen.value = false
  auth.logout()
  router.push('/')
}

function setLanguage(language: Language) {
  ui.setLanguage(language)
  languageOpen.value = false
}

function setTheme(theme: Theme) {
  ui.setTheme(theme)
  themeOpen.value = false
}

const iconBtn = 'grid h-8 w-8 place-items-center rounded-full border border-line bg-white text-muted transition hover:border-brand-deep hover:text-brand-deep sm:h-9 sm:w-9'
const panel = 'absolute end-0 top-13 z-50 min-w-36 overflow-hidden rounded-xl border border-line bg-white p-1 shadow-xl shadow-ink/10'
const item = (active: boolean) =>
  `block w-full rounded-lg px-3 py-2 text-start text-xs transition hover:bg-mist ${active ? 'font-semibold text-brand-deep' : 'text-muted hover:text-ink'}`
const ghostBtn = 'inline-flex items-center justify-center rounded-full border border-line bg-white px-5 py-2.5 text-sm font-medium text-ink transition hover:border-brand-deep hover:text-brand-deep'
const solidBtn = 'inline-flex items-center justify-center rounded-full bg-brand-deep px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-brand-deep/20 transition hover:brightness-110'
</script>

<template>
  <header class="sticky top-0 z-40 border-b border-line bg-white/80 backdrop-blur-xl">
    <div class="mx-auto flex max-w-7xl items-center justify-between px-5 py-3.5">
      <RouterLink to="/" class="group flex items-center">
        <img :src="logo" alt="DarWin" class="h-10 w-auto object-contain transition group-hover:opacity-85" />
      </RouterLink>

      <nav class="hidden items-center gap-1 rounded-full border border-line bg-mist p-1 md:flex">
        <RouterLink v-for="l in links" :key="l.to" :to="l.to"
          class="rounded-full px-4 py-2 text-sm transition"
          :class="isActive(l.to) ? 'bg-white font-medium text-brand-deep shadow-sm' : 'text-muted hover:bg-white hover:text-ink'">
          {{ ui.t(l.key) }}
        </RouterLink>
      </nav>

      <div class="flex shrink-0 items-center gap-1.5 sm:gap-2">
        <div v-if="!auth.isAuthed" class="relative">
          <button :class="iconBtn" :aria-label="ui.t('chooseLanguage')" :aria-expanded="languageOpen" @click="languageOpen = !languageOpen; themeOpen = false">
            <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.7" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18" />
            </svg>
          </button>
          <div v-if="languageOpen" :class="panel">
            <button v-for="language in languages" :key="language" :class="item(ui.language === language)" @click="setLanguage(language)">{{ languageNames[language] }}</button>
          </div>
        </div>

        <div v-if="!auth.isAuthed" class="relative">
          <button :class="iconBtn" :aria-label="ui.t('chooseTheme')" :aria-expanded="themeOpen" @click="themeOpen = !themeOpen; languageOpen = false">
            <svg v-if="ui.theme === 'dark'" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.7" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M20.5 15.5A8.5 8.5 0 0 1 8.5 3.5a8.5 8.5 0 1 0 12 12Z" />
            </svg>
            <svg v-else class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42" />
            </svg>
          </button>
          <div v-if="themeOpen" :class="panel">
            <button :class="item(ui.theme === 'light')" @click="setTheme('light')">☀ {{ ui.t('light') }}</button>
            <button :class="item(ui.theme === 'dark')" @click="setTheme('dark')">☾ {{ ui.t('dark') }}</button>
          </div>
        </div>

        <template v-if="auth.isAuthed">
          <button ref="avatarBtn" type="button" class="grid h-9 w-9 place-items-center rounded-full border border-brand-deep/20 bg-brand-deep text-xs font-semibold text-white transition hover:brightness-110 sm:h-10 sm:w-10 sm:text-sm"
            :aria-label="ui.t('openAccountMenu')" :aria-expanded="sidebarOpen" @click="sidebarOpen = true; languageOpen = false; themeOpen = false; open = false">
            <img v-if="auth.user?.avatar" :src="auth.user.avatar" :alt="auth.user.username" class="h-full w-full rounded-full object-cover" />
            <span v-else>{{ avatarLabel }}</span>
          </button>
          <RouterLink v-if="auth.isLandlord" to="/add-property" :class="[solidBtn, 'hidden sm:inline-flex']">{{ ui.t('addProperty') }}</RouterLink>
        </template>
        <template v-else>
          <RouterLink to="/login" :class="[ghostBtn, 'hidden sm:inline-flex']">{{ ui.t('signIn') }}</RouterLink>
          <RouterLink to="/register" :class="[solidBtn, 'hidden sm:inline-flex']">{{ ui.t('addProperty') }}</RouterLink>
        </template>
        <button class="grid h-8 w-8 place-items-center rounded-full border border-line bg-white text-ink transition hover:border-brand-deep sm:hidden"
          :aria-label="ui.t('menu')" :aria-expanded="open" @click="open = !open; languageOpen = false; themeOpen = false">
          <svg class="h-6 w-6" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 7h16M4 12h16M4 17h16" />
          </svg>
        </button>
      </div>
    </div>

    <div v-if="open" class="border-t border-line bg-white px-5 py-4 md:hidden" @click="open = false">
      <nav class="flex flex-col gap-1 text-sm">
        <RouterLink v-for="l in links" :key="l.to" :to="l.to" class="rounded-xl px-4 py-3 transition hover:bg-mist"
        :class="isActive(l.to) ? 'font-medium text-brand-deep' : 'text-ink hover:text-brand-deep'">{{ ui.t(l.key) }}</RouterLink>
        <div class="my-2 border-t border-line"></div>
        <template v-if="!auth.isAuthed">
          <RouterLink to="/login" class="rounded-xl px-4 py-3 text-ink hover:bg-mist">{{ ui.t('signIn') }}</RouterLink>
          <RouterLink to="/register" :class="solidBtn">{{ ui.t('addProperty') }}</RouterLink>
        </template>
        <RouterLink v-else-if="auth.isLandlord" to="/add-property" :class="solidBtn">{{ ui.t('addProperty') }}</RouterLink>
      </nav>
    </div>

    <!-- Account sidebar: same look as the pages (mist background, white cards, deep-blue profile card) -->
    <Teleport to="body">
      <Transition name="fade">
        <button v-if="sidebarOpen" type="button" class="fixed inset-0 z-[60] bg-ink/40 backdrop-blur-sm"
          :aria-label="ui.t('close')" @click="sidebarOpen = false"></button>
      </Transition>
      <Transition name="sidebar">
        <aside v-if="sidebarOpen" class="fixed inset-y-0 end-0 z-[61] flex w-[min(22rem,92vw)] flex-col overflow-y-auto rounded-s-3xl border-s border-line bg-mist shadow-2xl shadow-ink/20"
          :aria-label="ui.t('accountMenu')" aria-modal="true" role="dialog" @keydown.esc="sidebarOpen = false">

          <div class="flex items-center justify-between px-5 pt-5">
            <p class="eyebrow text-brand-deep">{{ ui.t('accountMenu') }}</p>
            <button ref="closeBtn" type="button"
              class="grid h-9 w-9 place-items-center rounded-full border border-line bg-white text-muted transition hover:border-brand-deep hover:text-brand-deep"
              :aria-label="ui.t('close')" @click="sidebarOpen = false">
              <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
            </button>
          </div>

          <!-- keep-dark: white text on the blue profile card -->
          <div class="keep-dark relative mx-5 mt-4 overflow-hidden rounded-3xl bg-brand-deep p-5">
            <svg class="pointer-events-none absolute -end-4 bottom-0 h-24 w-auto" viewBox="0 0 340 430" aria-hidden="true">
              <path d="M0 430V170A170 170 0 0 1 340 170V430Z" fill="#2f66b8" />
              <path d="M120 430V310a50 50 0 0 1 100 0V430Z" fill="#ffffff" opacity=".9" />
            </svg>
            <div class="relative flex items-center gap-3">
              <span class="grid h-12 w-12 shrink-0 place-items-center overflow-hidden rounded-full bg-white text-sm font-semibold text-brand-deep">
                <img v-if="auth.user?.avatar" :src="auth.user.avatar" :alt="auth.user.username" class="h-full w-full object-cover" />
                <span v-else>{{ avatarLabel }}</span>
              </span>
              <div class="min-w-0 pe-14">
                <p class="truncate text-sm font-semibold text-white">{{ auth.user?.username }}</p>
                <p class="truncate text-xs text-white/70">{{ auth.user?.email }}</p>
              </div>
            </div>
          </div>

          <nav class="mx-5 mt-4" :aria-label="ui.t('accountMenu')">
            <ul class="divide-y divide-line overflow-hidden rounded-3xl border border-line bg-white">
              <li v-for="m in menu" :key="m.to">
                <RouterLink :to="m.to" class="flex items-center gap-3 px-4 py-3.5 text-sm transition hover:bg-mist"
                  :class="isActive(m.to) ? 'bg-tint/40 font-medium text-brand-deep' : 'text-ink'" @click="sidebarOpen = false">
                  <span class="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-mist text-brand-deep">
                    <svg class="h-[18px] w-[18px]" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true"><path :d="m.d" /></svg>
                  </span>
                  <span class="min-w-0 flex-1">{{ m.label }}</span>
                  <span v-if="'badge' in m && m.badge" class="grid min-h-5 min-w-5 shrink-0 place-items-center rounded-full bg-red-600 px-1.5 text-[10px] font-bold leading-none text-white" :aria-label="ui.t('messageAlerts')">{{ m.badge > 99 ? '99+' : m.badge }}</span>
                  <svg class="ms-auto h-4 w-4 text-muted rtl:rotate-180" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true"><path d="m9 6 6 6-6 6" /></svg>
                </RouterLink>
              </li>
            </ul>
          </nav>

          <div class="mt-auto p-5">
            <button type="button"
              class="flex w-full items-center justify-center gap-2 rounded-2xl border border-red-200 bg-white px-4 py-3 text-sm font-medium text-red-700 transition hover:bg-red-50"
              @click="logout">
              <svg class="h-4 w-4 rtl:-scale-x-100" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 4H5.5A1.5 1.5 0 0 0 4 5.5v13A1.5 1.5 0 0 0 5.5 20H9M16 8l4 4-4 4M20 12H9" /></svg>
              {{ ui.t('signOut') }}
            </button>
            <p class="eyebrow mt-4 text-center text-muted">Discover · Explore · Live</p>
          </div>
        </aside>
      </Transition>
    </Teleport>
  </header>
</template>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 160ms ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.sidebar-enter-active,
.sidebar-leave-active {
  transition: transform 200ms ease;
}

.sidebar-enter-from,
.sidebar-leave-to {
  transform: translateX(100%);
}

:global([dir='rtl']) .sidebar-enter-from,
:global([dir='rtl']) .sidebar-leave-to {
  transform: translateX(-100%);
}
</style>