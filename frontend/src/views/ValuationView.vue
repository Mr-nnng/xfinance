<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { get } from '../api'
import SvgChart from '../components/SvgChart.vue'

const data = ref(null)
const loading = ref(true)
const refreshing = ref(false)
const error = ref('')
const selectedSymbol = ref('SH000300')
let controller = null

const INDEX_COLORS = {
  SH000300: 'var(--blue)',
  SH000016: 'var(--up)',
  SH000905: 'var(--accent)',
  SH000852: 'var(--down)',
  SH000906: 'var(--violet)',
  SH000510: 'var(--faint)',
}

const sourceLabel = {
  demo: '演示数据',
  csindex: '中证指数',
  cache: '本地缓存',
}

function indexColor(symbol) {
  return INDEX_COLORS[symbol] || 'var(--muted)'
}

function formatPe(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value).toFixed(2) + ' 倍'
}

function formatPeAxis(value) {
  return Number(value).toFixed(1)
}

function zoneOf(item) {
  const percentile = Number(item?.stats?.percentile) || 0
  if (percentile <= 30) return 'low'
  if (percentile >= 70) return 'high'
  return 'fair'
}

function zoneColor(item) {
  const zone = zoneOf(item)
  if (zone === 'low') return 'var(--down)'
  if (zone === 'high') return 'var(--up)'
  return 'var(--blue)'
}

function zoneText(item) {
  const zone = zoneOf(item)
  if (zone === 'low') return '低估'
  if (zone === 'high') return '高估'
  return '合理'
}

