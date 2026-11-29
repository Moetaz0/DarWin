<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import axios from 'axios'
import api from '@/lib/api'
import type {
  Building,
  BuildingPhoto,
  SimilarHomeResult,
  SimilarHomesResponse,
} from '@/types'
import { useUiStore } from '@/stores/ui'

type SelectablePhoto = Omit<BuildingPhoto, 'url'> & {
  url: string
  buildingTitle: string
}

const ui = useUiStore()
const buildings = ref<Building[]>([])
const results = ref<SimilarHomeResult[]>([])
const selectedFile = ref<File | null>(null)
const selectedSource = ref<{ url: string; name: string } | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const localPreviewUrl = ref<string | null>(null)
const loadingBuildings = ref(true)
const searching = ref(false)
const hasSearched = ref(false)
const error = ref('')

const selectablePhotos = computed<SelectablePhoto[]>(() =>
  buildings.value.flatMap((building) =>
    building.photos
      .filter((photo): photo is BuildingPhoto & { url: string } => Boolean(photo.url))
      .map((photo) => ({ ...photo, buildingTitle: building.title })),
  ),
)

function revokeLocalPreview() {
  if (localPreviewUrl.value) URL.revokeObjectURL(localPreviewUrl.value)
  localPreviewUrl.value = null
}

function errorText(reason: unknown): string {
  if (axios.isAxiosError(reason)) {
    const data = reason.response?.data as { detail?: unknown; photo?: unknown } | undefined
    const detail = data?.detail ?? data?.photo
    if (typeof detail === 'string') return detail
  }
  return ui.t('similarHomesFailed')
}

async function loadBuildings() {
  loadingBuildings.value = true
  error.value = ''
  try {
    const response = await api.get<Building[]>('/buildings/')
    buildings.value = response.data
  } catch (reason: unknown) {
    error.value = errorText(reason)
  } finally {
    loadingBuildings.value = false
  }
}

function selectFile(file: File | undefined) {
  error.value = ''
  if (!file) return
  if (!['image/jpeg', 'image/png', 'image/webp', 'image/gif'].includes(file.type)) {
    selectedFile.value = null
    revokeLocalPreview()
    selectedSource.value = null
    error.value = ui.t('similarPhotoInvalid')
    return
  }
  if (file.size > 10 * 1024 * 1024) {
    selectedFile.value = null
    revokeLocalPreview()
    selectedSource.value = null
    error.value = ui.t('similarPhotoTooLarge')
    return
  }

  revokeLocalPreview()
  selectedFile.value = file
  const previewUrl = URL.createObjectURL(file)
  localPreviewUrl.value = previewUrl
  selectedSource.value = { url: previewUrl, name: file.name }
  results.value = []
  hasSearched.value = false
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  selectFile(input.files?.[0])
  input.value = ''
}

async function searchWithUpload() {
  if (!selectedFile.value || searching.value) return
  const data = new FormData()
  data.append('photo', selectedFile.value)
  await runSearch(() =>
    api.post<SimilarHomesResponse>('/buildings/similar/', data, { timeout: 60_000 }),
  )
}

async function searchWithPhoto(photo: SelectablePhoto) {
  if (searching.value) return
  revokeLocalPreview()
  selectedFile.value = null
  selectedSource.value = { url: photo.url, name: photo.original_name }
  await runSearch(() =>
    api.get<SimilarHomesResponse>(
      `/building-photos/${photo.id}/similar/`,
      { timeout: 60_000 },
    ),
  )
}

async function runSearch(
  request: () => Promise<{ data: SimilarHomesResponse }>,
) {
  searching.value = true
  hasSearched.value = false
  error.value = ''
  try {
    const response = await request()
    results.value = response.data.results
    hasSearched.value = true
  } catch (reason: unknown) {
    error.value = errorText(reason)
  } finally {
    searching.value = false
  }
}

function coverUrl(building: Building): string | null {
  return building.cover_photo?.url
    ?? building.photos.find((photo) => photo.url)?.url
    ?? null
}

onMounted(() => {
  void loadBuildings()
})

onBeforeUnmount(revokeLocalPreview)
</script>

