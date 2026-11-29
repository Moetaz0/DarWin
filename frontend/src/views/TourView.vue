<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { sampleListings } from '@/lib/sample'
import { useUiStore } from '@/stores/ui'

interface Hotspot {
  id: string
  label: string
  x: number
  y: number
  target?: string
}

interface TourScene {
  id: string
  name: string
  subtitle: string
  gradient: string
  hotspots: Hotspot[]
}

const router = useRouter()
const ui = useUiStore()
const scenes: TourScene[] = [
  {
    id: 'living-room',
    name: 'livingRoom',
    subtitle: 'livingRoomSubtitle',
    gradient: 'linear-gradient(120deg, #123449 0%, #367e82 43%, #e7c99b 100%)',
    hotspots: [
      { id: 'kitchen', label: 'goToKitchen', x: 73, y: 56, target: 'kitchen' },
      { id: 'terrace', label: 'viewTerrace', x: 28, y: 49, target: 'terrace' },
    ],
  },
  {
    id: 'kitchen',
    name: 'kitchen',
    subtitle: 'kitchenSubtitle',
    gradient: 'linear-gradient(115deg, #1a2f3a 0%, #527a78 45%, #e8d2ad 100%)',
    hotspots: [
      { id: 'living-room', label: 'backToLivingRoom', x: 20, y: 58, target: 'living-room' },
      { id: 'terrace', label: 'viewTerrace', x: 77, y: 48, target: 'terrace' },
    ],
  },
  {
    id: 'terrace',
    name: 'terrace',
    subtitle: 'terraceSubtitle',
    gradient: 'linear-gradient(160deg, #173653 0%, #4cb2bd 48%, #f2c47d 100%)',
    hotspots: [
      { id: 'living-room', label: 'backToLivingRoom', x: 80, y: 58, target: 'living-room' },
    ],
  },
]

const listing = sampleListings.find((item) => item.id === 1) ?? sampleListings[0]
const activeSceneId = ref('living-room')
const rotation = ref(0)
const isDragging = ref(false)
const lastPointerX = ref(0)
const showHelp = ref(false)
const activeScene = computed(() => scenes.find((scene) => scene.id === activeSceneId.value) ?? scenes[0])
const panoramaPosition = computed(() => `${rotation.value / 3.6}% center`)

function selectScene(sceneId: string) {
  activeSceneId.value = sceneId
  rotation.value = 0
}

function rotate(delta: number) {
  rotation.value = (rotation.value + delta + 360) % 360
}

function startDrag(event: PointerEvent) {
  isDragging.value = true
  lastPointerX.value = event.clientX
  ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
}

function drag(event: PointerEvent) {
  if (!isDragging.value) return
  const delta = event.clientX - lastPointerX.value
  lastPointerX.value = event.clientX
  rotate(delta * 0.35)
}

