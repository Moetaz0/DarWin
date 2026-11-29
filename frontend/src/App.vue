<script setup lang="ts">
import NavBar from '@/components/NavBar.vue'
import FooterBar from '@/components/FooterBar.vue'
import { useUiStore } from '@/stores/ui'
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { useRoute } from 'vue-router'
import logo from '@/assets/images/logo.png'
import darkLogo from '@/assets/images/logo-dark.png'

const ui = useUiStore()
const route = useRoute()
const isMessagesPage = computed(() => route.name === 'messages')
const isImmersivePage = computed(() => isMessagesPage.value || route.meta.hideFooter === true)
const scrollProgress = ref(0)

function updateScrollProgress() {
  const scrollable = document.documentElement.scrollHeight - window.innerHeight
  scrollProgress.value = scrollable > 0 ? (window.scrollY / scrollable) * 100 : 0
}

function goToTop() {
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

onMounted(() => {
  ui.initialize()
  updateScrollProgress()
  window.addEventListener('scroll', updateScrollProgress, { passive: true })
  window.addEventListener('resize', updateScrollProgress)
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', updateScrollProgress)
  window.removeEventListener('resize', updateScrollProgress)
})
</script>

<template>
  <Transition name="loader">
    <div v-if="ui.isLoading" class="app-loader" role="status" aria-live="polite" aria-label="Loading">
      <div class="app-loader-card">
        <img :src="ui.theme === 'dark' ? darkLogo : logo" alt="DarWin" class="app-loader-logo" />
        <span class="app-loader-spinner" aria-hidden="true"></span>
      </div>
    </div>
  </Transition>
  <NavBar />
  <div v-if="!isImmersivePage" class="scroll-progress-track" aria-hidden="true">
    <div class="scroll-progress-bar" :style="{ width: `${scrollProgress}%` }"></div>
  </div>
  <main :class="isMessagesPage ? 'h-[calc(100dvh-4.5rem)] overflow-hidden' : 'min-h-[70vh]'"><RouterView /></main>
  <FooterBar v-if="!isImmersivePage" />
  <button v-if="!isImmersivePage && scrollProgress > 8" class="back-to-top" aria-label="Return to top" @click="goToTop">↑</button>
</template>