<template>
  <section class="min-h-[70vh] bg-mist py-10 sm:py-14">
    <div class="mx-auto max-w-7xl px-5">
      <p class="eyebrow text-brand-deep">{{ ui.t('visualSearch') }}</p>
      <h1 class="mt-2 text-3xl font-semibold tracking-tight text-ink sm:text-4xl">
        {{ ui.t('similarHomesTitle') }}
      </h1>
      <p class="mt-3 max-w-2xl text-muted">{{ ui.t('similarHomesIntro') }}</p>

      <div class="mt-8 grid gap-6 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <div class="rounded-3xl border border-line bg-white p-5 shadow-sm sm:p-6">
          <h2 class="font-semibold text-ink">{{ ui.t('usePhotoToSearch') }}</h2>
          <div class="mt-4 grid aspect-[4/3] place-items-center overflow-hidden rounded-2xl bg-mist">
            <img
              v-if="selectedSource"
              :src="selectedSource.url"
              :alt="selectedSource.name"
              class="size-full object-cover"
            />
            <p v-else class="px-6 text-center text-sm text-muted">
              {{ ui.t('selectPhotoPrompt') }}
            </p>
          </div>
          <p v-if="selectedSource" class="mt-3 truncate text-sm text-muted">
            {{ selectedSource.name }}
          </p>
          <div class="mt-4 flex flex-wrap gap-3">
            <input
              ref="fileInput"
              type="file"
              accept="image/jpeg,image/png,image/webp,image/gif"
              class="sr-only"
              @change="onFileChange"
            />
            <button
              type="button"
              class="rounded-full border border-line px-5 py-2.5 text-sm font-semibold text-ink transition hover:border-brand-deep"
              @click="fileInput?.click()"
            >
              {{ ui.t('uploadPhoto') }}
            </button>
            <button
              type="button"
              class="rounded-full bg-brand-deep px-5 py-2.5 text-sm font-semibold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
              :disabled="!selectedFile || searching"
              @click="searchWithUpload"
            >
              {{ searching ? ui.t('searchingHomes') : ui.t('findSimilarHomes') }}
            </button>
          </div>
        </div>

        <div class="rounded-3xl border border-line bg-white p-5 shadow-sm sm:p-6">
          <h2 class="font-semibold text-ink">{{ ui.t('chooseExistingPhoto') }}</h2>
          <p class="mt-1 text-sm text-muted">{{ ui.t('chooseExistingPhotoHint') }}</p>

          <p v-if="loadingBuildings" class="mt-6 text-sm text-muted" role="status">
            {{ ui.t('loadingSimilarPhotos') }}
          </p>
          <p v-else-if="!selectablePhotos.length" class="mt-6 text-sm text-muted">
            {{ ui.t('noPhotosForSimilarSearch') }}
          </p>
          <div v-else class="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3">
            <button
              v-for="photo in selectablePhotos"
              :key="photo.id"
              type="button"
              class="group overflow-hidden rounded-2xl border border-line text-start transition hover:border-brand-deep hover:shadow-md disabled:opacity-60"
              :disabled="searching"
              :aria-label="`${ui.t('findSimilarHomes')}: ${photo.buildingTitle}`"
              @click="searchWithPhoto(photo)"
            >
              <img :src="photo.url" :alt="photo.original_name" class="aspect-square w-full object-cover transition group-hover:scale-105" />
              <span class="block truncate px-3 py-2 text-xs font-medium text-ink">
                {{ photo.buildingTitle }}
              </span>
            </button>
          </div>
        </div>
      </div>

      <p v-if="error" class="mt-5 rounded-2xl bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
        {{ error }}
      </p>

      <section v-if="hasSearched" class="mt-10" aria-live="polite">
        <h2 class="text-xl font-semibold text-ink">{{ ui.t('similarHomesResults') }}</h2>
        <p v-if="!results.length" class="mt-3 text-sm text-muted">
          {{ ui.t('noSimilarHomes') }}
        </p>
        <div v-else class="mt-5 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          <article
            v-for="result in results"
            :key="result.building.id"
            class="overflow-hidden rounded-2xl border border-line bg-white shadow-sm"
          >
            <img
              v-if="result.matched_photo.url || coverUrl(result.building)"
              :src="result.matched_photo.url ?? coverUrl(result.building) ?? undefined"
              :alt="result.matched_photo.original_name"
              class="aspect-[4/3] w-full object-cover"
            />
            <div class="p-4">
              <div class="flex items-start justify-between gap-3">
                <h3 class="font-semibold text-ink">{{ result.building.title }}</h3>
                <span class="shrink-0 rounded-full bg-tint px-3 py-1 text-xs font-semibold text-brand-deep">
                  {{ result.similarity_score.toFixed(2) }} {{ ui.t('visualMatch') }}
                </span>
              </div>
              <p class="mt-2 text-sm text-muted">{{ result.building.address }}</p>
            </div>
          </article>
        </div>
      </section>
    </div>
  </section>
</template>