function stopDrag() {
  isDragging.value = false
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'ArrowLeft') rotate(-5)
  if (event.key === 'ArrowRight') rotate(5)
  if (event.key === 'Escape') showHelp.value = false
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <section class="bg-sand py-8 text-navy sm:py-12">
    <div class="mx-auto max-w-7xl px-5">
      <div class="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <button class="mb-3 text-sm text-navy/55 transition hover:text-teal" @click="router.push('/explore')">
            ← {{ ui.t('backToExplore') }}
          </button>
          <h1 class="text-3xl font-semibold sm:text-4xl">{{ ui.t('virtualTourTitle') }}</h1>
          <p class="mt-1 text-sm text-navy/60">{{ listing.title }} · {{ listing.city }}</p>
        </div>
        <div class="flex items-center gap-2">
          <button class="btn border border-navy/10 bg-white text-navy hover:bg-navy/5" @click="showHelp = !showHelp">
            <span class="mr-2 grid h-5 w-5 place-items-center rounded-full bg-teal text-xs text-white">?</span>
            {{ ui.t('tourControls') }}
          </button>
          <button class="btn btn-teal" @click="router.push(`/explore?q=${encodeURIComponent(listing.city)}`)">{{ ui.t('checkAvailability') }}</button>
        </div>
      </div>

      <div class="keep-dark relative overflow-hidden rounded-[2rem] bg-navy shadow-2xl">
        <div v-if="showHelp" class="absolute left-4 top-4 z-20 max-w-xs rounded-2xl bg-navy/90 p-4 text-sm text-white shadow-xl backdrop-blur">
          <p class="font-semibold text-teal">{{ ui.t('exploreSpace') }}</p>
          <p class="mt-1 text-white/75">{{ ui.t('tourHelp') }}</p>
        </div>

        <div
          class="tour-stage relative h-[32rem] cursor-grab overflow-hidden select-none active:cursor-grabbing sm:h-[38rem]"
          :class="{ 'is-dragging': isDragging }"
          :style="{ background: activeScene.gradient, backgroundPosition: panoramaPosition }"
          @pointerdown="startDrag"
          @pointermove="drag"
          @pointerup="stopDrag"
          @pointercancel="stopDrag"
          @pointerleave="stopDrag"
        >
          <div class="scene-grid absolute inset-0 opacity-20"></div>
          <div class="scene-depth absolute inset-[-8%]"></div>
          <div class="absolute inset-x-0 bottom-0 h-2/5 bg-gradient-to-t from-navy/70 to-transparent"></div>
          <div class="absolute inset-x-0 top-0 h-1/3 bg-gradient-to-b from-navy/35 to-transparent"></div>

          <button
            v-for="hotspot in activeScene.hotspots"
            :key="hotspot.id"
            class="hotspot absolute z-10 -translate-x-1/2 -translate-y-1/2"
            :style="{ left: `${(hotspot.x + rotation / 3.6) % 100}%`, top: `${hotspot.y}%` }"
            :aria-label="ui.t(hotspot.label)"
            @click.stop="hotspot.target && selectScene(hotspot.target)"
          >
            <span class="grid h-12 w-12 place-items-center rounded-full border-2 border-white bg-teal/90 text-xl text-white shadow-lg shadow-teal/50">+</span>
            <span class="mt-2 block whitespace-nowrap rounded-full bg-navy/80 px-3 py-1 text-xs text-white backdrop-blur">{{ ui.t(hotspot.label) }}</span>
          </button>

          <div class="absolute inset-x-5 bottom-5 z-10 flex items-end justify-between gap-4 text-white sm:inset-x-8">
            <div>
              <p class="text-sm text-white/70">{{ activeScene.subtitle }}</p>
              <h2 class="mt-1 text-2xl font-semibold">{{ activeScene.name }}</h2>
            </div>
            <div class="flex gap-2">
              <button class="grid h-11 w-11 place-items-center rounded-full border border-white/20 bg-navy/60 text-xl backdrop-blur transition hover:bg-navy" aria-label="Rotate left" @click="rotate(-8)">←</button>
              <button class="grid h-11 w-11 place-items-center rounded-full border border-white/20 bg-navy/60 text-xl backdrop-blur transition hover:bg-navy" aria-label="Rotate right" @click="rotate(8)">→</button>
            </div>
          </div>
        </div>

        <div class="border-t border-white/10 bg-navy p-4 sm:p-5">
          <div class="flex gap-3 overflow-x-auto pb-1">
            <button
              v-for="scene in scenes"
              :key="scene.id"
              class="group min-w-36 overflow-hidden rounded-xl border text-left transition sm:min-w-44"
              :class="activeSceneId === scene.id ? 'border-teal ring-2 ring-teal/30' : 'border-white/10 hover:border-white/30'"
              @click="selectScene(scene.id)"
            >
              <div class="h-16" :style="{ background: scene.gradient }"></div>
              <div class="bg-white/5 px-3 py-2 text-xs text-white/80 group-hover:text-white">{{ ui.t(scene.name) }}</div>
            </button>
          </div>
        </div>
      </div>

      <div class="mt-6 grid gap-4 sm:grid-cols-3">
        <div class="rounded-2xl bg-white p-5 shadow-sm">
          <p class="text-sm text-navy/55">{{ ui.t('property') }}</p>
          <p class="mt-1 font-semibold">{{ listing.rooms }} rooms · {{ listing.area }} m²</p>
        </div>
        <div class="rounded-2xl bg-white p-5 shadow-sm">
          <p class="text-sm text-navy/55">{{ ui.t('monthlyRent') }}</p>
          <p class="mt-1 font-semibold text-teal">{{ listing.price }} DT</p>
        </div>
        <div class="rounded-2xl bg-white p-5 shadow-sm">
          <p class="text-sm text-navy/55">{{ ui.t('tourStatus') }}</p>
          <p class="mt-1 font-semibold">{{ ui.t('availableViewing') }}</p>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.tour-stage {
  touch-action: none;
  background-size: 220% 100% !important;
  background-repeat: repeat-x !important;
  transition: background-position .2s ease-out;
}

.is-dragging {
  transition: none;
}

.scene-grid {
  background-image: linear-gradient(90deg, transparent 49%, rgba(255, 255, 255, .5) 50%, transparent 51%), linear-gradient(rgba(255, 255, 255, .18) 1px, transparent 1px);
  background-size: 150px 100%, 100% 80px;
  perspective: 700px;
}

.scene-depth {
  background: radial-gradient(ellipse at 50% 72%, rgba(255, 255, 255, .24), transparent 32%), linear-gradient(104deg, transparent 35%, rgba(255, 255, 255, .16) 36%, transparent 37%, transparent 65%, rgba(255, 255, 255, .15) 66%, transparent 67%);
  transform: perspective(900px) rotateX(2deg) scale(1.03);
  pointer-events: none;
}

.hotspot {
  animation: float 2.5s ease-in-out infinite;
}

@keyframes float {
  0%, 100% { transform: translate(-50%, -50%) scale(1); }
  50% { transform: translate(-50%, calc(-50% - 5px)) scale(1.04); }
}
</style>
