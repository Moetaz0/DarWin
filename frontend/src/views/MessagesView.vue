<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '@/lib/api'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import type { Conversation, Message, NearbyUser } from '@/types'

interface BlockedUser {
  user_id: number
  username: string
}

const auth = useAuthStore()
const ui = useUiStore()
const route = useRoute()
const router = useRouter()
const conversations = ref<Conversation[]>([])
const nearbyUsers = ref<NearbyUser[]>([])
const blockedUserIds = ref<number[]>([])
const messages = ref<Message[]>([])
const searchQuery = ref('')
const activeFilter = ref<'all' | 'unread' | 'requests'>('all')
const socket = shallowRef<WebSocket | null>(null)
const selectedId = ref<number | null>(null)
const showConversationList = ref(true)
const showInfoPanel = ref(true)
const blockConfirmationOpen = ref(false)
const blockTargetUserId = ref<number | null>(null)
const chatWidth = ref(0)
const loading = ref(true)
const sending = ref(false)
const error = ref('')
const draft = ref('')
const requestText = ref('')
const selectedPhoto = shallowRef<File | null>(null)
const photoPreviewUrl = ref('')
const photoInput = ref<HTMLInputElement | null>(null)
const messageList = ref<HTMLElement | null>(null)
const chatLayout = ref<HTMLElement | null>(null)
const layoutObserver = shallowRef<ResizeObserver | null>(null)
let reconnectTimer: number | undefined
let messageSyncTimer: number | undefined
let conversationSyncTimer: number | undefined
let reconnectAttempt = 0
let activeConversationId: number | null = null
let conversationSyncInFlight = false
const messageSyncInFlight = new Set<number>()
const infoPanelFits = computed(() => chatWidth.value >= 1120)
const infoPanelVisible = computed(() => infoPanelFits.value && showInfoPanel.value)

const requestedUserId = computed(() => {
  const id = Number(route.query.userId)
  return Number.isSafeInteger(id) && id > 0 ? id : null
})
const requestedUser = computed(() =>
  nearbyUsers.value.find((user) => user.id === requestedUserId.value) ?? null,
)
const filteredConversations = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()
  return conversations.value.filter((conversation) => {
    const incomingRequest = conversation.status === 'pending'
      && conversation.created_by !== auth.user?.id
    if (activeFilter.value === 'unread' && conversation.unread_count < 1) return false
    if (activeFilter.value === 'requests' && !incomingRequest) return false
    if (!query) return true
    const participant = otherParticipant(conversation)
    return `${participant?.username ?? ''} ${conversation.request_message}`.toLowerCase().includes(query)
  })
})
const selectedConversation = computed(() =>
  conversations.value.find((conversation) => conversation.id === selectedId.value) ?? null,
)
const selectedParticipantId = computed(() =>
  selectedConversation.value
    ? otherParticipant(selectedConversation.value)?.id ?? null
    : requestedUser.value?.id ?? null,
)
const selectedUserIsBlocked = computed(() =>
  selectedParticipantId.value !== null
  && blockedUserIds.value.includes(selectedParticipantId.value),
)
const canSendMessage = computed(() =>
  Boolean(draft.value.trim() || selectedPhoto.value)
  && !sending.value
  && !selectedUserIsBlocked.value,
)
const isIncomingRequest = computed(() =>
  selectedConversation.value?.status === 'pending'
  && selectedConversation.value.created_by !== auth.user?.id,
)
const field = 'w-full rounded-2xl border border-line bg-white px-4 py-3 text-sm text-ink outline-none transition focus:border-brand-deep focus:ring-4 focus:ring-brand-deep/10'
const button = 'inline-flex items-center justify-center rounded-full bg-brand-deep px-5 py-2.5 text-sm font-semibold text-white transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-60'

function otherParticipant(conversation: Conversation) {
  return conversation.participant_profiles.find((participant) => participant.id !== auth.user?.id)
}

function initials(username: string) {
  return [...username.trim()].slice(0, 2).join('').toUpperCase() || 'U'
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat(ui.language, { dateStyle: 'short', timeStyle: 'short' }).format(new Date(value))
}

function newerMessage(current: Message | null, incoming: Message | null): Message | null {
  if (!current) return incoming
  if (!incoming) return current
  const timeDifference = Date.parse(incoming.created_at) - Date.parse(current.created_at)
  return timeDifference > 0 || (timeDifference === 0 && incoming.id > current.id)
    ? incoming
    : current
}

