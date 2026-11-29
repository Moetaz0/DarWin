<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import axios from 'axios'
import api from '@/lib/api'
import { useUiStore } from '@/stores/ui'
import type { RoomDescriptionResponse } from '@/types'

interface PhotoDraft {
  id: number
  file: File
  preview: string
  roomCategory: string
  visualCaption: string
  description: string
  error: string
}

const ui = useUiStore()
const title = ref('')
const description = ref('')
const address = ref('')
const latitude = ref(ui.latitude === null ? '' : String(ui.latitude))
const longitude = ref(ui.longitude === null ? '' : String(ui.longitude))
const photos = ref<PhotoDraft[]>([])
const photoInput = ref<HTMLInputElement | null>(null)
const photoSelectionError = ref('')
const formError = ref('')
const saving = ref(false)
const generatingPhotoId = ref<number | null>(null)
const createdTitle = ref('')
let nextPhotoId = 0

const allowedImageTypes = new Set(['image/jpeg', 'image/png', 'image/webp', 'image/gif'])
const roomCategoryKeys: Record<string, string> = {
  balcony: 'roomCategoryBalcony',
  bathroom: 'roomCategoryBathroom',
  bedroom: 'roomCategoryBedroom',
  exterior: 'roomCategoryExterior',
  kitchen: 'roomCategoryKitchen',
  living_room: 'roomCategoryLivingRoom',
  other: 'roomCategoryOther',
}

function roomCategoryLabel(category: string): string {
  return ui.t(roomCategoryKeys[category] ?? 'roomCategoryOther')
}

function errorText(reason: unknown, fallbackKey: string): string {
  if (axios.isAxiosError(reason)) {
    const data = reason.response?.data as { detail?: unknown } | undefined
    if (typeof data?.detail === 'string') return data.detail
  }
  return ui.t(fallbackKey)
}

function addPhotos(event: Event) {
  const input = event.target as HTMLInputElement
  photoSelectionError.value = ''

  for (const file of Array.from(input.files ?? [])) {
    if (!allowedImageTypes.has(file.type)) {
      photoSelectionError.value = ui.t('roomPhotoInvalid')
      continue
    }
    if (file.size > 10 * 1024 * 1024) {
      photoSelectionError.value = ui.t('photoTooLarge')
      continue
    }
    photos.value.push({
      id: nextPhotoId++,
      file,
      preview: URL.createObjectURL(file),
      roomCategory: '',
      visualCaption: '',
      description: '',
      error: '',
    })
  }
  input.value = ''
}

function removePhoto(photo: PhotoDraft) {
  URL.revokeObjectURL(photo.preview)
  photos.value = photos.value.filter((candidate) => candidate.id !== photo.id)
}

async function generateRoomDescription(photo: PhotoDraft) {
  if (generatingPhotoId.value !== null) return
  photo.error = ''
  generatingPhotoId.value = photo.id

  const data = new FormData()
  data.append('photo', photo.file)
  data.append('language', ui.language)
  try {
    const response = await api.post<RoomDescriptionResponse>(
      '/assistant/describe-room/',
      data,
      { timeout: 300_000 },
    )
    photo.roomCategory = response.data.room_category
    photo.visualCaption = response.data.visual_caption
    photo.description = response.data.description
  } catch (reason: unknown) {
    photo.error = errorText(reason, 'descriptionFailed')
  } finally {
    generatingPhotoId.value = null
  }
}

function addDescriptionToListing(photo: PhotoDraft) {
  const text = photo.description.trim()
  if (!text) return
  const section = `${ui.t('roomDescriptionFor')} ${roomCategoryLabel(photo.roomCategory)}:\n${text}`
  if (description.value.includes(section)) return
  description.value = description.value.trim()
    ? `${description.value.trim()}\n\n${section}`
    : section
}

async function submitBuilding() {
  if (saving.value || generatingPhotoId.value !== null) return
  formError.value = ''
  saving.value = true

  const formData = new FormData()
  formData.append('title', title.value.trim())
  formData.append('description', description.value.trim())
  formData.append('address', address.value.trim())
  formData.append('latitude', latitude.value)
  formData.append('longitude', longitude.value)
  photos.value.forEach(({ file }) => formData.append('photos', file))

  try {
    await api.post('/buildings/', formData, { timeout: 300_000 })
    createdTitle.value = title.value.trim()
  } catch (reason: unknown) {
    formError.value = errorText(reason, 'propertySaveFailed')
  } finally {
    saving.value = false
  }
}

