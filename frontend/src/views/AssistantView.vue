<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import api from '@/lib/api'
import { useUiStore } from '@/stores/ui'
import type {
  AssistantConversationMessage,
  AssistantConversationSummary,
  AssistantConversationTurn,
  AssistantRecommendation,
} from '@/types'

interface AssistantSocketEvent {
  type?: unknown
  id?: unknown
  role?: unknown
  content?: unknown
  status?: unknown
  recommendations?: unknown
  created_at?: unknown
}

const ui = useUiStore()
const conversations = ref<AssistantConversationSummary[]>([])
const activeConversationId = ref<number | null>(null)
const messages = ref<AssistantConversationMessage[]>([])
const draftMessage = ref('')
const loadingConversations = ref(false)
const loadingMessages = ref(false)
const sendingMessage = ref(false)
const sidebarOpen = ref(true)
const deletingConversationId = ref<number | null>(null)
const deleteTarget = ref<AssistantConversationSummary | null>(null)
const deletionSuccess = ref('')
const chatError = ref('')
const realtimeNotice = ref('')
const chatLog = ref<HTMLDivElement | null>(null)
const hasPendingReply = computed(() =>
  messages.value.some(
    (message) => message.role === 'assistant' && message.status === 'pending',
  ),
)

const suggestions = [
  'assistantSuggestionListings',
  'assistantSuggestionCreate',
  'assistantSuggestionPhotos',
]
let socket: WebSocket | null = null
let pollTimer: number | null = null
let conversationListPollTimer: number | null = null
let deleteSuccessTimer: number | null = null

function stopPendingPoll() {
  if (pollTimer !== null) window.clearInterval(pollTimer)
  pollTimer = null
}

function closeRealtimeConnection() {
  stopPendingPoll()
  if (socket) {
    socket.onclose = null
    socket.onerror = null
    socket.onmessage = null
    socket.close()
    socket = null
  }
}

function updateConversationListPolling() {
  const hasQueuedReply = conversations.value.some(
    (conversation) => conversation.last_message?.status === 'pending',
  )
  if (hasQueuedReply && conversationListPollTimer === null) {
    conversationListPollTimer = window.setInterval(() => {
      void loadConversations()
    }, 4000)
  } else if (!hasQueuedReply && conversationListPollTimer !== null) {
    window.clearInterval(conversationListPollTimer)
    conversationListPollTimer = null
  }
}

function errorText(reason: unknown): string {
  if (axios.isAxiosError(reason)) {
    const data = reason.response?.data as { detail?: unknown; message?: unknown } | undefined
    for (const value of [data?.detail, data?.message]) {
      if (typeof value === 'string') return value
    }
  }
  return ui.t('assistantFailed')
}

async function loadConversations() {
  loadingConversations.value = true
  try {
    const response = await api.get<AssistantConversationSummary[]>(
      '/assistant/conversations/',
    )
    conversations.value = response.data
    updateConversationListPolling()
  } catch (reason: unknown) {
    chatError.value = errorText(reason)
  } finally {
    loadingConversations.value = false
  }
}

async function loadConversationMessages(conversationId: number) {
  const response = await api.get<AssistantConversationMessage[]>(
    `/assistant/conversations/${conversationId}/messages/`,
  )
  if (activeConversationId.value === conversationId) {
    messages.value = response.data
  }
}

async function refreshPendingConversation(conversationId: number) {
  try {
    await loadConversationMessages(conversationId)
    if (!hasPendingReply.value) {
      stopPendingPoll()
      await loadConversations()
    }
  } catch (reason: unknown) {
    chatError.value = errorText(reason)
  }
}

function startPendingPoll(conversationId: number) {
  stopPendingPoll()
  if (!hasPendingReply.value) return
  void refreshPendingConversation(conversationId)
  pollTimer = window.setInterval(() => {
    if (activeConversationId.value === conversationId) {
      void refreshPendingConversation(conversationId)
    } else {
      stopPendingPoll()
    }
  }, 2500)
}