function mergeConversations(incoming: Conversation[]) {
  const currentById = new Map(conversations.value.map((conversation) => [conversation.id, conversation]))
  conversations.value = incoming.map((conversation) => {
    const current = currentById.get(conversation.id)
    return current
      ? {
          ...conversation,
          last_message: newerMessage(current.last_message, conversation.last_message),
        }
      : conversation
  })
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isChatMessage(value: unknown): value is Message & { type: 'message' } {
  if (!isRecord(value)) return false
  return value.type === 'message'
    && Number.isInteger(value.id)
    && Number.isInteger(value.conversation)
    && Number.isInteger(value.sender)
    && typeof value.content === 'string'
    && (typeof value.image === 'string' || value.image === null)
    && typeof value.created_at === 'string'
}

function releasePhoto() {
  if (photoPreviewUrl.value) URL.revokeObjectURL(photoPreviewUrl.value)
  photoPreviewUrl.value = ''
  selectedPhoto.value = null
  if (photoInput.value) photoInput.value.value = ''
}

function disconnectSocket() {
  if (reconnectTimer !== undefined) window.clearTimeout(reconnectTimer)
  reconnectTimer = undefined
  activeConversationId = null
  reconnectAttempt = 0
  const activeSocket = socket.value
  socket.value = null
  activeSocket?.close()
}

function scheduleSocketReconnect(conversationId: number) {
  if (activeConversationId !== conversationId || reconnectTimer !== undefined) return
  const delay = Math.min(1000 * (2 ** reconnectAttempt), 30_000)
  reconnectAttempt += 1
  reconnectTimer = window.setTimeout(() => {
    reconnectTimer = undefined
    if (activeConversationId === conversationId) openSocket(conversationId)
  }, delay)
}

function openSocket(conversationId: number) {
  const token = localStorage.getItem('access')
  const apiBaseUrl = api.defaults.baseURL
  if (!token || !apiBaseUrl) {
    scheduleSocketReconnect(conversationId)
    return
  }

  try {
    const socketUrl = new URL(`/ws/messages/${conversationId}/`, apiBaseUrl)
    socketUrl.protocol = socketUrl.protocol === 'https:' ? 'wss:' : 'ws:'
    socketUrl.searchParams.set('token', token)

    const connection = new WebSocket(socketUrl)
    socket.value = connection
    connection.onopen = () => {
      if (socket.value !== connection) return
      reconnectAttempt = 0
      void syncMessages(conversationId, false)
    }
    connection.onmessage = (event: MessageEvent<string>) => {
      let payload: unknown
      try {
        payload = JSON.parse(event.data)
      } catch (cause) {
        console.error('Received an invalid realtime message event.', cause)
        return
      }

      if (isChatMessage(payload) && payload.conversation === selectedId.value) {
        addMessages([payload])
        if (payload.sender !== auth.user?.id) void markConversationRead(payload.conversation)
      }
    }
    connection.onerror = () => {
      if (socket.value === connection) connection.close()
    }
    connection.onclose = () => {
      if (socket.value !== connection) return
      socket.value = null
      scheduleSocketReconnect(conversationId)
    }
  } catch (cause) {
    console.error('Unable to open the realtime chat connection.', cause)
    scheduleSocketReconnect(conversationId)
  }
}

function connectSocket(conversationId: number) {
  disconnectSocket()
  activeConversationId = conversationId
  openSocket(conversationId)
}

function addMessages(incoming: Message[]): boolean {
  const messageMap = new Map(messages.value.map((message) => [message.id, message]))
  for (const message of incoming) messageMap.set(message.id, message)
  const updatedMessages = [...messageMap.values()].sort((left, right) =>
    left.created_at.localeCompare(right.created_at) || left.id - right.id)
  const hasNewMessages = updatedMessages.length > messages.value.length
  messages.value = updatedMessages
  const latestMessage = updatedMessages[updatedMessages.length - 1]
  const conversation = conversations.value.find((item) => item.id === selectedId.value)
  if (latestMessage && conversation) {
    conversation.last_message = newerMessage(conversation.last_message, latestMessage)
  }
  if (hasNewMessages) {
    void scrollToLatestMessage()
    window.dispatchEvent(new Event('darwin-messages-updated'))
  }
  return hasNewMessages
}

function startBackgroundSync(conversationId: number) {
  if (messageSyncTimer !== undefined) window.clearInterval(messageSyncTimer)
  messageSyncTimer = window.setInterval(() => {
    if (socket.value?.readyState !== WebSocket.OPEN) void syncMessages(conversationId, false)
  }, 3000)
  startConversationSync()
}

function startConversationSync() {
  if (conversationSyncTimer !== undefined) return
  conversationSyncTimer = window.setInterval(() => { void refreshConversations() }, 5000)
}

function stopMessageSync() {
  if (messageSyncTimer !== undefined) window.clearInterval(messageSyncTimer)
  messageSyncTimer = undefined
}

function stopBackgroundSync() {
  stopMessageSync()
  if (conversationSyncTimer !== undefined) window.clearInterval(conversationSyncTimer)
  conversationSyncTimer = undefined
}

async function scrollToLatestMessage() {
  await nextTick()
  if (messageList.value) messageList.value.scrollTop = messageList.value.scrollHeight
}

async function markConversationRead(conversationId: number) {
  try {
    await api.post(`/messages/conversations/${conversationId}/read/`)
    const conversation = conversations.value.find((item) => item.id === conversationId)
    if (conversation) conversation.unread_count = 0
    window.dispatchEvent(new Event('darwin-messages-updated'))
  } catch (cause) {
    error.value = 'messagesLoadFailed'
    console.error('Unable to mark conversation as read.', cause)
  }
}

async function syncMessages(conversationId: number, reportError: boolean) {
  if (messageSyncInFlight.has(conversationId)) return
  messageSyncInFlight.add(conversationId)
  try {
    const { data } = await api.get<Message[]>(`/messages/conversations/${conversationId}/messages/`)
    const conversation = conversations.value.find((item) => item.id === conversationId)
    if (conversation?.request_message) {
      const requestMessageExists = data.some((message) =>
        message.sender === conversation.created_by
        && message.content === conversation.request_message,
      )
      if (!requestMessageExists) {
        data.unshift({
          id: -conversation.id,
          conversation: conversation.id,
          sender: conversation.created_by,
          content: conversation.request_message,
          image: null,
          created_at: conversation.created_at,
        })
      }
    }
    if (selectedId.value === conversationId) {
      const receivedIncomingMessage = data.some((message) =>
        message.sender !== auth.user?.id
        && !messages.value.some((current) => current.id === message.id),
      )
      addMessages(data)
      if (receivedIncomingMessage) void markConversationRead(conversationId)
    }
  } catch (cause) {
    if (reportError) error.value = 'messagesLoadFailed'
    console.error('Unable to sync conversation messages.', cause)
  } finally {
    messageSyncInFlight.delete(conversationId)
  }
}

async function fetchMessages(conversationId: number) {
  messages.value = []
  error.value = ''
  await syncMessages(conversationId, true)
}

async function refreshConversations() {
  if (conversationSyncInFlight) return
  conversationSyncInFlight = true
  try {
    const { data } = await api.get<Conversation[]>('/messages/conversations/')
    const currentStatus = selectedConversation.value?.status
    mergeConversations(data)
    const selected = selectedConversation.value
    if (selected?.status === 'accepted' && currentStatus !== 'accepted') {
      if (!blockedUserIds.value.includes(otherParticipant(selected)?.id ?? -1)) {
        await markConversationRead(selected.id)
        await fetchMessages(selected.id)
        connectSocket(selected.id)
        startBackgroundSync(selected.id)
      }
    } else if (selected && selected.status !== 'accepted') {
      if (activeConversationId !== null) disconnectSocket()
      stopMessageSync()
      messages.value = []
    }
  } catch (cause) {
    console.error('Unable to sync conversation updates.', cause)
  } finally {
    conversationSyncInFlight = false
  }
}

async function selectConversation(conversation: Conversation) {
  disconnectSocket()
  stopBackgroundSync()
  releasePhoto()
  selectedId.value = conversation.id
  showConversationList.value = false
  if (conversation.status === 'accepted' && !blockedUserIds.value.includes(otherParticipant(conversation)?.id ?? -1)) {
    await markConversationRead(conversation.id)
    await fetchMessages(conversation.id)
    connectSocket(conversation.id)
    startBackgroundSync(conversation.id)
  } else {
    messages.value = []
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [conversationResponse, blockedResponse] = await Promise.all([
      api.get<Conversation[]>('/messages/conversations/'),
      api.get<BlockedUser[]>('/messages/users/blocked/'),
    ])
    mergeConversations(conversationResponse.data)
    blockedUserIds.value = blockedResponse.data.map((blocked) => blocked.user_id)

    const targetUserId = requestedUserId.value
    if (targetUserId) {
      const existing = conversations.value.find((conversation) =>
        conversation.participants.includes(targetUserId),
      )
      if (existing) {
        await selectConversation(existing)
        return
      }

      const { data } = await api.get<{ users: NearbyUser[] }>('/users/nearby/')
      nearbyUsers.value = data.users
      showConversationList.value = false
      window.dispatchEvent(new Event('darwin-messages-updated'))
      return
    }

    const firstAccepted = conversations.value.find((conversation) =>
      conversation.status === 'accepted'
      && !blockedUserIds.value.includes(otherParticipant(conversation)?.id ?? -1),
    )
    if (firstAccepted) await selectConversation(firstAccepted)
    else {
      const firstConversation = conversations.value[0]
      if (firstConversation) await selectConversation(firstConversation)
    }
  } catch (cause) {
    error.value = 'messagesLoadFailed'
    console.error('Unable to load conversations.', cause)
  } finally {
    loading.value = false
  }
}

async function sendMessage() {
  const conversation = selectedConversation.value
  const content = draft.value.trim()
  const image = selectedPhoto.value
  if (!conversation || conversation.status !== 'accepted' || (!content && !image) || selectedUserIsBlocked.value) return

  sending.value = true
  error.value = ''
  try {
    const payload = new FormData()
    if (content) payload.append('content', content)
    if (image) payload.append('image', image)
    const { data } = await api.post<Message>(
      `/messages/conversations/${conversation.id}/messages/`,
      payload,
    )
    addMessages([data])
    draft.value = ''
    releasePhoto()
    await scrollToLatestMessage()
    window.dispatchEvent(new Event('darwin-messages-updated'))
  } catch (cause) {
    error.value = 'messageSendFailed'
    console.error('Unable to send message.', cause)
  } finally {
    sending.value = false
  }
}

function onPhotoSelected(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  if (!['image/jpeg', 'image/png', 'image/gif', 'image/webp'].includes(file.type)) {
    error.value = 'photoMustBeImage'
    input.value = ''
    return
  }
  if (file.size > 5 * 1024 * 1024) {
    error.value = 'photoTooLarge'
    input.value = ''
    return
  }

  error.value = ''
  releasePhoto()
  selectedPhoto.value = file
  photoPreviewUrl.value = URL.createObjectURL(file)
}

async function createRequest() {
  const recipient = requestedUser.value
  const initialMessage = requestText.value.trim()
  if (!recipient || !initialMessage || selectedUserIsBlocked.value) return

  sending.value = true
  error.value = ''
  try {
    const { data } = await api.post<Conversation>('/messages/conversations/', {
      participant_ids: [recipient.id],
      initial_message: initialMessage,
    })
    data.last_message = {
      id: -data.id,
      conversation: data.id,
      sender: data.created_by,
      content: data.request_message,
      image: null,
      created_at: data.created_at,
    }
    conversations.value.unshift(data)
    selectedId.value = data.id
    requestText.value = ''
    await router.replace({ name: 'messages' })
    showConversationList.value = false
  } catch (cause) {
    error.value = 'requestSendFailed'
    console.error('Unable to send conversation request.', cause)
  } finally {
    sending.value = false
  }
}

async function respond(action: 'accept' | 'decline') {
  const conversation = selectedConversation.value
  if (!conversation) return
  sending.value = true
  error.value = ''
  try {
    const { data } = await api.post<{ id: number; status: Conversation['status'] }>(
      `/messages/conversations/${conversation.id}/respond/`,
      { action },
    )
    conversation.status = data.status
    window.dispatchEvent(new Event('darwin-messages-updated'))
    if (action === 'accept') {
      await markConversationRead(conversation.id)
      await fetchMessages(conversation.id)
      connectSocket(conversation.id)
      startBackgroundSync(conversation.id)
    }
  } catch (cause) {
    error.value = 'requestResponseFailed'
    console.error('Unable to respond to conversation request.', cause)
  } finally {
    sending.value = false
  }
}

async function updateBlockStatus(userId: number, shouldBlock: boolean) {
  sending.value = true
  error.value = ''
  try {
    if (shouldBlock) {
      await api.post(`/messages/users/${userId}/block/`)
      blockedUserIds.value = [...new Set([...blockedUserIds.value, userId])]
      if (selectedParticipantId.value === userId) {
        disconnectSocket()
        stopMessageSync()
        messages.value = []
        releasePhoto()
      }
    } else {
      await api.delete(`/messages/users/${userId}/block/`)
      blockedUserIds.value = blockedUserIds.value.filter((id) => id !== userId)
      if (
        selectedParticipantId.value === userId
        && selectedConversation.value?.status === 'accepted'
      ) {
        await fetchMessages(selectedConversation.value.id)
        connectSocket(selectedConversation.value.id)
        startBackgroundSync(selectedConversation.value.id)
      }
    }
  } catch (cause) {
    error.value = 'blockUserFailed'
    console.error('Unable to update blocked users.', cause)
  } finally {
    sending.value = false
  }
}

function toggleBlock() {
  const userId = selectedParticipantId.value
  if (!userId || sending.value) return

  if (selectedUserIsBlocked.value) {
    void updateBlockStatus(userId, false)
    return
  }

  blockTargetUserId.value = userId
  blockConfirmationOpen.value = true
}

function cancelBlockConfirmation() {
  blockConfirmationOpen.value = false
  blockTargetUserId.value = null
}

function confirmBlock() {
  const userId = blockTargetUserId.value
  cancelBlockConfirmation()
  if (userId !== null) void updateBlockStatus(userId, true)
}

function backToConversations() {
  showConversationList.value = true
  disconnectSocket()
  stopMessageSync()
}

watch(messages, () => { void scrollToLatestMessage() }, { deep: false })

onMounted(() => {
  if (chatLayout.value) {
    layoutObserver.value = new ResizeObserver(([entry]) => {
      if (entry) chatWidth.value = entry.contentRect.width
    })
    layoutObserver.value.observe(chatLayout.value)
  }
  window.addEventListener('online', reconnectActiveSocket)
  document.addEventListener('visibilitychange', syncWhenVisible)
  startConversationSync()
  void load()
})
onBeforeUnmount(() => {
  disconnectSocket()
  stopBackgroundSync()
  releasePhoto()
  layoutObserver.value?.disconnect()
  window.removeEventListener('online', reconnectActiveSocket)
  document.removeEventListener('visibilitychange', syncWhenVisible)
})

function reconnectActiveSocket() {
  if (activeConversationId !== null && socket.value?.readyState !== WebSocket.OPEN) {
    if (reconnectTimer !== undefined) window.clearTimeout(reconnectTimer)
    reconnectTimer = undefined
    reconnectAttempt = 0
    openSocket(activeConversationId)
  }
}

function syncWhenVisible() {
  if (document.visibilityState !== 'visible') return
  void refreshConversations()
  if (selectedId.value !== null) void syncMessages(selectedId.value, false)
  reconnectActiveSocket()
}
</script>

<template>
  <section class="h-full min-h-0 w-full overflow-hidden bg-white">
      <div
        ref="chatLayout"
        :class="['grid h-full min-h-0 w-full overflow-hidden bg-white', infoPanelVisible ? 'grid-cols-1 md:grid-cols-[17rem_minmax(0,1fr)_18rem]' : 'grid-cols-1 md:grid-cols-[17rem_minmax(0,1fr)]']"
      >
        <aside :class="['min-h-0 flex-col border-e border-line bg-white', showConversationList ? 'flex' : 'hidden md:flex']">
          <div class="border-b border-line px-4 py-4">
            <div class="flex items-center justify-between">
              <h2 class="text-2xl font-bold tracking-tight text-ink">{{ ui.t('messages') }}</h2>
              <span class="rounded-full bg-mist px-3 py-1 text-xs font-medium text-muted">{{ conversations.length }}</span>
            </div>
            <label class="relative mt-4 block">
              <span class="sr-only">{{ ui.t('searchMessenger') }}</span>
              <svg class="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path stroke-linecap="round" d="m16 16 4 4" /></svg>
              <input v-model="searchQuery" type="search" :placeholder="ui.t('searchMessenger')" class="w-full rounded-full bg-mist py-2.5 pe-4 ps-9 text-sm text-ink outline-none focus:ring-2 focus:ring-brand-deep/20" />
            </label>
            <div class="mt-4 flex gap-1 overflow-x-auto" role="tablist" :aria-label="ui.t('conversations')">
              <button v-for="filter in (['all', 'unread', 'requests'] as const)" :key="filter" type="button" role="tab" :aria-selected="activeFilter === filter" class="shrink-0 rounded-full px-3 py-1.5 text-xs font-semibold transition" :class="activeFilter === filter ? 'bg-brand-deep/10 text-brand-deep' : 'text-muted hover:bg-mist'" @click="activeFilter = filter">{{ ui.t(filter) }}</button>
            </div>
          </div>
          <p v-if="loading" class="p-5 text-sm text-muted">{{ ui.t('loadingConversations') }}</p>
          <p v-else-if="!conversations.length && !requestedUserId" class="m-4 rounded-2xl bg-mist p-4 text-sm text-muted">{{ ui.t('noConversations') }}</p>
          <p v-else-if="!filteredConversations.length" class="m-4 rounded-2xl bg-mist p-4 text-sm text-muted">{{ ui.t(activeFilter === 'unread' ? 'noUnreadMessages' : activeFilter === 'requests' ? 'noPendingRequests' : 'noConversationsMatch') }}</p>
          <nav v-else class="min-h-0 flex-1 overflow-y-auto" :aria-label="ui.t('conversations')">
            <button
              v-for="conversation in filteredConversations"
              :key="conversation.id"
              type="button"
              class="flex w-full items-center gap-3 border-b border-line px-3 py-3.5 text-start transition hover:bg-mist/80"
              :class="selectedId === conversation.id ? 'bg-tint/30' : ''"
              @click="selectConversation(conversation)"
            >
              <span class="grid size-12 shrink-0 place-items-center overflow-hidden rounded-full bg-brand-deep/10 text-sm font-semibold text-brand-deep">
                <img v-if="otherParticipant(conversation)?.avatar" :src="otherParticipant(conversation)?.avatar ?? ''" alt="" class="size-full object-cover" />
                <span v-else>{{ initials(otherParticipant(conversation)?.username ?? ui.t('conversation')) }}</span>
              </span>
              <span class="min-w-0 flex-1">
                <span class="flex items-center justify-between gap-2">
                  <span class="truncate font-semibold text-ink">{{ otherParticipant(conversation)?.username ?? ui.t('conversation') }}</span>
                  <span v-if="conversation.unread_count" class="grid size-5 shrink-0 place-items-center rounded-full bg-red-600 text-[10px] font-bold text-white">{{ conversation.unread_count > 99 ? '99+' : conversation.unread_count }}</span>
                  <span v-else-if="conversation.status === 'pending' && conversation.created_by !== auth.user?.id" class="size-2.5 shrink-0 rounded-full bg-red-600" :aria-label="ui.t('incomingRequest')"></span>
                </span>
                <span class="mt-1 block truncate text-sm text-muted">{{ conversation.last_message ? (conversation.last_message.content || ui.t('sharedPhoto')) : ui.t('noMessagesYet') }}</span>
              </span>
            </button>
          </nav>
          <p v-if="error && !selectedConversation && !requestedUser" role="alert" class="m-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{{ ui.t(error) }}</p>
        </aside>

        <main :class="['min-h-0 min-w-0 flex-col bg-white', showConversationList ? 'hidden md:flex' : 'flex']">
          <div v-if="error && (selectedConversation || requestedUser)" role="alert" class="m-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 sm:m-4">{{ ui.t(error) }}</div>

          <div v-if="requestedUser && !selectedConversation" class="m-auto w-full max-w-xl p-5 sm:p-10">
            <button type="button" class="mb-5 text-sm font-medium text-brand-deep md:hidden" @click="backToConversations">← {{ ui.t('conversations') }}</button>
            <div class="flex items-center gap-3">
              <span class="grid size-12 place-items-center rounded-full bg-brand-deep/10 font-semibold text-brand-deep">{{ initials(requestedUser.username) }}</span>
              <div>
                <h2 class="text-xl font-semibold text-ink">{{ ui.t('messageUser') }} · {{ requestedUser.username }}</h2>
                <p class="text-sm text-muted">{{ ui.t('requestIntro') }}</p>
              </div>
            </div>
            <p v-if="selectedUserIsBlocked" class="mt-6 rounded-2xl bg-amber-50 p-4 text-sm text-amber-900">{{ ui.t('userBlockedNotice') }}</p>
            <form v-else class="mt-6 space-y-4" @submit.prevent="createRequest">
              <label class="block text-sm font-medium text-ink">
                {{ ui.t('initialMessage') }}
                <textarea v-model="requestText" :class="[field, 'mt-2 min-h-32 resize-y']" maxlength="1000" required />
              </label>
              <button :class="button" type="submit" :disabled="sending || !requestText.trim()">
                {{ sending ? ui.t('sending') : ui.t('sendRequest') }}
              </button>
              <button type="button" class="ms-2 rounded-full border border-line px-5 py-2.5 text-sm font-medium text-ink disabled:opacity-60" :disabled="sending" @click="toggleBlock">{{ ui.t('blockUser') }}</button>
            </form>
            <button v-if="selectedUserIsBlocked" type="button" class="mt-4 rounded-full border border-line px-5 py-2.5 text-sm font-medium text-ink disabled:opacity-60" :disabled="sending" @click="toggleBlock">{{ ui.t('unblockUser') }}</button>
          </div>

          <template v-else-if="selectedConversation">
            <header class="flex min-h-[4.75rem] items-center gap-3 border-b border-line bg-white px-3 py-3 sm:px-5">
              <button type="button" class="rounded-full px-2 py-2 text-sm font-medium text-brand-deep md:hidden" :aria-label="ui.t('conversations')" @click="backToConversations">←</button>
              <span class="grid size-10 shrink-0 place-items-center overflow-hidden rounded-full bg-brand-deep/10 text-sm font-semibold text-brand-deep">
                <img v-if="otherParticipant(selectedConversation)?.avatar" :src="otherParticipant(selectedConversation)?.avatar ?? ''" alt="" class="size-full object-cover" />
                <span v-else>{{ initials(otherParticipant(selectedConversation)?.username ?? ui.t('conversation')) }}</span>
              </span>
              <div class="min-w-0 flex-1">
                <h2 class="truncate font-semibold text-ink">{{ otherParticipant(selectedConversation)?.username ?? ui.t('conversation') }}</h2>
              </div>
              <button
                v-if="selectedParticipantId"
                type="button"
                class="rounded-full border border-line px-3 py-2 text-xs font-medium text-ink transition hover:border-red-300 hover:text-red-700 disabled:opacity-60 sm:px-4 sm:text-sm"
                :disabled="sending"
                @click="toggleBlock"
              >{{ selectedUserIsBlocked ? ui.t('unblockUser') : ui.t('blockUser') }}</button>
              <button v-if="infoPanelFits" type="button" class="grid size-9 shrink-0 place-items-center rounded-full bg-mist text-muted transition hover:text-brand-deep" :aria-label="ui.t('chatInfo')" :aria-expanded="infoPanelVisible" @click="showInfoPanel = !showInfoPanel">
                <svg viewBox="0 0 24 24" fill="currentColor" class="size-5" aria-hidden="true"><circle cx="12" cy="12" r="10" /><path fill="white" d="M11 10h2v7h-2zm0-4h2v2h-2z" /></svg>
              </button>
            </header>

            <div v-if="selectedUserIsBlocked" class="m-4 rounded-2xl bg-amber-50 p-4 text-sm text-amber-900">{{ ui.t('userBlockedNotice') }}</div>
            <div v-else-if="selectedConversation.status === 'pending'" class="flex min-h-0 flex-1 flex-col bg-[#f7f8fb]">
              <div class="mx-4 mt-4 rounded-2xl bg-white p-4 shadow-sm sm:mx-6">
                <p class="font-medium text-ink">{{ isIncomingRequest ? ui.t('incomingRequest') : ui.t('requestPending') }}</p>
                <div v-if="isIncomingRequest" class="mt-3 flex flex-wrap gap-3">
                  <button :class="button" :disabled="sending" @click="respond('accept')">{{ ui.t('acceptRequest') }}</button>
                  <button class="rounded-full border border-line px-5 py-2.5 text-sm font-medium text-ink disabled:opacity-60" :disabled="sending" @click="respond('decline')">{{ ui.t('declineRequest') }}</button>
                </div>
              </div>
              <div ref="messageList" class="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-3 py-5 sm:px-6" aria-live="polite">
                <div class="flex" :class="selectedConversation.created_by === auth.user?.id ? 'justify-end' : 'justify-start'">
                  <article class="max-w-[88%] rounded-2xl px-4 py-3 shadow-sm sm:max-w-[72%]"
                    :class="selectedConversation.created_by === auth.user?.id ? 'rounded-br-md bg-brand-deep text-white' : 'rounded-bl-md bg-white text-ink'">
                    <p class="whitespace-pre-wrap break-words text-sm">{{ selectedConversation.request_message }}</p>
                    <time class="mt-1 block text-end text-[10px] opacity-70" :datetime="selectedConversation.created_at">{{ formatDate(selectedConversation.created_at) }}</time>
                  </article>
                </div>
              </div>
            </div>
            <p v-else-if="selectedConversation.status === 'declined'" class="m-4 rounded-2xl bg-white p-5 text-sm text-muted sm:m-6">{{ ui.t('requestDeclined') }}</p>
            <div v-else ref="messageList" class="min-h-0 flex-1 space-y-3 overflow-y-auto bg-white px-3 py-5 sm:px-6" aria-live="polite">
              <p v-if="!messages.length" class="mt-8 text-center text-sm text-muted">{{ ui.t('noMessagesYet') }}</p>
              <div v-for="message in messages" :key="message.id" class="flex" :class="message.sender === auth.user?.id ? 'justify-end' : 'justify-start'">
                <article class="max-w-[88%] rounded-2xl px-3 py-2.5 shadow-sm sm:max-w-[72%] sm:px-4"
                  :class="message.sender === auth.user?.id ? 'rounded-br-md bg-brand-deep text-white' : 'rounded-bl-md bg-white text-ink'">
                  <img v-if="message.image" :src="message.image" :alt="ui.t('sharedPhoto')" class="mb-2 max-h-80 max-w-full rounded-xl object-contain" />
                  <p v-if="message.content" class="whitespace-pre-wrap break-words text-sm">{{ message.content }}</p>
                  <time class="mt-1 block text-end text-[10px] opacity-70" :datetime="message.created_at">{{ formatDate(message.created_at) }}</time>
                </article>
              </div>
            </div>

            <form v-if="selectedConversation.status === 'accepted' && !selectedUserIsBlocked" class="border-t border-line bg-white p-3 sm:p-4" @submit.prevent="sendMessage">
              <div v-if="selectedPhoto" class="mb-3 flex items-center gap-3 rounded-2xl bg-mist p-2">
                <img :src="photoPreviewUrl" :alt="ui.t('photoPreview')" class="size-14 rounded-xl object-cover" />
                <span class="min-w-0 flex-1 truncate text-sm text-ink">{{ selectedPhoto.name }}</span>
                <button type="button" class="rounded-full px-3 py-2 text-xs font-medium text-red-700 hover:bg-red-50" @click="releasePhoto">{{ ui.t('removePhoto') }}</button>
              </div>
              <div class="flex items-end gap-2 sm:gap-3">
                <input ref="photoInput" type="file" accept="image/jpeg,image/png,image/gif,image/webp" class="hidden" @change="onPhotoSelected" />
                <button type="button" class="grid size-11 shrink-0 place-items-center rounded-full border border-line text-brand-deep transition hover:bg-mist disabled:opacity-60" :aria-label="ui.t('attachPhoto')" :title="ui.t('attachPhoto')" :disabled="sending" @click="photoInput?.click()">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" class="size-5" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M7 8.5v8a5 5 0 0 0 10 0V7a3 3 0 0 0-6 0v9.5a1 1 0 0 0 2 0V8" /></svg>
                </button>
                <textarea v-model="draft" :class="[field, 'max-h-32 min-h-11 resize-y py-3']" :placeholder="ui.t('writeMessage')" maxlength="5000" rows="1" @keydown.enter.exact.prevent="sendMessage" />
                <button :class="[button, 'size-11 shrink-0 !p-0']" type="submit" :aria-label="ui.t('send')" :disabled="!canSendMessage">
                  <svg v-if="!sending" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" class="size-5" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="m5 12 14-7-4 14-3-6-7-1Zm7 1 7-8" /></svg>
                  <span v-else class="text-xs">…</span>
                </button>
              </div>
            </form>
          </template>
          <div v-else-if="!loading && !requestedUser" class="m-auto max-w-sm px-6 py-12 text-center">
            <span class="mx-auto grid size-14 place-items-center rounded-full bg-brand-deep/10 text-brand-deep">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" class="size-7" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M7 8h10M7 12h6m-9 8 1.5-4A8 8 0 1 1 20 17H9l-5 3Z" /></svg>
            </span>
            <h2 class="mt-4 text-lg font-semibold text-ink">{{ ui.t('selectConversation') }}</h2>
            <p class="mt-2 text-sm text-muted">{{ ui.t('selectConversationDescription') }}</p>
          </div>
        </main>

        <aside v-if="infoPanelVisible && selectedConversation" class="flex min-h-0 flex-col overflow-y-auto border-s border-line bg-white">
          <div class="border-b border-line px-4 py-5 text-center">
            <span class="mx-auto grid size-20 place-items-center overflow-hidden rounded-full bg-brand-deep/10 text-xl font-semibold text-brand-deep">
              <img v-if="otherParticipant(selectedConversation)?.avatar" :src="otherParticipant(selectedConversation)?.avatar ?? ''" alt="" class="size-full object-cover" />
              <span v-else>{{ initials(otherParticipant(selectedConversation)?.username ?? ui.t('conversation')) }}</span>
            </span>
            <h2 class="mt-3 font-semibold text-ink">{{ otherParticipant(selectedConversation)?.username ?? ui.t('conversation') }}</h2>
            <div class="mt-4 flex justify-center">
              <button v-if="selectedParticipantId" type="button" class="rounded-full bg-mist px-4 py-2 text-xs font-semibold text-ink hover:bg-red-50 hover:text-red-700" :disabled="sending" @click="toggleBlock">{{ selectedUserIsBlocked ? ui.t('unblockUser') : ui.t('blockUser') }}</button>
            </div>
          </div>
          <div class="space-y-2 p-3">
            <details open class="group rounded-xl px-2 py-2">
              <summary class="cursor-pointer list-none text-sm font-semibold text-ink">{{ ui.t('chatInfo') }}<span class="float-end text-muted transition group-open:rotate-180">⌄</span></summary>
              <p class="mt-3 text-xs leading-5 text-muted">{{ ui.t('messagesDescription') }}</p>
            </details>
            <details class="group rounded-xl px-2 py-2">
              <summary class="cursor-pointer list-none text-sm font-semibold text-ink">{{ ui.t('sharedPhotos') }}<span class="float-end text-muted transition group-open:rotate-180">⌄</span></summary>
              <div v-if="messages.some((message) => message.image)" class="mt-3 grid grid-cols-3 gap-1.5">
                <a v-for="message in messages.filter((item) => item.image)" :key="message.id" :href="message.image ?? undefined" target="_blank" rel="noreferrer" class="aspect-square overflow-hidden rounded-lg bg-mist">
                  <img :src="message.image ?? ''" :alt="ui.t('sharedPhoto')" class="size-full object-cover" />
                </a>
              </div>
              <p v-else class="mt-3 text-xs text-muted">{{ ui.t('noSharedPhotos') }}</p>
            </details>
            <details class="group rounded-xl px-2 py-2">
              <summary class="cursor-pointer list-none text-sm font-semibold text-ink">{{ ui.t('privacySupport') }}<span class="float-end text-muted transition group-open:rotate-180">⌄</span></summary>
              <button v-if="selectedParticipantId" type="button" class="mt-3 text-start text-sm text-red-700 hover:underline" :disabled="sending" @click="toggleBlock">{{ selectedUserIsBlocked ? ui.t('unblockUser') : ui.t('blockUser') }}</button>
            </details>
          </div>
        </aside>
      </div>
      <Teleport to="body">
        <div
          v-if="blockConfirmationOpen"
          class="fixed inset-0 z-[100] grid place-items-center overflow-y-auto bg-ink/50 p-4 backdrop-blur-sm"
          @click.self="cancelBlockConfirmation"
          @keydown.esc="cancelBlockConfirmation"
        >
          <section
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="block-confirmation-title"
            aria-describedby="block-confirmation-description"
            class="w-full max-w-md rounded-3xl border border-white/60 bg-white p-6 shadow-2xl shadow-ink/25 sm:p-8"
          >
            <span class="mx-auto grid size-14 place-items-center rounded-full bg-red-50 text-red-600">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" class="size-7" aria-hidden="true">
                <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v4m0 4h.01M10.3 3.9 2.8 17a2 2 0 0 0 1.7 3h15a2 2 0 0 0 1.7-3l-7.5-13.1a2 2 0 0 0-3.4 0Z" />
              </svg>
            </span>
            <h2 id="block-confirmation-title" class="mt-5 text-center text-xl font-bold text-ink">
              {{ ui.t('blockUser') }}
            </h2>
            <p id="block-confirmation-description" class="mt-2 text-center text-sm leading-6 text-muted">
              {{ ui.t('confirmBlockUser') }}
            </p>
            <div class="mt-7 flex flex-col-reverse gap-3 sm:flex-row sm:justify-center">
              <button
                type="button"
                class="rounded-full border border-line px-6 py-3 text-sm font-semibold text-ink transition hover:bg-mist focus:outline-none focus:ring-4 focus:ring-brand-deep/10"
                @click="cancelBlockConfirmation"
              >
                {{ ui.t('cancel') }}
              </button>
              <button
                type="button"
                class="rounded-full bg-red-600 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-red-600/20 transition hover:bg-red-700 focus:outline-none focus:ring-4 focus:ring-red-600/20"
                @click="confirmBlock"
              >
                {{ ui.t('blockUser') }}
              </button>
            </div>
          </section>
        </div>
      </Teleport>
  </section>
</template>