function resetForm() {
  photos.value.forEach(({ preview }) => URL.revokeObjectURL(preview))
  photos.value = []
  title.value = ''
  description.value = ''
  address.value = ''
  latitude.value = ''
  longitude.value = ''
  createdTitle.value = ''
  formError.value = ''
  photoSelectionError.value = ''
}

onBeforeUnmount(() => {
  photos.value.forEach(({ preview }) => URL.revokeObjectURL(preview))
})
</script>

<template>
  <main class="min-h-[70vh] bg-mist py-10 sm:py-14">
    <div class="mx-auto max-w-4xl px-5">
      <header class="mb-8">
        <p class="eyebrow text-brand-deep">{{ ui.t('addProperty') }}</p>
        <h1 class="mt-2 text-3xl font-semibold tracking-tight text-ink sm:text-4xl">
          {{ ui.t('addBuildingTitle') }}
        </h1>
        <p class="mt-3 max-w-2xl text-sm leading-6 text-muted">
          {{ ui.t('addBuildingIntro') }}
        </p>
      </header>

      <section
        v-if="createdTitle"
        class="rounded-3xl border border-line bg-white p-6 shadow-sm sm:p-8"
        role="status"
      >
        <div class="grid size-12 place-items-center rounded-full bg-emerald-500/10 text-emerald-700" aria-hidden="true">
          <svg viewBox="0 0 24 24" class="size-6 fill-none stroke-current" stroke-width="2">
            <path d="m5 12 4 4L19 6" />
          </svg>
        </div>
        <h2 class="mt-4 text-xl font-semibold text-ink">{{ ui.t('propertySaveSuccess') }}</h2>
        <p class="mt-2 text-sm text-muted">{{ createdTitle }}</p>
        <div class="mt-6 flex flex-wrap gap-3">
          <RouterLink to="/dashboard" class="btn btn-teal">{{ ui.t('viewDashboard') }}</RouterLink>
          <button type="button" class="btn border border-line text-ink hover:bg-mist" @click="resetForm">
            {{ ui.t('addAnotherProperty') }}
          </button>
        </div>
      </section>

      <form
        v-else
        class="space-y-6"
        @submit.prevent="submitBuilding"
      >
        <section class="rounded-3xl border border-line bg-white p-5 shadow-sm sm:p-8">
          <h2 class="text-lg font-semibold text-ink">{{ ui.t('propertyDetails') }}</h2>
          <div class="mt-5 grid gap-5 sm:grid-cols-2">
            <label class="block text-sm font-medium text-ink sm:col-span-2">
              {{ ui.t('propertyName') }}
              <input
                v-model="title"
                required
                maxlength="255"
                class="mt-2 w-full rounded-xl border border-line bg-transparent px-4 py-3 text-sm text-ink outline-none focus:border-brand-deep"
              />
            </label>
            <label class="block text-sm font-medium text-ink sm:col-span-2">
              {{ ui.t('propertyAddress') }}
              <input
                v-model="address"
                required
                maxlength="500"
                class="mt-2 w-full rounded-xl border border-line bg-transparent px-4 py-3 text-sm text-ink outline-none focus:border-brand-deep"
              />
            </label>
            <label class="block text-sm font-medium text-ink">
              {{ ui.t('propertyLatitude') }}
              <input
                v-model="latitude"
                required
                type="number"
                min="-90"
                max="90"
                step="0.000001"
                class="mt-2 w-full rounded-xl border border-line bg-transparent px-4 py-3 text-sm text-ink outline-none focus:border-brand-deep"
              />
            </label>
            <label class="block text-sm font-medium text-ink">
              {{ ui.t('propertyLongitude') }}
              <input
                v-model="longitude"
                required
                type="number"
                min="-180"
                max="180"
                step="0.000001"
                class="mt-2 w-full rounded-xl border border-line bg-transparent px-4 py-3 text-sm text-ink outline-none focus:border-brand-deep"
              />
            </label>
            <label class="block text-sm font-medium text-ink sm:col-span-2">
              {{ ui.t('propertyDescription') }}
              <textarea
                v-model="description"
                rows="6"
                maxlength="5000"
                class="mt-2 w-full resize-y rounded-xl border border-line bg-transparent px-4 py-3 text-sm leading-6 text-ink outline-none focus:border-brand-deep"
              />
              <span class="mt-1 block text-xs font-normal text-muted">
                {{ ui.t('propertyDescriptionHint') }}
              </span>
            </label>
          </div>
        </section>

        <section class="rounded-3xl border border-line bg-white p-5 shadow-sm sm:p-8">
          <div class="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 class="text-lg font-semibold text-ink">{{ ui.t('propertyPhotos') }}</h2>
              <p class="mt-1 text-sm leading-6 text-muted">{{ ui.t('propertyPhotosHint') }}</p>
            </div>
            <input
              ref="photoInput"
              type="file"
              accept="image/jpeg,image/png,image/webp,image/gif"
              multiple
              class="sr-only"
              @change="addPhotos"
            />
            <button
              type="button"
              class="btn border border-line text-ink hover:border-brand-deep"
              @click="photoInput?.click()"
            >
              {{ ui.t('choosePropertyPhotos') }}
            </button>
          </div>

          <p v-if="photoSelectionError" class="mt-4 text-sm text-red-700" role="alert">
            {{ photoSelectionError }}
          </p>

          <div v-if="photos.length" class="mt-6 grid gap-5">
            <article
              v-for="photo in photos"
              :key="photo.id"
              class="grid gap-5 rounded-2xl border border-line p-4 sm:grid-cols-[12rem_1fr] sm:p-5"
            >
              <div class="relative aspect-[4/3] overflow-hidden rounded-xl bg-mist">
                <img :src="photo.preview" :alt="photo.file.name" class="size-full object-cover" />
                <button
                  type="button"
                  class="absolute right-2 top-2 rounded-full bg-black/65 px-3 py-1.5 text-xs font-medium text-white hover:bg-black/80"
                  :aria-label="`${ui.t('removePhoto')}: ${photo.file.name}`"
                  @click="removePhoto(photo)"
                >
                  {{ ui.t('removePhoto') }}
                </button>
              </div>
              <div class="min-w-0">
                <p class="truncate text-sm font-medium text-ink">{{ photo.file.name }}</p>
                <button
                  type="button"
                  class="mt-3 inline-flex items-center gap-2 rounded-full bg-brand-deep px-4 py-2 text-sm font-semibold text-white transition hover:opacity-90 disabled:opacity-50"
                  :disabled="generatingPhotoId !== null || saving"
                  @click="generateRoomDescription(photo)"
                >
                  <span
                    v-if="generatingPhotoId === photo.id"
                    class="size-4 animate-spin rounded-full border-2 border-white/40 border-t-white"
                    aria-hidden="true"
                  />
                  {{ generatingPhotoId === photo.id
                    ? ui.t('generatingDescription')
                    : ui.t('generateRoomDescription') }}
                </button>
                <p v-if="photo.roomCategory" class="mt-3 text-sm font-medium text-ink">
                  {{ ui.t('detectedRoom') }}: {{ roomCategoryLabel(photo.roomCategory) }}
                </p>
                <p v-if="photo.visualCaption" class="mt-1 text-sm text-muted">
                  {{ photo.visualCaption }}
                </p>
                <label v-if="photo.description" class="mt-4 block text-sm font-medium text-ink">
                  {{ ui.t('editableDescription') }}
                  <textarea
                    v-model="photo.description"
                    rows="4"
                    maxlength="1200"
                    class="mt-2 w-full resize-y rounded-xl border border-line bg-transparent px-4 py-3 text-sm leading-6 text-ink outline-none focus:border-brand-deep"
                  />
                </label>
                <button
                  v-if="photo.description"
                  type="button"
                  class="mt-3 text-sm font-semibold text-brand-deep underline-offset-4 hover:underline"
                  @click="addDescriptionToListing(photo)"
                >
                  {{ ui.t('addDescriptionToListing') }}
                </button>
                <p v-if="photo.error" class="mt-3 text-sm text-red-700" role="alert">
                  {{ photo.error }}
                </p>
              </div>
            </article>
          </div>
          <p v-else class="mt-6 rounded-2xl bg-mist px-5 py-8 text-center text-sm text-muted">
            {{ ui.t('noPropertyPhotos') }}
          </p>
        </section>

        <p v-if="formError" class="text-sm text-red-700" role="alert">{{ formError }}</p>
        <div class="flex flex-wrap items-center justify-between gap-4">
          <p class="max-w-xl text-xs leading-5 text-muted">{{ ui.t('assistantLocalNote') }}</p>
          <button
            type="submit"
            class="btn btn-teal min-w-44 disabled:cursor-not-allowed disabled:opacity-50"
            :disabled="saving || generatingPhotoId !== null"
          >
            {{ saving ? ui.t('savingProperty') : ui.t('publishProperty') }}
          </button>
        </div>
      </form>
    </div>
  </main>
</template>
