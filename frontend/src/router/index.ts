import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

declare module 'vue-router' {
  interface RouteMeta {
    requiresAuth?: boolean
    landlordOnly?: boolean
    guestOnly?: boolean
    hideFooter?: boolean
    title?: string
  }
}

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: () => ({ top: 0 }),
  routes: [
    { path: '/', name: 'home', component: () => import('@/views/HomeView.vue') },
    { path: '/explore', name: 'explore', component: () => import('@/views/ExploreView.vue') },
    { path: '/similar-homes', name: 'similar-homes', component: () => import('@/views/SimilarHomesView.vue') },
    { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue'), meta: { guestOnly: true } },
    { path: '/register', name: 'register', component: () => import('@/views/RegisterView.vue'), meta: { guestOnly: true } },
    { path: '/dashboard', name: 'dashboard', component: () => import('@/views/DashboardView.vue'), meta: { requiresAuth: true, title: 'dashboard' } },
    { path: '/settings', name: 'settings', component: () => import('@/views/SettingsView.vue'), meta: { requiresAuth: true, title: 'settings' } },
    { path: '/messages', name: 'messages', component: () => import('@/views/MessagesView.vue'), meta: { requiresAuth: true, title: 'messages' } },
    { path: '/auth/verify', name: 'verify-email', component: () => import('@/views/VerifyEmailView.vue') },
    { path: '/auth/reset-password', name: 'reset-password', component: () => import('@/views/PasswordResetView.vue') },
    {
      path: '/add-property', name: 'add', component: () => import('@/views/AddBuildingView.vue'),
      meta: { requiresAuth: true, landlordOnly: true, title: 'addProperty' },
    },
    { path: '/map', name: 'map', component: () => import('@/views/MapView.vue'), meta: { title: 'map' } },
    { path: '/tours', name: 'tours', component: () => import('@/views/TourView.vue') },
    { path: '/assistant', name: 'assistant', component: () => import('@/views/AssistantView.vue'), meta: { requiresAuth: true, hideFooter: true, title: 'assistant' } },
    { path: '/about', name: 'about', component: () => import('@/views/AboutView.vue'), meta: { title: 'about' } },
    { path: '/contact', name: 'contact', component: () => import('@/views/ContactView.vue'), meta: { title: 'contact' } },
    { path: '/privacy', name: 'privacy', component: () => import('@/views/LegalView.vue'), meta: { title: 'privacy' } },
    { path: '/terms', name: 'terms', component: () => import('@/views/LegalView.vue'), meta: { title: 'terms' } },
  ],
})

router.beforeEach(async (to) => {
  useUiStore().startLoading()
  const auth = useAuthStore()
  if (!auth.user && localStorage.getItem('access')) await auth.fetchMe()
  if (to.meta.requiresAuth && !auth.isAuthed) return { name: 'login' }
  if (to.meta.landlordOnly && !auth.isLandlord) return { name: 'home' }
  if (to.meta.guestOnly && auth.isAuthed) return { name: 'home' }
})

router.afterEach(() => {
  window.setTimeout(() => useUiStore().stopLoading(), 450)
})

router.onError(() => {
  useUiStore().stopLoading()
})

export default router