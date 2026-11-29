<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { LCircle, LMap, LMarker, LPopup, LTileLayer } from '@vue-leaflet/vue-leaflet'
import { sampleListings } from '@/lib/sample'
import api from '@/lib/api'
import { apiErrorMessage } from '@/lib/apiError'
import type { Listing, NearbyUser } from '@/types'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

type Sort = 'relevance' | 'price-asc' | 'price-desc' | 'area-desc'
const PRICE_MAX = 3000
const roomOptions = [0, 1, 2, 3, 4]
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const ui = useUiStore()
const q = ref(String(route.query.q ?? ''))
const city = ref('')
const minRooms = ref(0)
const maxPrice = ref(PRICE_MAX)
const tourOnly = ref(false)
const sort = ref<Sort>('relevance')
const searchArea = ref(false)
const activeId = ref<number | null>(Number(route.query.listing) || null)
const locating = ref(false)
const locationRequested = ref(false)
const savingLocation = ref(false)
const locationError = ref('')
const nearbyUsers = ref<NearbyUser[]>([])
const nearbyLoading = ref(false)
const nearbyError = ref('')
const NEARBY_RADIUS_METERS = 10_000
const cities = computed(() => [...new Set(sampleListings.map((l) => l.city))].sort())
const matches = computed(() => {
  const term = q.value.trim().toLowerCase()
  return sampleListings.filter((l) =>
    Number.isFinite(l.lat) && Number.isFinite(l.lng)
    && l.lat >= -90 && l.lat <= 90 && l.lng >= -180 && l.lng <= 180
    &&
    (!term || `${l.title} ${l.city}`.toLowerCase().includes(term)) &&
    (!city.value || l.city === city.value) && l.rooms >= minRooms.value &&
    l.price <= maxPrice.value && (!tourOnly.value || l.tour))
})
const lmap = shallowRef<L.Map | null>(null)
const bounds = shallowRef<L.LatLngBounds | null>(null)
const inView = (l: Listing) => !searchArea.value || !bounds.value || bounds.value.contains([l.lat, l.lng])
const results = computed(() => {
  const list = matches.value.filter(inView)
  if (sort.value === 'price-asc') list.sort((a, b) => a.price - b.price)
  if (sort.value === 'price-desc') list.sort((a, b) => b.price - a.price)
  if (sort.value === 'area-desc') list.sort((a, b) => b.area - a.area)
  return list
})
const activeFilters = computed(() => [q.value.trim(), city.value, minRooms.value > 0, maxPrice.value < PRICE_MAX, tourOnly.value].filter(Boolean).length)
function reset() {
  q.value = ''; city.value = ''; minRooms.value = 0; maxPrice.value = PRICE_MAX; tourOnly.value = false; sort.value = 'relevance'
}
const center: [number, number] = [36.8065, 10.1815]
const zoom = ref(9)
function toCoordinate(value: number | string | null | undefined): number | null {
  if (value === null || value === undefined) return null
  const coordinate = Number(value)
  return Number.isFinite(coordinate) ? coordinate : null
}
const userLocation = computed<[number, number] | null>(() => {
  if (ui.latitude !== null && ui.longitude !== null) return [ui.latitude, ui.longitude]
  const latitude = toCoordinate(auth.user?.latitude)
  const longitude = toCoordinate(auth.user?.longitude)
  if (latitude !== null && longitude !== null) return [latitude, longitude]
  return null
})
async function loadNearbyUsers() {
  nearbyError.value = ''
  if (!auth.isAuthed || !userLocation.value) {
    nearbyUsers.value = []
    return
  }

  nearbyLoading.value = true
  try {
    const [latitude, longitude] = userLocation.value
    const { data } = await api.get<{ radius_km: number; users: NearbyUser[] }>(
      '/users/nearby/',
      { params: { latitude, longitude } },
    )
    nearbyUsers.value = data.users
  } catch (error) {
    nearbyUsers.value = []
    nearbyError.value = 'nearbyUsersFailed'
    console.error('Unable to load nearby users.', error)
  } finally {
    nearbyLoading.value = false
  }
}
function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (character) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[character] ?? character)
}
const userLocationIcon = computed(() => {
  const username = auth.user?.username.trim() ?? ''
  const label = [...username].slice(0, 2).join('').toUpperCase() || 'U'
  const avatar = auth.user?.avatar
  const content = avatar
    ? `<img src="${escapeHtml(avatar)}" alt="${escapeHtml(username)}" style="display:block;width:100%;height:100%;border-radius:50%;object-fit:cover">`
    : `<span style="display:grid;width:100%;height:100%;place-items:center;border-radius:50%;background:#1d4e9e;color:white;font:600 14px/1 ui-sans-serif,system-ui,sans-serif">${escapeHtml(label)}</span>`
  return L.divIcon({
    className: 'user-location-pin',
    iconSize: [44, 52],
    iconAnchor: [22, 52],
    html: `<span style="position:relative;display:block;width:44px;height:52px"><span style="position:absolute;bottom:3px;left:16px;z-index:0;width:12px;height:12px;transform:rotate(45deg);border-right:2px solid white;border-bottom:2px solid white;background:#1d4e9e"></span><span style="position:absolute;top:0;left:0;z-index:1;box-sizing:border-box;width:44px;height:44px;overflow:hidden;border:3px solid white;border-radius:50%;background:#1d4e9e;box-shadow:0 2px 8px rgba(18,35,63,.4)">${content}</span></span>`,
  }) as unknown as L.Icon
})
function syncBounds() { if (lmap.value) bounds.value = lmap.value.getBounds() }
function fit() {
  const points = matches.value.map((l): L.LatLngTuple => [l.lat, l.lng])
  if (!lmap.value || !points.length) return
  const listingBounds = L.latLngBounds(points)
  if (!listingBounds.isValid()) return
  lmap.value.fitBounds(listingBounds.pad(0.25), { maxZoom: 14 })
}
function onReady(map: L.Map) {
  lmap.value = map
  map.invalidateSize()
  fit()
  syncBounds()
  const selected = sampleListings.find((l) => l.id === activeId.value)
  if (userLocation.value) map.fitBounds(L.circle(userLocation.value, NEARBY_RADIUS_METERS).getBounds(), { maxZoom: 12 })
  else if (selected) map.setView([selected.lat, selected.lng], 14)
}
async function locateUser() {
  locationError.value = ''
  if (userLocation.value) {
    lmap.value?.fitBounds(L.circle(userLocation.value, NEARBY_RADIUS_METERS).getBounds(), { maxZoom: 12 })
    return
  }
  if (locating.value) return
  if (!navigator.geolocation) {
    locationError.value = 'locationUnavailable'
    return
  }

  locating.value = true
  navigator.geolocation.getCurrentPosition(
    async ({ coords }) => {
      savingLocation.value = true
      try {
        await ui.setLocation(coords.latitude, coords.longitude)
        lmap.value?.fitBounds(L.circle([coords.latitude, coords.longitude], NEARBY_RADIUS_METERS).getBounds(), { maxZoom: 12 })
        await loadNearbyUsers()
      } catch (error) {
        locationError.value = apiErrorMessage(
          error,
          ui.t('locationSaveFailed'),
          ui.t('locationConnectionFailed'),
          ui.t('locationServerError'),
        )
      } finally {
        savingLocation.value = false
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
watch([() => auth.isAuthed, userLocation], () => {
  if (savingLocation.value) return
  if (auth.isAuthed && !userLocation.value && !locationRequested.value) {
    locationRequested.value = true
    void locateUser()
    return
  }
  void loadNearbyUsers()
}, { immediate: true })
watch(userLocation, (location) => {
  if (location && lmap.value) {
    lmap.value.fitBounds(L.circle(location, NEARBY_RADIUS_METERS).getBounds(), { maxZoom: 12 })
  }
})
watch(matches, () => { if (!searchArea.value) fit() })
watch(searchArea, (on) => { if (!on) fit() })
function pinIcon(l: Listing, active: boolean): L.Icon {
  const tone = active ? 'border-brand-deep bg-brand-deep text-white scale-110' : 'border-line bg-white text-ink'
  return L.divIcon({ className: 'darwin-pin', iconSize: [0, 0], html: `<span class="absolute -translate-x-1/2 -translate-y-1/2 whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-semibold shadow-md transition ${tone}">${l.price} DT</span>` }) as unknown as L.Icon
}
const markers = computed(() => results.value.map((l) => ({ l, icon: pinIcon(l, l.id === activeId.value) })))
const nearbyMarkers = computed(() => nearbyUsers.value.map((user) => {
  const initials = [...user.username.trim()].slice(0, 2).join('').toUpperCase() || 'U'
  const content = document.createElement('span')
  Object.assign(content.style, {
    position: 'relative',
    display: 'grid',
    width: '38px',
    height: '38px',
    placeItems: 'center',
    overflow: 'hidden',
    border: '3px solid white',
    borderRadius: '50%',
    background: '#7c3aed',
    color: 'white',
    boxShadow: '0 2px 8px rgba(18,35,63,.35)',
    font: '600 12px/1 ui-sans-serif,system-ui,sans-serif',
  })
  const fallback = document.createElement('span')
  fallback.textContent = initials
  content.append(fallback)

  if (user.avatar) {
    const avatar = document.createElement('img')
    avatar.src = user.avatar
    avatar.alt = ''
    Object.assign(avatar.style, {
      position: 'absolute',
      inset: '0',
      width: '100%',
      height: '100%',
      borderRadius: '50%',
      objectFit: 'cover',
    })
    avatar.addEventListener('error', () => avatar.remove(), { once: true })
    content.append(avatar)
  }

  const icon = L.divIcon({ className: 'nearby-user-pin', iconSize: [44, 44], iconAnchor: [22, 22], html: content }) as unknown as L.Icon
  return { user, icon }
}))
function openNearbyUser(userId: number) {
  void router.push({ name: 'messages', query: { userId: String(userId) } })
}
const control = 'rounded-2xl border border-line bg-mist px-4 py-3 text-sm text-ink outline-none transition focus:border-brand-deep focus:bg-white focus:ring-4 focus:ring-brand-deep/10'
const track = 'relative h-6 w-11 shrink-0 rounded-full bg-line transition peer-checked:bg-brand-deep peer-focus-visible:ring-4 peer-focus-visible:ring-brand-deep/20 after:absolute after:start-0.5 after:top-0.5 after:h-5 after:w-5 after:rounded-full after:bg-white after:shadow after:transition peer-checked:after:translate-x-5 rtl:peer-checked:after:-translate-x-5'
</script>

<template>
  <section class="bg-mist py-10">
    <div class="mx-auto max-w-7xl px-5">
      <p class="eyebrow text-brand-deep">{{ ui.t('map') }}</p>
      <h1 class="mt-2 text-3xl font-semibold tracking-tight text-ink md:text-4xl">{{ ui.t('mapPageTitle') }}</h1>
      <div class="keep-dark mt-6 rounded-3xl border border-line bg-white p-3 shadow-sm md:p-4" role="search">
        <div class="flex flex-col gap-3 md:flex-row">
          <input v-model="q" type="search" :placeholder="ui.t('searchPlaceholder')" :aria-label="ui.t('searchHomes')" :class="[control, 'flex-1']" />
          <select v-model="city" :aria-label="ui.t('allCities')" :class="control"><option value="">{{ ui.t('allCities') }}</option><option v-for="c in cities" :key="c" :value="c">{{ c }}</option></select>
          <select v-model="sort" aria-label="Sort by" :class="control"><option value="relevance">{{ ui.t('sortFeatured') }}</option><option value="price-asc">{{ ui.t('priceLowHigh') }}</option><option value="price-desc">{{ ui.t('priceHighLow') }}</option><option value="area-desc">{{ ui.t('largestFirst') }}</option></select>
        </div>
        <div class="mt-3 flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-line pt-3 text-sm">
          <div class="flex items-center gap-2"><span class="text-muted">{{ ui.t('rooms') }}</span><div class="flex gap-1 rounded-full bg-mist p-1"><button v-for="n in roomOptions" :key="n" type="button" class="rounded-full px-3 py-1 text-xs font-medium transition" :class="minRooms === n ? 'bg-ink text-white' : 'text-muted hover:text-ink'" @click="minRooms = n">{{ n === 0 ? ui.t('any') : `${n}+` }}</button></div></div>
          <label class="flex items-center gap-3 text-ink"><span class="text-muted">{{ ui.t('maxPrice') }}</span><input v-model.number="maxPrice" type="range" min="300" :max="PRICE_MAX" step="100" class="w-32 accent-brand-deep" /><span class="w-20 font-medium tabular-nums">{{ maxPrice }} DT</span></label>
          <label class="flex cursor-pointer items-center gap-2 text-ink"><input v-model="tourOnly" type="checkbox" class="peer sr-only" /><span :class="track"></span>{{ ui.t('tourOnly') }}</label>
          <button v-if="activeFilters" type="button" class="ms-auto text-sm font-semibold text-brand-deep hover:underline" @click="reset">{{ ui.t('resetFilters') }} ({{ activeFilters }})</button>
        </div>
      </div>
      <div class="mt-6 grid gap-6 lg:grid-cols-[1.4fr_.6fr]">
        <div class="keep-dark isolate h-[32rem] overflow-hidden rounded-3xl border border-line shadow-sm lg:sticky lg:top-24 lg:h-[calc(100vh-8rem)]" role="region" aria-label="Map of homes">
          <LMap :zoom="zoom" :center="center" :use-global-leaflet="false" class="h-full w-full" @ready="onReady" @moveend="syncBounds">
            <LTileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" layer-type="base" name="OpenStreetMap" attribution="&copy; OpenStreetMap contributors" />
            <LCircle v-if="auth.isAuthed && userLocation" :lat-lng="userLocation" :radius="NEARBY_RADIUS_METERS" :color="'#7c3aed'" :fill-opacity="0.08" />
            <LMarker v-for="m in markers" :key="m.l.id" :lat-lng="[m.l.lat, m.l.lng]" :icon="m.icon" @click="activeId = m.l.id"><LPopup><p class="text-sm font-semibold text-ink">{{ m.l.title }}</p><p class="text-xs text-muted">{{ m.l.city }} · {{ m.l.rooms }} rooms · {{ m.l.area }} m²</p><p class="mt-1 text-sm font-semibold text-brand-deep">{{ m.l.price }} DT / month</p></LPopup></LMarker>
            <LMarker v-for="marker in nearbyMarkers" :key="`user-${marker.user.id}`" :lat-lng="[marker.user.latitude, marker.user.longitude]" :icon="marker.icon" @click="openNearbyUser(marker.user.id)">
              <LPopup>
                <p class="text-sm font-semibold text-ink">{{ marker.user.username }}</p>
                <p class="text-xs text-muted">{{ marker.user.distance_km.toFixed(1) }} {{ ui.t('kilometersAway') }}</p>
                <RouterLink :to="{ name: 'messages', query: { userId: String(marker.user.id) } }" class="mt-2 inline-flex rounded-full bg-brand-deep px-3 py-1.5 text-xs font-semibold text-white">{{ ui.t('messageUser') }}</RouterLink>
              </LPopup>
            </LMarker>
            <LMarker v-if="userLocation" :lat-lng="userLocation" :icon="userLocationIcon"><LPopup>{{ ui.t('myLocation') }}</LPopup></LMarker>
          </LMap>
          <div class="pointer-events-none absolute inset-x-0 top-3 z-[1000] flex flex-wrap justify-center gap-2">
            <label class="map-overlay-control pointer-events-auto flex cursor-pointer items-center gap-2 rounded-full border border-line bg-white/90 px-4 py-2 text-xs font-medium text-ink shadow-md backdrop-blur-md"><input v-model="searchArea" type="checkbox" class="peer sr-only" /><span :class="track"></span>{{ ui.t('searchAsMove') }}</label>
            <button type="button" class="map-overlay-control pointer-events-auto rounded-full border border-line bg-white/90 px-4 py-2 text-xs font-medium text-ink shadow-md backdrop-blur-md transition hover:text-brand-deep disabled:opacity-70" :disabled="locating" @click="locateUser">{{ locating ? ui.t('processing') : ui.t('myLocation') }}</button>
          </div>
          <p v-if="locationError" role="alert" class="absolute inset-x-3 top-14 z-[1000] mx-auto w-fit rounded-xl border border-red-200 bg-white/95 px-4 py-2 text-xs text-red-700 shadow">{{ locationError }}</p>
          <p v-if="nearbyError" role="alert" class="absolute inset-x-3 bottom-3 z-[1000] mx-auto w-fit rounded-xl border border-red-200 bg-white/95 px-4 py-2 text-xs text-red-700 shadow">{{ ui.t(nearbyError) }}</p>
        </div>
        <div>
          <p class="mb-4 text-sm text-muted"><span class="font-semibold text-ink">{{ results.length }}</span> {{ results.length === 1 ? ui.t('home') : ui.t('homes') }}</p>
          <div class="space-y-3"><button v-for="l in results" :key="l.id" type="button" class="block w-full rounded-2xl border border-line bg-white p-4 text-start transition hover:border-brand-deep" :class="activeId === l.id ? 'ring-2 ring-brand-deep' : ''" @click="activeId = l.id; lmap?.setView([l.lat, l.lng], 14)"><p class="font-semibold text-ink">{{ l.title }}</p><p class="text-sm text-muted">{{ l.city }} · {{ l.rooms }} rooms</p><p class="mt-1 font-semibold text-brand-deep">{{ l.price }} DT / month</p></button></div>
          <section v-if="auth.isAuthed" class="mt-6 rounded-2xl border border-line bg-white p-4">
            <div class="flex items-center justify-between gap-2"><h2 class="font-semibold text-ink">{{ ui.t('nearbyUsers') }}</h2><span class="text-xs text-muted">10 km</span></div>
            <p v-if="locating" class="mt-2 text-sm text-muted">{{ ui.t('processing') }}</p>
            <p v-else-if="!userLocation" class="mt-2 text-sm text-muted">{{ ui.t('locationNotSet') }}</p>
            <p v-else-if="nearbyLoading" class="mt-2 text-sm text-muted">{{ ui.t('loadingNearbyUsers') }}</p>
            <p v-else-if="nearbyError" class="mt-2 text-sm text-red-700">{{ ui.t(nearbyError) }}</p>
            <p v-else-if="!nearbyUsers.length" class="mt-2 text-sm text-muted">{{ ui.t('noNearbyUsers') }}</p>
            <RouterLink v-for="user in nearbyUsers" :key="user.id" :to="{ name: 'messages', query: { userId: String(user.id) } }" class="mt-3 flex items-center justify-between gap-3 rounded-xl bg-mist px-3 py-2.5 transition hover:bg-tint/40">
              <span class="min-w-0"><span class="block truncate text-sm font-medium text-ink">{{ user.username }}</span><span class="block text-xs text-muted">{{ user.distance_km.toFixed(1) }} {{ ui.t('kilometersAway') }}</span></span>
              <span class="shrink-0 text-xs font-semibold text-brand-deep">{{ ui.t('messageUser') }}</span>
            </RouterLink>
          </section>
          <p v-else class="mt-6 rounded-2xl border border-line bg-white p-4 text-sm text-muted">{{ ui.t('signInToSeeNearbyUsers') }}</p>
        </div>
      </div>
    </div>
  </section>
</template>
