import { computed, ref, watch } from 'vue'

const STORAGE_KEY = 'xfinance-theme'
const theme = ref('dark')
let initialized = false

function apply() {
  const root = document.documentElement
  root.dataset.theme = theme.value
  root.style.colorScheme = theme.value
}

export function initTheme() {
  if (initialized) return
  initialized = true
  let stored = null
  try {
    stored = window.localStorage.getItem(STORAGE_KEY)
  } catch {
    stored = null
  }
  if (stored === 'light' || stored === 'dark') {
    theme.value = stored
  }
  apply()
  watch(theme, (value) => {
    apply()
    try {
      window.localStorage.setItem(STORAGE_KEY, value)
    } catch {
      // ignore storage failures
    }
  })
}

export function useTheme() {
  initTheme()
  return {
    theme,
    isLight: computed(() => theme.value === 'light'),
    toggleTheme: () => {
      theme.value = theme.value === 'light' ? 'dark' : 'light'
    },
  }
}

export function chartColors() {
  const light = theme.value === 'light'
  return {
    light,
    text: light ? '#64748b' : '#8b9bb0',
    gridVert: light ? 'rgba(15, 23, 42, 0.05)' : 'rgba(255, 255, 255, 0.025)',
    gridHorz: light ? 'rgba(15, 23, 42, 0.07)' : 'rgba(255, 255, 255, 0.045)',
    crosshair: light ? 'rgba(150, 100, 20, 0.45)' : 'rgba(240, 179, 91, 0.35)',
    crosshairSoft: light ? 'rgba(150, 100, 20, 0.32)' : 'rgba(240, 179, 91, 0.25)',
    labelBg: light ? '#ffffff' : '#1d2836',
    labelText: light ? '#0f172a' : '#e9eef5',
    markerBorder: light ? '#ffffff' : '#0d131a',
    accent: light ? '#b7791f' : '#f0b35b',
    accentSoft: light ? 'rgba(183, 121, 31, 0.2)' : 'rgba(240, 179, 91, 0.2)',
    accentGradient: light ? '#d99a3a' : '#f6c678',
    accentGradientEnd: light ? '#a86d17' : '#e2a247',
    up: light ? '#d64545' : '#f2555a',
    down: light ? '#0f9d6b' : '#19b97a',
    upSoft: light ? 'rgba(214, 69, 69, 0.5)' : 'rgba(242, 85, 90, 0.55)',
    downSoft: light ? 'rgba(15, 157, 107, 0.5)' : 'rgba(25, 185, 122, 0.5)',
    blue: light ? '#2f78d6' : '#4b9cff',
    violet: light ? '#7c5cd6' : '#c084fc',
    bench: light ? '#12946a' : '#20b979',
    mean: light ? '#b8860b' : '#f2c94c',
    faint: light ? '#7b8a9d' : '#617184',
    muted: light ? '#475569' : '#93a1b3',
    separator: light ? '#cbd5e1' : '#1b2735',
    gridSoft: light ? 'rgba(15, 23, 42, 0.12)' : 'rgba(255, 255, 255, 0.14)',
  }
}