async function load() {
  controller?.abort()
  controller = new AbortController()
  if (!data.value) loading.value = true
  refreshing.value = true
  error.value = ''
  try {
    const response = await get('/valuations', undefined, controller.signal)
    data.value = response.data
    const indices = data.value?.indices || []
    if (indices.length && !indices.some((item) => item.symbol === selectedSymbol.value)) {
      selectedSymbol.value = indices[0].symbol
    }
  } catch (requestError) {
    if (requestError.name !== 'AbortError') error.value = requestError.message
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

onMounted(load)
onBeforeUnmount(() => controller?.abort())

const indices = computed(() => data.value?.indices || [])
const primaryIndices = computed(() =>
  indices.value.filter((item) =>
    ['SH000300', 'SH000016', 'SH000905', 'SH000852'].includes(item.symbol),
  ),
)
const sortedIndices = computed(() =>
  [...indices.value].sort((left, right) => left.stats.percentile - right.stats.percentile),
)
const selected = computed(
  () => indices.value.find((item) => item.symbol === selectedSymbol.value) || indices.value[0] || null,
)
const selectedStats = computed(() => selected.value?.stats || null)

const sourceText = computed(() => {
  const value = data.value?.meta?.source || ''
  return String(value)
    .split('+')
    .filter(Boolean)
    .map((item) => sourceLabel[item] || item)
    .join(' · ')
})

const asOf = computed(() => selected.value?.as_of || data.value?.meta?.as_of || '—')

const trendSeries = computed(() =>
  primaryIndices.value.map((item) => ({
    type: 'line',
    name: item.name,
    color: indexColor(item.symbol),
    axis: 'left',
    data: item.points,
    width: 1.8,
    format: (value) => Number(value).toFixed(2),
  })),
)

const selectedSeries = computed(() => {
  if (!selected.value) return []
  return [
    {
      type: 'area',
      name: selected.value.name + ' 市盈率(TTM)',
      color: 'var(--blue)',
      axis: 'left',
      data: selected.value.points,
      width: 2,
      format: (value) => Number(value).toFixed(2),
    },
  ]
})

const refLines = computed(() => {
  const stats = selectedStats.value
  if (!stats) return []
  return [
    { label: '均值', value: stats.mean, color: 'var(--accent)', axis: 'left' },
    { label: '高估', value: stats.high, color: 'var(--up)', axis: 'left' },
    { label: '低估', value: stats.low, color: 'var(--down)', axis: 'left' },
  ]
})

const detailCards = computed(() => {
  const stats = selectedStats.value
  if (!stats) return []
  return [
    { label: '当前市盈率(TTM)', value: formatPe(stats.current), sub: asOf.value },
    { label: '历史均值', value: formatPe(stats.mean), sub: stats.samples + ' 个周度样本' },
    { label: '下轨', value: formatPe(stats.low), sub: '均值 − 1σ 下沿参考' },
    { label: '上轨', value: formatPe(stats.high), sub: '均值 + 1σ 上沿参考' },
    {
      label: '历史分位',
      value: Number(stats.percentile).toFixed(0) + '%',
      sub: '历史周度值 ≤ 当前的占比',
    },
  ]
})

const footerNote = computed(() => {
  const stats = selectedStats.value
  if (!stats) return ''
  return (
    '观测点数 ' + stats.samples + ' 个 · 最新市盈率 ' + formatPe(stats.current) +
    ' · 历史均值 ' + formatPe(stats.mean) +
    ' · 标准差 σ ' + Number(stats.std).toFixed(2) +
    ' · 历史区间 ' + Number(stats.min).toFixed(2) + ' ~ ' + Number(stats.max).toFixed(2) +
    ' · 当前分位 ' + Number(stats.percentile).toFixed(1) + '%'
  )
})
</script>

<template>
  <div class="page">
    <header class="page-head">
      <div>
        <p class="eyebrow">Market valuation</p>
        <h1 class="page-title">市场估值</h1>
        <p class="page-sub">
          主要指数市盈率（TTM）与历史分位。周频、8 年窗口，黄线为历史均值，红/绿虚线为 ±1σ 参考线。
        </p>
      </div>
      <div class="head-meta">
        <span v-if="data" class="chip">数据截至 {{ asOf }}</span>
        <span v-if="data">来源 {{ sourceText }}</span>
        <button class="icon-btn" :class="{ spin: refreshing }" title="立即刷新" @click="load">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M21 12a9 9 0 1 1-2.64-6.36" />
            <path d="M21 3v6h-6" />
          </svg>
        </button>
      </div>
    </header>

    <div v-if="error" class="banner error">
      <span>{{ error }}</span>
      <button class="btn btn-sm" @click="load">重试</button>
    </div>

    <template v-if="loading && !data">
      <div class="valuation-summary-grid">
        <div v-for="index in 6" :key="index" class="skeleton" style="height: 98px"></div>
      </div>
      <div class="valuation-grid" style="margin-top: 13px">
        <div class="skeleton" style="height: 340px"></div>
        <div class="skeleton" style="height: 340px"></div>
      </div>
      <div class="skeleton" style="height: 420px; margin-top: 13px"></div>
    </template>

    <template v-else-if="data && indices.length">
      <section class="valuation-summary-grid">
        <button
          v-for="item in indices"
          :key="item.symbol"
          type="button"
          class="valuation-card"
          :class="{ active: selected && selected.symbol === item.symbol }"
          :title="item.stats.samples + ' 个周度样本 · 历史区间 ' + Number(item.stats.min).toFixed(2) + ' ~ ' + Number(item.stats.max).toFixed(2)"
          @click="selectedSymbol = item.symbol"
        >
          <span class="valuation-card-top">
            <span class="valuation-card-name">
              <i class="valuation-dot" :style="{ background: indexColor(item.symbol) }"></i>
              {{ item.name }}
            </span>
            <span class="zone-chip" :class="zoneOf(item)">{{ zoneText(item) }}</span>
          </span>
          <strong class="valuation-card-value">{{ formatPe(item.stats.current) }}</strong>
          <span class="valuation-card-sub">
            历史分位 {{ Number(item.stats.percentile).toFixed(0) }}% · 均值 {{ formatPe(item.stats.mean) }}
          </span>
        </button>
      </section>

      <div class="valuation-grid">
        <section class="panel">
          <div class="panel-head">
            <h2 class="panel-title">四大指数市盈率走势</h2>
            <span class="panel-sub">周频 · 近 8 年 · 单位：倍</span>
          </div>
          <SvgChart
            :series="trendSeries"
            :left-format="formatPeAxis"
            :height="300"
            empty-text="暂无指数走势"
          />
        </section>

        <section class="panel">
          <div class="panel-head">
            <h2 class="panel-title">主要指数市盈率历史分位</h2>
            <span class="panel-sub">柱长=历史分位 · 右侧为当前市盈率</span>
          </div>
          <div class="zone-legend">
            <span><i style="background: var(--down)"></i>低估 ≤30%</span>
            <span><i style="background: var(--blue)"></i>合理 30–70%</span>
            <span><i style="background: var(--up)"></i>高估 ≥70%</span>
          </div>
          <div class="percentile-list">
            <button
              v-for="item in sortedIndices"
              :key="item.symbol"
              type="button"
              class="percentile-row"
              :class="{ active: selected && selected.symbol === item.symbol }"
              @click="selectedSymbol = item.symbol"
            >
              <span class="percentile-name">{{ item.name }}</span>
              <span class="percentile-track">
                <i
                  :style="{
                    width: String(Math.max(2, Math.min(100, Number(item.stats.percentile)))) + '%',
                    background: zoneColor(item),
                  }"
                ></i>
              </span>
              <span class="percentile-value">
                {{ formatPe(item.stats.current) }} · {{ Number(item.stats.percentile).toFixed(0) }}%
              </span>
            </button>
          </div>
          <div class="chart-note">
            <span>历史分位 = 近 8 年周度市盈率中 ≤ 当前值的占比；低估 ≤ 30%，高估 ≥ 70%。</span>
          </div>
        </section>
      </div>

      <section v-if="selected" class="panel valuation-detail-panel">
        <div class="panel-head">
          <div>
            <h2 class="panel-title">{{ selected.name }}市盈率趋势</h2>
            <p class="fund-section-sub">
              当前 {{ formatPe(selected.stats.current) }} · 分位 {{ Number(selected.stats.percentile).toFixed(0) }}%
            </p>
          </div>
          <div class="metric-tabs">
            <button
              v-for="item in indices"
              :key="item.symbol"
              type="button"
              :class="{ active: selected.symbol === item.symbol }"
              @click="selectedSymbol = item.symbol"
            >
              {{ item.name }}
            </button>
          </div>
        </div>

        <div class="valuation-cards">
          <div v-for="card in detailCards" :key="card.label" class="f-card">
            <span class="f-card-label">{{ card.label }}</span>
            <strong class="f-card-value">{{ card.value }}</strong>
            <span class="f-card-sub">{{ card.sub }}</span>
          </div>
        </div>

        <SvgChart
          :series="selectedSeries"
          :ref-lines="refLines"
          :left-format="(value) => Number(value).toFixed(2)"
          :height="330"
          empty-text="暂无估值数据"
        />

        <div class="chart-note">
          <span>{{ footerNote }}</span>
        </div>
      </section>

      <footer class="footer-note">
        <span>数据源：{{ sourceText }} · 周频取每周最后一个交易日 · 8 年历史窗口</span>
        <span>历史统计刻度，不构成涨跌预测</span>
      </footer>
    </template>

    <div v-else class="empty-state">暂无市场估值数据。</div>
  </div>
</template>
