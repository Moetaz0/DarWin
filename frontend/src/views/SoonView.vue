<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useUiStore } from '@/stores/ui'

const route = useRoute()
const ui = useUiStore()
</script>

<template>
  <section class="mx-auto max-w-xl px-5 py-28 text-center">
    <h1 class="text-3xl font-semibold">{{ ui.t(String(route.meta.title ?? 'comingSoon')) }}</h1>
    <p class="mt-3 text-muted">{{ ui.t('comingSoon') }}</p>
    <RouterLink to="/" class="btn btn-teal mt-8">{{ ui.t('backHome') }}</RouterLink>
  </section>
</template>