function handleSocketMessage(event: MessageEvent<string>, conversationId: number) {
  let data: AssistantSocketEvent
  try {
    data = JSON.parse(event.data) as AssistantSocketEvent
  } catch {
    chatError.value = ui.t('assistantRealtimeInvalid')
    return
  }
  if (
    data.type !== 'message'
    || typeof data.id !== 'number'
    || (data.role !== 'assistant' && data.role !== 'user')
    || typeof data.content !== 'string'
    || (data.status !== 'pending' && data.status !== 'complete' && data.status !== 'failed')
    || typeof data.created_at !== 'string'
    || activeConversationId.value !== conversationId
  ) {
    return
  }

  const update: AssistantConversationMessage = {
    id: data.id,
    role: data.role,
    content: data.content,
    status: data.status,
    recommendations: Array.isArray(data.recommendations)
      ? data.recommendations as AssistantRecommendation[]
      : [],
    created_at: data.created_at,
  }
  const index = messages.value.findIndex((message) => message.id === update.id)
  if (index >= 0) messages.value[index] = update
  else messages.value.push(update)
  messages.value.sort((left, right) => left.id - right.id)

  if (!hasPendingReply.value) {
    stopPendingPoll()
    void loadConversations()
  }
}

function connectRealtime(conversationId: number) {
  const token = localStorage.getItem('access')
  const apiBase = api.defaults.baseURL
  if (!token || !apiBase) {
    realtimeNotice.value = ui.t('assistantRealtimeFallback')
    return
  }

  const websocketBase = apiBase
    .replace(/^http/, 'ws')
    .replace(/\/api\/?$/, '')
  socket = new WebSocket(
    `${websocketBase}/ws/assistant/${conversationId}/?token=${encodeURIComponent(token)}`,
  )
  const activeSocket = socket
  activeSocket.onopen = () => {
    realtimeNotice.value = ''
  }
  activeSocket.onmessage = (event: MessageEvent<string>) =>
    handleSocketMessage(event, conversationId)
  activeSocket.onerror = () => {
    if (activeConversationId.value === conversationId) {
      realtimeNotice.value = ui.t('assistantRealtimeFallback')
      startPendingPoll(conversationId)
    }
  }
  activeSocket.onclose = () => {
    if (activeConversationId.value === conversationId && hasPendingReply.value) {
      realtimeNotice.value = ui.t('assistantRealtimeFallback')
      startPendingPoll(conversationId)
    }
  }
}

async function openConversation(conversationId: number) {
  closeRealtimeConnection()
  activeConversationId.value = conversationId
  messages.value = []
  chatError.value = ''
  realtimeNotice.value = ''
  loadingMessages.value = true
  try {
    await loadConversationMessages(conversationId)
    if (activeConversationId.value !== conversationId) return
    connectRealtime(conversationId)
    startPendingPoll(conversationId)
  } catch (reason: unknown) {
    chatError.value = errorText(reason)
  } finally {
    loadingMessages.value = false
  }
}

async function deleteConversation(conversationId: number) {
  if (deletingConversationId.value !== null) {
    return
  }
  deletingConversationId.value = conversationId
  chatError.value = ''
  try {
    await api.delete(`/assistant/conversations/${conversationId}/`)
    deleteTarget.value = null
    deletionSuccess.value = ui.t('assistantConversationDeleted')
    if (deleteSuccessTimer !== null) window.clearTimeout(deleteSuccessTimer)
    deleteSuccessTimer = window.setTimeout(() => {
      deletionSuccess.value = ''
      deleteSuccessTimer = null
    }, 3500)
    conversations.value = conversations.value.filter(
      (conversation) => conversation.id !== conversationId,
    )
    if (activeConversationId.value === conversationId) {
      closeRealtimeConnection()
      activeConversationId.value = null
      messages.value = []
      draftMessage.value = ''
    }
  } catch (reason: unknown) {
    chatError.value = errorText(reason)
  } finally {
    deletingConversationId.value = null
  }
}

function askDeleteConversation(conversation: AssistantConversationSummary) {
  deleteTarget.value = conversation
}

function cancelDeleteConversation() {
  if (deletingConversationId.value === null) deleteTarget.value = null
}

function handleDeleteKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') cancelDeleteConversation()
}

function startNewConversation() {
  closeRealtimeConnection()
  activeConversationId.value = null
  messages.value = []
  draftMessage.value = ''
  chatError.value = ''
  realtimeNotice.value = ''
}

