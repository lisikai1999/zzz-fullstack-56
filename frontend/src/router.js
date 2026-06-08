import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/sources' },
  { path: '/sources', component: () => import('./views/Sources.vue') },
  { path: '/scan/:sourceId', component: () => import('./views/ScanResults.vue') },
  { path: '/masking/:sourceId', component: () => import('./views/MaskingConfig.vue') },
  { path: '/privacy/:sourceId', component: () => import('./views/PrivacyAnalysis.vue') },
  { path: '/synthetic/:sourceId', component: () => import('./views/SyntheticData.vue') },
]

export default createRouter({
  history: createWebHistory(),
  routes,
})
