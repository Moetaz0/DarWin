<script setup lang="ts">
import { ref } from 'vue'
import logo from '@/assets/images/logo.png'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const email = ref('')
const subscribed = ref(false)
const auth = useAuthStore()
const ui = useUiStore()

function subscribe() {
  if (!email.value) return
  subscribed.value = true
}
</script>

<template>
  <footer class="keep-dark border-t border-white/10 bg-navy text-white">
    <div class="mx-auto max-w-7xl px-5">
      <div class="grid gap-12 py-14 lg:grid-cols-[1.35fr_1fr_1fr_1.35fr] lg:gap-10">
        <div>
          <RouterLink to="/" class="inline-flex items-center">
            <img :src="logo" alt="DarWin" class="h-11 w-auto object-contain" />
          </RouterLink>
          <p class="mt-5 max-w-xs text-sm leading-6 text-white/55">
            {{ ui.t('footerTagline') }}
          </p>
          <div class="mt-6 flex gap-2">
            <a href="https://www.instagram.com" target="_blank" rel="noreferrer" aria-label="Instagram"
              class="grid h-9 w-9 place-items-center rounded-full border border-white/10 text-xs font-semibold text-white/65 transition hover:border-teal hover:bg-teal/10 hover:text-teal">IG</a>
            <a href="https://www.facebook.com" target="_blank" rel="noreferrer" aria-label="Facebook"
              class="grid h-9 w-9 place-items-center rounded-full border border-white/10 text-xs font-semibold text-white/65 transition hover:border-teal hover:bg-teal/10 hover:text-teal">f</a>
            <a href="https://www.linkedin.com" target="_blank" rel="noreferrer" aria-label="LinkedIn"
              class="grid h-9 w-9 place-items-center rounded-full border border-white/10 text-xs font-semibold text-white/65 transition hover:border-teal hover:bg-teal/10 hover:text-teal">in</a>
          </div>
        </div>

        <div>
          <h2 class="text-sm font-semibold text-white">{{ ui.t('explore') }}</h2>
          <nav class="mt-5 flex flex-col items-start gap-3 text-sm text-white/55">
            <RouterLink to="/explore" class="transition hover:text-teal">{{ ui.t('findHome') }}</RouterLink>
            <RouterLink to="/tours" class="transition hover:text-teal">{{ ui.t('tours') }}</RouterLink>
            <RouterLink to="/map" class="transition hover:text-teal">{{ ui.t('exploreMap') }}</RouterLink>
            <RouterLink to="/assistant" class="transition hover:text-teal">{{ ui.t('assistant') }}</RouterLink>
          </nav>
        </div>

        <div>
          <h2 class="text-sm font-semibold text-white">{{ ui.t('about') }}</h2>
          <nav class="mt-5 flex flex-col items-start gap-3 text-sm text-white/55">
            <RouterLink to="/about" class="transition hover:text-teal">{{ ui.t('about') }}</RouterLink>
            <RouterLink to="/contact" class="transition hover:text-teal">{{ ui.t('contact') }}</RouterLink>
            <RouterLink to="/register" class="transition hover:text-teal">{{ ui.t('listProperty') }}</RouterLink>
            <a href="mailto:hello@darwin.tn" class="transition hover:text-teal">hello@darwin.tn</a>
          </nav>
        </div>

        <div>
          <h2 class="text-sm font-semibold text-white">{{ ui.t('stayLoop') }}</h2>
          <p class="mt-5 text-sm leading-6 text-white/55">{{ ui.t('newsletterText') }}</p>
          <form v-if="!auth.isAuthed && !ui.newsletter && !subscribed" class="mt-4 flex rounded-xl border border-white/10 bg-white/5 p-1.5 focus-within:border-teal/60" @submit.prevent="subscribe">
            <label class="sr-only" for="footer-email">Email address</label>
            <input id="footer-email" v-model="email" required type="email" :placeholder="ui.t('emailAddress')"
              class="min-w-0 flex-1 bg-transparent px-3 py-2 text-sm text-white outline-none placeholder:text-white/35" />
            <button type="submit" class="rounded-lg bg-teal px-3 py-2 text-xs font-semibold text-white transition hover:brightness-110">{{ ui.t('join') }}</button>
          </form>
          <p v-else-if="subscribed || ui.newsletter" class="mt-4 rounded-xl bg-teal/10 px-4 py-3 text-sm text-teal">{{ ui.t('thanksOnList') }}</p>
          <p class="mt-3 text-xs text-white/35">{{ ui.t('noSpam') }}</p>
        </div>
      </div>

      <div class="flex flex-col gap-4 border-t border-white/10 py-6 text-xs text-white/40 sm:flex-row sm:items-center sm:justify-between">
        <p>© {{ new Date().getFullYear() }} DarWin. {{ ui.t('allRightsReserved') }}</p>
        <nav class="flex gap-5">
          <a href="/privacy" target="_blank" rel="noopener noreferrer" class="transition hover:text-white/75">{{ ui.t('privacy') }}</a>
          <a href="/terms" target="_blank" rel="noopener noreferrer" class="transition hover:text-white/75">{{ ui.t('terms') }}</a>
          <a href="mailto:hello@darwin.tn" class="transition hover:text-white/75">{{ ui.t('support') }}</a>
        </nav>
        <p class="flex items-center gap-1.5"><span class="h-1.5 w-1.5 rounded-full bg-teal"></span> {{ ui.t('builtBetterLiving') }}</p>
      </div>
    </div>
  </footer>
</template>