async function sendMessage(messageText = draftMessage.value) {
  const message = messageText.trim()
  if (
    !message
    || sendingMessage.value
    || hasPendingReply.value
    || loadingMessages.value
  ) {
    return
  }

  const currentId = activeConversationId.value
  draftMessage.value = ''
  chatError.value = ''
  sendingMessage.value = true
  try {
    if (currentId === null) {
      const response = await api.post<AssistantConversationTurn>(
        '/assistant/conversations/',
        { message },
      )
      const conversationId = response.data.conversation.id
      activeConversationId.value = conversationId
      messages.value = response.data.messages
      await loadConversations()
      connectRealtime(conversationId)
      await loadConversationMessages(conversationId)
      startPendingPoll(conversationId)
    } else {
      const response = await api.post<AssistantConversationMessage[]>(
        `/assistant/conversations/${currentId}/messages/`,
        { message },
      )
      messages.value = response.data
      await loadConversations()
      await loadConversationMessages(currentId)
      startPendingPoll(currentId)
    }
  } catch (reason: unknown) {
    chatError.value = errorText(reason)
    if (activeConversationId.value !== null) {
      try {
        await loadConversationMessages(activeConversationId.value)
      } catch {
        chatError.value = ui.t('assistantFailed')
      }
    }
  } finally {
    sendingMessage.value = false
  }
}

watch(messages, async () => {
  await nextTick()
  if (chatLog.value) chatLog.value.scrollTop = chatLog.value.scrollHeight
}, { deep: true })

onMounted(() => {
  void loadConversations()
  window.addEventListener('keydown', handleDeleteKeydown)
})

onBeforeUnmount(() => {
  closeRealtimeConnection()
  if (conversationListPollTimer !== null) {
    window.clearInterval(conversationListPollTimer)
  }
  if (deleteSuccessTimer !== null) window.clearTimeout(deleteSuccessTimer)
  window.removeEventListener('keydown', handleDeleteKeydown)
})
</script>

