<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { get } from '../api'
import SearchBox from './SearchBox.vue'
import { useTheme } from '../composables/useTheme'

const route = useRoute()
const { theme, toggleTheme } = useTheme()
const status = ref(null)
const error = ref(false)
let timer = null

const mode = computed(() => status.value?.data_mode || 'auto')
const market = computed(() => status.value?.market || { label: '连接中', is_open: false })
const modeLabel = computed(() => (mode.value === 'live' ? 'LIVE' : mode.value === 'demo' ? 'DEMO' : 'AUTO'))
const overviewActive = computed(() => ['overview', 'instrument', 'custom-index'].includes(route.name))

async function load() {
  try {
    const response = await get('/meta/status')
    status.value = response.data
    error.value = false
  } catch {
    error.value = true
  }
}

function schedule() {
  timer = window.setTimeout(async () => {
    if (!document.hidden) await load()
    schedule()
  }, 30000)
}

onMounted(() => {
  load()
  schedule()
})

onBeforeUnmount(() => window.clearTimeout(timer))
</script>

<template>
  <header class="app-header">
    <div class="header-inner">
      <router-link to="/" class="brand" aria-label="xfinance 首页">
        <img class="brand-mark" src="/xfinance.svg" alt="" />
        <span>
          <span class="brand-name">xfinance</span>
          <span class="brand-sub">Hard-money lens</span>
        </span>
      </router-link>

      <nav class="nav">
        <router-link to="/" :class="{ 'nav-active': overviewActive }">总览</router-link>
        <router-link to="/valuation">估值</router-link>
        <router-link to="/tools">工具箱</router-link>
      </nav>
      <span class="mode-chip mobile-mode" :class="mode">{{ modeLabel }}</span>

      <div class="header-right">
        <SearchBox />
        <div class="market-status" :title="market.as_of || '正在连接后端'">
          <span class="status-dot" :class="{ open: market.is_open, offline: error }"></span>
          <span>{{ market.label }}</span>
          <span class="mode-chip" :class="mode">{{ modeLabel }}</span>
        </div>
        <button
          class="theme-toggle"
          type="button"
          :title="theme === 'dark' ? '切换为浅色主题' : '切换为深色主题'"
          :aria-label="theme === 'dark' ? '切换为浅色主题' : '切换为深色主题'"
          @click="toggleTheme"
        >
          <svg v-if="theme === 'dark'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />
          </svg>
          <svg v-else width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
          </svg>
        </button>
      </div>
    </div>
  </header>
</template>
