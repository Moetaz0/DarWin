<script setup lang="ts">
import { ref } from 'vue'
import { useUiStore } from '@/stores/ui'

const sent = ref(false)
const ui = useUiStore()

function submit() {
  sent.value = true
}
</script>

<template>
  <section class="bg-sand py-16 text-navy sm:py-24">
    <div class="mx-auto grid max-w-6xl gap-12 px-5 lg:grid-cols-[.8fr_1.2fr] lg:items-start">
      <div>
        <p class="text-xs font-semibold uppercase tracking-[0.2em] text-teal">{{ ui.t('contact') }}</p>
        <h1 class="mt-3 text-4xl font-semibold tracking-tight sm:text-5xl">{{ ui.t('contactTitle') }}</h1>
        <p class="mt-5 leading-7 text-navy/65">{{ ui.t('contactIntro') }}</p>
        <div class="mt-8 space-y-4 text-sm">
          <p><span class="font-semibold">Email</span><br /><a class="text-teal hover:underline" href="mailto:hello@darwin.tn">hello@darwin.tn</a></p>
          <p><span class="font-semibold">{{ ui.t('phone') }}</span><br /><a class="text-teal hover:underline" href="tel:+21670000000">+216 70 000 000</a></p>
          <p><span class="font-semibold">{{ ui.t('hours') }}</span><br /><span class="text-navy/60">{{ ui.t('mondayFriday') }}</span></p>
        </div>
      </div>

      <form class="rounded-3xl bg-white p-6 shadow-sm sm:p-8" @submit.prevent="submit">
        <div v-if="sent" class="rounded-2xl bg-teal/10 p-5 text-sm text-navy">
          <p class="font-semibold text-teal">{{ ui.t('messageSent') }}</p>
          <p class="mt-1 text-navy/65">{{ ui.t('messageSentText') }}</p>
          <button type="button" class="mt-4 text-sm font-medium text-teal hover:underline" @click="sent = false">{{ ui.t('sendAnother') }}</button>
        </div>
        <template v-else>
          <div class="grid gap-5 sm:grid-cols-2">
            <label class="text-sm font-medium">{{ ui.t('name') }}<input required class="input mt-2" :placeholder="ui.t('yourName')" /></label>
            <label class="text-sm font-medium">{{ ui.t('email') }}<input required type="email" class="input mt-2" :placeholder="ui.t('emailAddress')" /></label>
          </div>
          <label class="mt-5 block text-sm font-medium">{{ ui.t('subject') }}<input required class="input mt-2" :placeholder="ui.t('howHelp')" /></label>
          <label class="mt-5 block text-sm font-medium">{{ ui.t('message') }}<textarea required rows="5" class="input mt-2 resize-none" :placeholder="ui.t('messagePlaceholder')" /></label>
          <button class="btn btn-teal mt-6 w-full sm:w-auto" type="submit">{{ ui.t('sendMessage') }}</button>
        </template>
      </form>
    </div>
  </section>
</template>