<template>
  <main class="min-h-[calc(100dvh-4.5rem)] bg-mist">
    <div
      class="mx-auto grid min-h-[calc(100dvh-4.5rem)] max-w-[90rem] gap-4 px-4 py-5 sm:px-6 lg:gap-6 lg:px-8"
      :class="sidebarOpen
        ? 'grid-cols-1 lg:grid-cols-[17rem_minmax(0,1fr)]'
        : 'grid-cols-[3.25rem_minmax(0,1fr)] lg:grid-cols-[3.5rem_minmax(0,1fr)]'"
    >
      <aside
        id="assistant-history-panel"
        class="flex min-w-0 flex-col border-line"
        :class="sidebarOpen
          ? 'max-h-60 border-b pb-3 lg:sticky lg:top-24 lg:h-[calc(100dvh-7rem)] lg:max-h-none lg:border-b-0 lg:border-r lg:pr-4'
          : 'items-center border-r pr-2'"
      >
        <div
          class="flex items-center gap-2 py-2"
          :class="sidebarOpen ? 'justify-between' : 'justify-center'"
        >
          <button
            type="button"
            class="relative grid size-8 shrink-0 place-items-center text-muted transition hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-deep/40"
            :aria-label="sidebarOpen ? ui.t('assistantCloseHistory') : ui.t('assistantOpenHistory')"
            :title="sidebarOpen ? ui.t('assistantCloseHistory') : ui.t('assistantOpenHistory')"
            aria-controls="assistant-history-panel"
            :aria-expanded="sidebarOpen"
            @click="sidebarOpen = !sidebarOpen"
          >
            <svg v-if="sidebarOpen" viewBox="0 0 24 24" class="size-5 fill-none stroke-current" stroke-width="1.7" aria-hidden="true">
              <path stroke-linecap="round" stroke-linejoin="round" d="m14.5 6-6 6 6 6" />
            </svg>
            <svg v-else viewBox="0 0 24 24" class="size-5 fill-none stroke-current" stroke-width="1.7" aria-hidden="true">
              <path stroke-linecap="round" stroke-linejoin="round" d="m9.5 6 6 6-6 6" />
            </svg>
          </button>
          <h2 v-if="sidebarOpen" class="min-w-0 flex-1 text-sm font-semibold text-ink">
            {{ ui.t('assistantHistory') }}
          </h2>
        </div>
        <template v-if="sidebarOpen">
          <button
            type="button"
            class="mb-3 inline-flex w-full items-center gap-2 rounded-xl bg-white/70 px-3 py-2.5 text-left text-sm font-medium text-ink transition hover:bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-deep/40"
            @click="startNewConversation"
          >
            <svg viewBox="0 0 20 20" class="size-4 shrink-0 fill-current text-brand-deep" aria-hidden="true">
              <path d="M10 3a1 1 0 0 1 1 1v5h5a1 1 0 1 1 0 2h-5v5a1 1 0 1 1-2 0v-5H4a1 1 0 1 1 0-2h5V4a1 1 0 0 1 1-1Z" />
            </svg>
            {{ ui.t('assistantNewChat') }}
          </button>
          <p v-if="loadingConversations && !conversations.length" class="px-3 py-5 text-sm text-muted">
            {{ ui.t('assistantLoadingHistory') }}
          </p>
          <p v-else-if="!conversations.length" class="px-3 py-5 text-sm leading-6 text-muted">
            {{ ui.t('assistantNoHistory') }}
          </p>
          <nav v-else class="min-h-0 flex-1 space-y-1 overflow-y-auto" :aria-label="ui.t('assistantHistory')">
            <div
              v-for="conversation in conversations"
              :key="conversation.id"
              class="group flex items-center gap-1 rounded-xl pr-1 transition hover:bg-white/70"
              :class="activeConversationId === conversation.id
                ? 'bg-white/80 text-ink shadow-sm'
                : 'text-muted'"
            >
              <button
                type="button"
                class="min-w-0 flex-1 rounded-xl px-3 py-2.5 text-left"
                :aria-current="activeConversationId === conversation.id ? 'page' : undefined"
                @click="openConversation(conversation.id)"
              >
                <span class="block truncate text-sm font-medium">{{ conversation.title }}</span>
                <span class="mt-1 block truncate text-xs opacity-75">
                  {{
                    conversation.last_message?.status === 'pending'
                      ? ui.t('assistantThinking')
                      : conversation.last_message?.status === 'failed'
                        ? ui.t('assistantFailed')
                        : conversation.last_message?.content || ui.t('assistantNoHistory')
                  }}
                </span>
              </button>
              <button
                type="button"
                class="grid size-8 shrink-0 place-items-center rounded-lg text-muted opacity-70 transition hover:bg-red-500/10 hover:text-red-700 focus:opacity-100 focus:outline-none focus:ring-2 focus:ring-red-500/30 group-hover:opacity-100"
                :disabled="deletingConversationId === conversation.id"
                :aria-label="`${ui.t('assistantDeleteConversation')}: ${conversation.title}`"
                :title="ui.t('assistantDeleteConversation')"
                @click.stop="askDeleteConversation(conversation)"
              >
                <svg viewBox="0 0 24 24" class="size-4 fill-none stroke-current" stroke-width="1.8" aria-hidden="true">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M4 7h16M9 7V4h6v3m3 0-1 13H7L6 7m4 4v5m4-5v5" />
                </svg>
              </button>
            </div>
          </nav>
        </template>
      </aside>

      <section class="flex min-h-[calc(100dvh-8rem)] min-w-0 flex-col">
        <header class="pb-4">
          <p class="text-sm font-semibold text-brand-deep">DarWin AI</p>
        </header>

        <div
          v-if="messages.length === 0 && !loadingMessages"
          class="flex flex-1 flex-col items-center justify-center py-10 text-center"
        >
          <div
            class="mb-5 grid size-14 place-items-center rounded-2xl bg-gradient-to-br from-blue-500/15 via-violet-500/15 to-amber-400/20 text-brand-deep"
            aria-hidden="true"
          >
            <svg viewBox="0 0 24 24" class="size-7 fill-current">
              <path d="M12 2.8c.65 4.7 2.5 6.55 7.2 7.2-4.7.65-6.55 2.5-7.2 7.2-.65-4.7-2.5-6.55-7.2-7.2 4.7-.65 6.55-2.5 7.2-7.2Zm7.1 12.4c.25 1.8.9 2.45 2.7 2.7-1.8.25-2.45.9-2.7 2.7-.25-1.8-.9-2.45-2.7-2.7 1.8-.25 2.45-.9 2.7-2.7Z" />
            </svg>
          </div>
          <h2 class="text-3xl font-medium tracking-tight text-ink sm:text-4xl">
            {{ ui.t('assistantWelcome') }}
          </h2>
          <p class="mt-3 max-w-xl text-sm leading-6 text-muted sm:text-base">
            {{ ui.t('assistantIntro') }}
          </p>
          <div class="mt-7 grid w-full max-w-3xl gap-3 text-left sm:grid-cols-3">
            <button
              v-for="suggestion in suggestions"
              :key="suggestion"
              type="button"
              class="min-h-24 rounded-2xl border border-line bg-white p-4 text-sm leading-6 text-muted shadow-sm transition hover:-translate-y-0.5 hover:border-brand-deep/40 hover:text-ink"
              :disabled="sendingMessage"
              @click="sendMessage(ui.t(suggestion))"
            >
              {{ ui.t(suggestion) }}
            </button>
          </div>
        </div>

        <div
          v-else
          ref="chatLog"
          class="my-4 flex min-h-0 flex-1 flex-col gap-7 overflow-y-auto px-1 pb-5 sm:px-8"
          role="log"
          aria-live="polite"
          :aria-label="ui.t('assistantConversation')"
        >
          <p v-if="loadingMessages" class="my-auto text-center text-sm text-muted" role="status">
            {{ ui.t('assistantLoadingMessages') }}
          </p>
          <article
            v-for="entry in messages"
            :key="entry.id"
            class="flex gap-3"
            :class="entry.role === 'user' ? 'justify-end' : 'justify-start'"
          >
            <div
              v-if="entry.role === 'assistant'"
              class="mt-1 grid size-8 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-blue-500/15 to-violet-500/15 text-brand-deep"
              aria-hidden="true"
            >
              <svg viewBox="0 0 24 24" class="size-4 fill-current">
                <path d="M12 2.8c.65 4.7 2.5 6.55 7.2 7.2-4.7.65-6.55 2.5-7.2 7.2-.65-4.7-2.5-6.55-7.2-7.2 4.7-.65 6.55-2.5 7.2-7.2Z" />
              </svg>
            </div>
            <div
              class="min-w-0 max-w-[85%]"
              :class="entry.role === 'user' ? 'w-fit' : 'w-full'"
            >
              <div
                class="whitespace-pre-wrap text-sm leading-7 text-ink sm:text-base"
                :class="entry.role === 'user'
                  ? 'rounded-3xl bg-tint/40 px-5 py-3'
                  : 'py-2'"
              >
                <p v-if="entry.content">{{ entry.content }}</p>
                <p v-else-if="entry.status === 'pending'" class="text-muted" role="status">
                  {{ ui.t('assistantThinking') }}
                </p>
                <p v-else-if="entry.status === 'failed'" class="text-red-700" role="alert">
                  {{ ui.t('assistantFailed') }}
                </p>
              </div>

              <div
                v-if="entry.role === 'assistant' && entry.recommendations?.length"
                class="mt-3 grid max-w-3xl gap-3 sm:grid-cols-3"
              >
                <RouterLink
                  v-for="(recommendation, index) in entry.recommendations.slice(0, 3)"
                  :key="recommendation.id"
                  :to="{
                    path: '/explore',
                    query: {
                      building: String(recommendation.id),
                      q: recommendation.title,
                    },
                  }"
                  class="group rounded-2xl border border-line bg-white p-4 shadow-sm transition hover:-translate-y-0.5 hover:border-brand-deep/40 hover:shadow-md"
                >
                  <div class="flex items-center justify-between gap-2">
                    <span class="text-xs font-semibold text-brand-deep">
                      {{ ui.t('assistantTopPick') }} {{ index + 1 }}
                    </span>
                    <svg viewBox="0 0 24 24" class="size-4 fill-none stroke-current text-muted transition group-hover:translate-x-0.5 group-hover:text-brand-deep" stroke-width="1.8" aria-hidden="true">
                      <path stroke-linecap="round" stroke-linejoin="round" d="m9 18 6-6-6-6" />
                    </svg>
                  </div>
                  <h3 class="mt-2 line-clamp-2 text-sm font-semibold text-ink">
                    {{ recommendation.title }}
                  </h3>
                  <p class="mt-1 line-clamp-2 text-xs leading-5 text-muted">
                    {{ recommendation.address }}
                  </p>
                  <p
                    v-if="recommendation.room_categories.length"
                    class="mt-3 text-xs text-muted"
                  >
                    {{ recommendation.room_categories.join(' · ').replaceAll('_', ' ') }}
                  </p>
                </RouterLink>
              </div>
            </div>
          </article>
        </div>

        <p v-if="realtimeNotice" class="mb-2 text-center text-xs text-muted" role="status">
          {{ realtimeNotice }}
        </p>
        <p v-if="chatError" class="mb-2 text-center text-sm text-red-700" role="alert">
          {{ chatError }}
        </p>
        <form
          class="mx-auto mt-auto w-full max-w-3xl rounded-[1.75rem] border border-line bg-white p-3 shadow-[0_8px_32px_rgba(18,35,63,0.08)]"
          @submit.prevent="sendMessage()"
        >
          <label for="assistant-message" class="sr-only">{{ ui.t('assistantMessageLabel') }}</label>
          <textarea
            id="assistant-message"
            v-model="draftMessage"
            rows="2"
            maxlength="1000"
            class="w-full resize-none bg-transparent px-3 py-2 text-sm leading-6 text-ink outline-none placeholder:text-muted/70"
            :placeholder="ui.t('assistantMessagePlaceholder')"
            :disabled="sendingMessage || hasPendingReply || loadingMessages"
            @keydown.enter.exact.prevent="sendMessage()"
          />
          <div class="flex items-center justify-between gap-3 px-2 pb-1">
            <p class="text-xs text-muted">{{ ui.t('assistantLocalNote') }}</p>
            <button
              type="submit"
              class="grid size-10 shrink-0 place-items-center rounded-full bg-brand-deep text-white transition hover:opacity-90 disabled:opacity-40"
              :aria-label="sendingMessage || hasPendingReply ? ui.t('assistantThinking') : ui.t('sendMessage')"
              :disabled="sendingMessage || hasPendingReply || loadingMessages || !draftMessage.trim()"
            >
              <svg
                v-if="!sendingMessage && !hasPendingReply"
                viewBox="0 0 24 24"
                class="size-5 fill-current"
                aria-hidden="true"
              >
                <path d="M3.4 20.2 21 12 3.4 3.8 3 10.2l12.1 1.8L3 13.8l.4 6.4Z" />
              </svg>
              <span v-else class="size-4 animate-spin rounded-full border-2 border-white/40 border-t-white"></span>
            </button>
          </div>
        </form>
      </section>
    </div>

    <Teleport to="body">
      <Transition name="toast">
        <div
          v-if="deletionSuccess"
          class="fixed bottom-5 left-1/2 z-[110] flex -translate-x-1/2 items-center gap-3 rounded-full border border-emerald-500/20 bg-emerald-950 px-4 py-3 text-sm font-medium text-white shadow-xl"
          role="status"
          aria-live="polite"
        >
          <svg viewBox="0 0 24 24" class="size-5 shrink-0 fill-none stroke-emerald-300" stroke-width="2" aria-hidden="true">
            <path stroke-linecap="round" stroke-linejoin="round" d="m5 12 4 4L19 6" />
          </svg>
          {{ deletionSuccess }}
        </div>
      </Transition>
      <div
        v-if="deleteTarget"
        class="fixed inset-0 z-[100] grid place-items-center bg-navy/45 px-5 backdrop-blur-sm"
        role="presentation"
        @click.self="cancelDeleteConversation"
      >
        <section
          class="w-full max-w-md rounded-3xl border border-line bg-white p-6 shadow-2xl"
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="delete-conversation-title"
          aria-describedby="delete-conversation-description"
        >
          <div class="grid size-11 place-items-center rounded-full bg-red-500/10 text-red-700">
            <svg viewBox="0 0 24 24" class="size-5 fill-none stroke-current" stroke-width="1.8" aria-hidden="true">
              <path stroke-linecap="round" stroke-linejoin="round" d="M4 7h16M9 7V4h6v3m3 0-1 13H7L6 7m4 4v5m4-5v5" />
            </svg>
          </div>
          <h2 id="delete-conversation-title" class="mt-4 text-lg font-semibold text-ink">
            {{ ui.t('assistantDeleteConversation') }}
          </h2>
          <p id="delete-conversation-description" class="mt-2 text-sm leading-6 text-muted">
            {{ ui.t('assistantDeleteConfirm') }}
          </p>
          <p class="mt-3 truncate rounded-xl bg-mist px-3 py-2 text-sm font-medium text-ink">
            {{ deleteTarget.title }}
          </p>
          <div class="mt-6 flex justify-end gap-3">
            <button
              type="button"
              class="rounded-full border border-line px-4 py-2.5 text-sm font-semibold text-ink transition hover:bg-mist"
              :disabled="deletingConversationId !== null"
              @click="cancelDeleteConversation"
            >
              {{ ui.t('cancel') }}
            </button>
            <button
              type="button"
              class="inline-flex min-w-24 items-center justify-center rounded-full bg-red-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-red-700 disabled:opacity-60"
              :disabled="deletingConversationId !== null"
              @click="deleteConversation(deleteTarget.id)"
            >
              <span
                v-if="deletingConversationId === deleteTarget.id"
                class="size-4 animate-spin rounded-full border-2 border-white/40 border-t-white"
                aria-hidden="true"
              />
              <span v-else>{{ ui.t('delete') }}</span>
            </button>
          </div>
        </section>
      </div>
    </Teleport>
  </main>
</template>
