<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { get } from '../api'
import { tone } from '../utils'
import SvgChart from './SvgChart.vue'

const props = defineProps({
  symbol: { type: String, required: true },
})

const data = ref(null)
const loading = ref(false)
const error = ref('')
let controller = null

const tabs = [
  { key: 'revenue', label: '业绩趋势' },
  { key: 'profit', label: '利润趋势' },
  { key: 'dividend', label: '公司分红' },
  { key: 'balance', label: '资产负债' },
  { key: 'valuation', label: '估值分析' },
]

const metricOptions = [
  { key: 'pe', label: '市盈率 PE' },
  { key: 'ps', label: '市销率 PS' },
  { key: 'pb', label: '市净率 PB' },
  { key: 'dividend_yield', label: '股息率' },
]

const activeTab = ref('revenue')
const activeMetric = ref('pe')

const sourceLabel = {
  demo: '演示数据',
  tdx: '通达信',
  sina: '新浪财经',
  eastmoney: '东方财富',
  csindex: '中证指数',
  cache: '缓存',
}

async function load() {
  controller?.abort()
  controller = new AbortController()
  loading.value = true
  error.value = ''
  try {
    const response = await get(
      '/instruments/' + props.symbol + '/fundamentals',
      undefined,
      controller.signal,
    )
    data.value = response.data
  } catch (requestError) {
    if (requestError.name !== 'AbortError') {
      error.value = requestError.message
      data.value = null
    }
  } finally {
    loading.value = false
  }
}

watch(
  () => props.symbol,
  () => {
    data.value = null
    activeTab.value = 'revenue'
    activeMetric.value = 'pe'
    load()
  },
  { immediate: true },
)

onBeforeUnmount(() => controller?.abort())

const meta = computed(() => data.value?.meta || null)
const summary = computed(() => data.value?.summary || {})

function amountParts(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return { value: '—', unit: '' }
  }
  const number = Number(value)
  const abs = Math.abs(number)
  const format = (scaled) =>
    scaled.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  if (abs >= 1e12) return { value: format(number / 1e12), unit: '万亿' }
  if (abs >= 1e8) return { value: format(number / 1e8), unit: '亿' }
  if (abs >= 1e4) return { value: format(number / 1e4), unit: '万' }
  return { value: number.toFixed(2), unit: '元' }
}

function fmtAmount(value) {
  const parts = amountParts(value)
  return parts.unit ? parts.value + ' ' + parts.unit : parts.value
}

function fmtYiFromRaw(value, digits = 1) {
  if (value === null || value === undefined) return '—'
  return (
    (Number(value) / 1e8).toLocaleString('zh-CN', {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }) + ' 亿'
  )
}

function fmtChartAmount(value, digits = 1) {
  if (value === null || value === undefined) return '—'
  const number = Number(value)
  if (Math.abs(number) >= 10000) {
    return (
      (number / 10000).toLocaleString('zh-CN', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }) + ' 万亿'
    )
  }
  return (
    number.toLocaleString('zh-CN', {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }) + ' 亿'
  )
}

function fmtAxisAmount(value) {
  const number = Number(value)
  if (number === 0) return '0'
  if (Math.abs(number) >= 10) return Math.round(number).toLocaleString('zh-CN')
  return number.toFixed(1)
}

function fmtPct(value, digits = 2, signed = false) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  const number = Number(value)
  return (signed && number > 0 ? '+' : '') + number.toFixed(digits) + '%'
}

function fmtMultiple(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  const number = Number(value)
  if (number >= 1000) return number.toLocaleString('zh-CN', { maximumFractionDigits: 0 }) + ' 倍'
  if (number >= 100) return number.toFixed(0) + ' 倍'
  return number.toFixed(2) + ' 倍'
}

function quarterLabel(reportDate) {
  if (!reportDate) return '—'
  const year = reportDate.slice(0, 4)
  const month = Number(reportDate.slice(5, 7))
  return year + 'Q' + (Math.floor((month - 1) / 3) + 1)
}

const reportLabel = computed(() => quarterLabel(meta.value?.report_date))
const sourceText = computed(() => {
  const m = meta.value
  if (!m) return ''
  const sources = [m.source, m.market_source].filter(Boolean).map((item) => sourceLabel[item] || item)
  return [...new Set(sources)].join(' · ')
})

const heroCards = computed(() => {
  const s = summary.value
  const m = meta.value
  return [
    {
      label: '最新总市值',
      ...amountParts(s.market_cap),
      sub: m?.price_date ? '截至 ' + m.price_date : '—',
    },
    {
      label: '滚动营收 TTM',
      ...amountParts(s.revenue_ttm),
      sub: '报告期 ' + reportLabel.value,
    },
    {
      label: '市盈率 PE(TTM)',
      value: s.pe_ttm === null || s.pe_ttm === undefined ? '—' : Number(s.pe_ttm).toFixed(2),
      unit: '倍',
      sub: '报告期 ' + reportLabel.value,
    },
    {
      label: '净利率 TTM',
      value: s.net_margin === null || s.net_margin === undefined ? '—' : Number(s.net_margin).toFixed(2),
      unit: '%',
      sub: '归母净利 ÷ 总营收',
    },
  ]
})

const metricCards = computed(() => {
  const s = summary.value
  const peStats = s.pe_stats
  const deductedRatio =
    s.deducted_net_profit_ttm && s.net_profit_ttm
      ? (s.deducted_net_profit_ttm / s.net_profit_ttm) * 100
      : null
  return [
    {
      label: '毛利率 TTM',
      value: s.gross_margin === null || s.gross_margin === undefined ? '—' : Number(s.gross_margin).toFixed(2) + '%',
      sub: '毛利 ÷ 总营收',
    },
    {
      label: 'ROE (TTM)',
      value: s.roe_ttm === null || s.roe_ttm === undefined ? '—' : Number(s.roe_ttm).toFixed(2) + '%',
      sub: '归母净利 ÷ 平均归母净资产',
    },
    {
      label: '扣非净利 TTM',
      value: fmtAmount(s.deducted_net_profit_ttm),
      sub: deductedRatio === null ? '扣非 ÷ 归母净利 —' : '扣非 ÷ 归母净利 ' + deductedRatio.toFixed(1) + '%',
    },
    {
      label: '资产负债率',
      value: s.debt_ratio === null || s.debt_ratio === undefined ? '—' : Number(s.debt_ratio).toFixed(2) + '%',
      sub: '总负债 ÷ 总资产',
    },
    {
      label: '现金 + 短期债务',
      value: fmtMultiple(s.cash_to_short_debt),
      sub: '现金 ' + fmtYiFromRaw(s.cash) + ' ÷ 短期债务 ' + fmtYiFromRaw(s.short_debt),
    },
    {
      label: '经营现金流 TTM',
      value: fmtAmount(s.operating_cashflow_ttm),
      sub: '经营活动现金流净额',
    },
    {
      label: '净利润同比',
      value: fmtPct(s.net_profit_yoy, 2, true),
      sub: 'TTM 同比 · ' + reportLabel.value,
      tone: tone(s.net_profit_yoy),
    },
    {
      label: '最近年度分红率',
      value: s.latest_payout === null || s.latest_payout === undefined ? '—' : Number(s.latest_payout).toFixed(2) + '%',
      sub: '本年分红 ÷ 去年净利',
    },
    {
      label: '股息率',
      value: s.dividend_yield === null || s.dividend_yield === undefined ? '—' : Number(s.dividend_yield).toFixed(2) + '%',
      sub: '近 12 个月分红 ÷ 现价',
    },
    {
      label: 'PE 分位（8年）',
      value: s.pe_percentile === null || s.pe_percentile === undefined ? '—' : Number(s.pe_percentile).toFixed(0) + '%',
      sub: peStats
        ? '低估 ' + Number(peStats.low).toFixed(1) + ' · 高估 ' + Number(peStats.high).toFixed(1)
        : '历史周度样本',
    },
  ]
})

const growthItems = computed(() => {
  const items = data.value?.growth?.items || []
  const values = items.map((item) => (item.value === null || item.value === undefined ? 0 : Number(item.value)))
  const maxAbs = Math.max(1, ...values.map((value) => Math.abs(value)))
  const hasNegative = values.some((value) => value < 0)
  const trackHeight = 152
  const zeroY = hasNegative ? 104 : trackHeight
  const upSpan = zeroY - 24
  const downSpan = Math.max(20, trackHeight - zeroY - 20)
  return items.map((item, index) => {
    const value = item.value === null || item.value === undefined ? null : Number(item.value)
    const valid = value !== null
    const magnitude = valid ? Math.abs(value) / maxAbs : 0
    const signPositive = valid ? value >= 0 : true
    const barHeight = valid ? Math.max(3, magnitude * (signPositive ? upSpan : downSpan)) : 0
    const top = valid ? (signPositive ? zeroY - barHeight : zeroY) : zeroY
    const labelTop = signPositive ? top - 18 : top + barHeight + 4
    return {
      ...item,
      valid,
      value,
      tone: valid ? tone(value) : 'flat',
      text: valid ? (value > 0 ? '+' : '') + value.toFixed(2) + '%' : '—',
      barStyle: {
        top: top + 'px',
        height: barHeight + 'px',
        background: signPositive ? 'var(--blue)' : 'var(--up)',
      },
      labelStyle: { top: labelTop + 'px' },
      zeroStyle: { top: zeroY + 'px' },
    }
  })
})

const revenueSeries = computed(() => {
  const trend = data.value?.revenue_trend
  if (!trend) return []
  return [
    {
      type: 'bar',
      name: 'TTM 总营收',
      color: 'var(--blue)',
      axis: 'left',
      data: trend.bars.map((bar) => ({
        time: bar.time,
        value: bar.value / 1e8,
        label: bar.label,
      })),
      format: (value) => fmtChartAmount(value),
    },
    {
      type: 'line',
      name: '每周总市值',
      color: 'var(--accent)',
      axis: 'right',
      data: trend.market_cap.map((point) => ({
        time: point.time,
        value: point.value / 1e8,
      })),
      format: (value) => fmtChartAmount(value),
    },
  ]
})

const revenueRange = computed(() => {
  const bars = data.value?.revenue_trend?.bars || []
  if (!bars.length) return ''
  return bars[0].label + ' – ' + bars[bars.length - 1].label
})

const profitSeries = computed(() => {
  const trend = data.value?.profit_trend
  if (!trend) return []
  return [
    {
      type: 'bar',
      name: '归母净利润 TTM',
      color: 'var(--blue)',
      axis: 'left',
      data: trend.bars.map((bar) => ({
        time: bar.time,
        value: bar.value / 1e8,
        label: bar.label,
      })),
      format: (value) => fmtChartAmount(value),
    },
    {
      type: 'line',
      name: '净利率 TTM',
      color: 'var(--up)',
      axis: 'right',
      data: trend.net_margin,
      format: (value) => Number(value).toFixed(1) + '%',
    },
    {
      type: 'line',
      name: '毛利率',
      color: 'var(--down)',
      axis: 'right',
      data: trend.gross_margin,
      format: (value) => Number(value).toFixed(1) + '%',
    },
  ]
})

const dividendSeries = computed(() => {
  const items = data.value?.dividends || []
  const bars = items.map((item) => ({
    time: item.year + '-01-01',
    value: item.amount / 1e8,
    label: String(item.year),
    color: item.count > 1 ? 'var(--up)' : 'var(--blue)',
    labelColor: item.count > 1 ? 'var(--up)' : 'var(--blue)',
  }))
  const payouts = items
    .filter((item) => item.payout !== null && item.payout !== undefined)
    .map((item) => ({
      time: item.year + '-01-01',
      value: item.payout,
    }))
  return [
    {
      type: 'bar',
      name: '公司分红',
      color: 'var(--blue)',
      axis: 'left',
      barLabels: true,
      data: bars,
      format: (value) => Number(value).toFixed(1) + ' 亿',
    },
    {
      type: 'line',
      name: '分红率',
      color: 'var(--violet)',
      axis: 'right',
      data: payouts,
      format: (value) => Number(value).toFixed(1) + '%',
    },
  ]
})

const interimYears = computed(() =>
  (data.value?.dividends || [])
    .filter((item) => item.count > 1)
    .map((item) => item.year),
)

const balance = computed(() => data.value?.balance || null)
const balanceItems = computed(() => {
  if (!balance.value) return []
  return [
    ...balance.value.assets.map((item) => ({ ...item, kind: 'asset' })),
    ...balance.value.liabilities.map((item) => ({ ...item, kind: 'liability' })),
  ]
})
const balanceMax = computed(() => {
  const values = balanceItems.value.map((item) => item.value)
  return Math.max(1, ...values)
})
function balanceHeight(item) {
  return Math.max(2, (item.value / balanceMax.value) * 220)
}
function balanceShare(item) {
  const total = item.kind === 'asset' ? balance.value?.total_assets : balance.value?.total_liabilities
  if (!total) return ''
  return ((item.value / total) * 100).toFixed(1) + '%'
}

const metric = computed(() => data.value?.valuation?.[activeMetric.value] || null)
const metricStats = computed(() => metric.value?.stats || null)
const metricLabel = computed(() => {
  const option = metricOptions.find((item) => item.key === activeMetric.value)
  return option ? option.label : ''
})
const metricIsPercent = computed(() => activeMetric.value === 'dividend_yield')

function fmtMetric(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  const text = Number(value).toFixed(digits)
  return metricIsPercent.value ? text + '%' : text + ' 倍'
}

const valuationSeries = computed(() => {
  const current = metric.value
  if (!current) return []
  return [
    {
      type: 'area',
      name: current.label || metricLabel.value,
      color: 'var(--blue)',
      axis: 'left',
      data: current.points,
      format: (value) => fmtMetric(value),
    },
  ]
})

const valuationRefLines = computed(() => {
  const stats = metricStats.value
  if (!stats) return []
  return [
    { label: '均值', value: stats.mean, color: 'var(--accent)', axis: 'left' },
    { label: '高估', value: stats.high, color: 'var(--up)', axis: 'left' },
    { label: '低估', value: stats.low, color: 'var(--down)', axis: 'left' },
  ]
})

const valuationCards = computed(() => {
  const stats = metricStats.value
  if (!stats) return []
  return [
    { label: '当前 ' + metricLabel.value, value: fmtMetric(stats.current), sub: meta.value?.price_date || '' },
    { label: '历史均值', value: fmtMetric(stats.mean), sub: stats.samples + ' 个周度样本' },
    { label: '下轨', value: fmtMetric(stats.low), sub: '历史区间下沿参考' },
    { label: '上轨', value: fmtMetric(stats.high), sub: '历史区间上沿参考' },
    { label: '历史分位', value: Number(stats.percentile).toFixed(0) + '%', sub: '历史周度值 ≤ 当前的占比' },
  ]
})

const valuationAxisFormat = (value) => {
  const number = Number(value)
  return metricIsPercent.value ? number.toFixed(2) + '%' : number.toFixed(2)
}
</script>

<template>
  <div class="fundamentals-panel">
    <template v-if="loading && !data">
      <div class="fundamentals-hero">
        <div class="fundamentals-hero-stats">
          <div v-for="index in 4" :key="index" class="skeleton" style="height: 104px"></div>
        </div>
        <div class="skeleton" style="height: 220px"></div>
      </div>
      <div class="skeleton" style="height: 320px; margin-top: 13px"></div>
    </template>

    <template v-else-if="error">
      <div class="banner error">
        <span>{{ error }}</span>
        <button class="btn btn-sm" @click="load">重试</button>
      </div>
    </template>

    <template v-else-if="data">
      <div class="fundamentals-meta">
        <span v-if="meta">
          报告期 {{ reportLabel }}
          <template v-if="meta.notice_date"> · 公告 {{ meta.notice_date }}</template>
          <template v-if="sourceText"> · 数据源 {{ sourceText }}</template>
        </span>
      </div>

      <div class="fundamentals-hero">
        <div class="fundamentals-hero-stats">
          <div v-for="card in heroCards" :key="card.label" class="f-card f-card-main">
            <span class="f-card-label">{{ card.label }}</span>
            <strong class="f-card-value">
              {{ card.value }}<span v-if="card.unit" class="f-card-unit">{{ card.unit }}</span>
            </strong>
            <span class="f-card-sub">{{ card.sub }}</span>
          </div>
        </div>

        <section class="growth-card">
          <div class="fund-section-head">
            <div>
              <h3 class="fund-section-title">近五年公司年均增速</h3>
              <p class="fund-section-sub">近五年复合增速 CAGR，净资产口径为归母净资产</p>
            </div>
          </div>
          <div class="growth-bars">
            <div v-for="item in growthItems" :key="item.key" class="growth-item">
              <div class="growth-track">
                <span class="growth-value" :class="item.tone" :style="item.labelStyle">{{ item.text }}</span>
                <i class="growth-bar" :style="item.barStyle"></i>
                <span class="growth-zero" :style="item.zeroStyle"></span>
              </div>
              <span class="growth-name">{{ item.label }}</span>
            </div>
          </div>
        </section>
      </div>

      <div class="fundamentals-metrics">
        <div v-for="card in metricCards" :key="card.label" class="f-card f-card-mini">
          <span class="f-card-label">{{ card.label }}</span>
          <strong class="f-card-value" :class="card.tone">{{ card.value }}</strong>
          <span class="f-card-sub">{{ card.sub }}</span>
        </div>
      </div>

      <nav class="sub-tabs" role="tablist" aria-label="基本面分析">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          type="button"
          role="tab"
          :aria-selected="activeTab === tab.key"
          :class="{ active: activeTab === tab.key }"
          @click="activeTab = tab.key"
        >
          {{ tab.label }}
        </button>
      </nav>

      <section v-if="activeTab === 'revenue'" class="fund-section panel">
        <div class="fund-section-head">
          <div>
            <h3 class="fund-section-title">业绩趋势 · TTM 营收与市值</h3>
            <p class="fund-section-sub">
              {{ revenueRange }} · 柱=TTM 总营收（左轴，亿元）· 折线=每周总市值（右轴，亿元）
            </p>
          </div>
        </div>
        <SvgChart
          :series="revenueSeries"
          :left-format="fmtAxisAmount"
          :right-format="fmtAxisAmount"
          left-label="总营收（亿元）"
          right-label="市值（亿元）"
          :height="310"
          empty-text="暂无业绩数据"
        />
      </section>

      <section v-else-if="activeTab === 'profit'" class="fund-section panel">
        <div class="fund-section-head">
          <div>
            <h3 class="fund-section-title">利润趋势 · TTM 净利润与利润率</h3>
            <p class="fund-section-sub">
              柱=归母净利润 TTM（左轴，亿元）· 折线=净利率/毛利率（右轴，%）
            </p>
          </div>
        </div>
        <SvgChart
          :series="profitSeries"
          :left-format="fmtAxisAmount"
          :right-format="(value) => Number(value).toFixed(0) + '%'"
          left-label="净利润（亿元）"
          right-label="利润率（%）"
          :right-min="0"
          :right-max="100"
          :height="310"
          empty-text="暂无利润数据"
        />
      </section>

      <section v-else-if="activeTab === 'dividend'" class="fund-section panel">
        <div class="fund-section-head">
          <div>
            <h3 class="fund-section-title">年度公司分红与分红率</h3>
            <p class="fund-section-sub">
              最近 8 年 · 柱=公司分红（左轴，亿元）· 折线=分红率（右轴，本年分红 ÷ 去年净利）
            </p>
          </div>
        </div>
        <SvgChart
          :series="dividendSeries"
          :left-format="fmtAxisAmount"
          :right-format="(value) => Number(value).toFixed(0) + '%'"
          left-label="公司分红（亿元）"
          right-label="分红率（%）"
          :right-min="0"
          :right-max="120"
          :height="310"
          empty-text="暂无分红数据"
        />
        <div class="chart-note">
          <span v-if="interimYears.length">
            {{ interimYears.join('、') }} 年每年 2 次派息（含中期分红），红色柱表示含中期分红。
          </span>
          <span v-else>每年 1 次派息。分红率 = 本年分红 ÷ 去年净利润。</span>
        </div>
      </section>

      <section v-else-if="activeTab === 'balance'" class="fund-section panel">
        <div class="fund-section-head">
          <div>
            <h3 class="fund-section-title">资产结构</h3>
            <p class="fund-section-sub">
              {{ balance?.report_date || '—' }} 期末 · 合并同类项 · 蓝色资产 / 红色负债 · 单位：亿元 · 悬停看明细
            </p>
          </div>
          <span v-if="balance" class="panel-sub">来源 {{ sourceLabel[balance.source] || balance.source }}</span>
        </div>
        <template v-if="balance">
          <div class="balance-totals">
            <span class="balance-total asset">资产类 · 合计 {{ fmtYiFromRaw(balance.total_assets) }}</span>
            <span class="balance-total liability">负债类 · 合计 {{ fmtYiFromRaw(balance.total_liabilities) }}</span>
          </div>
          <div class="balance-groups">
            <div class="balance-group asset-group">
              <div
                v-for="item in balance.assets"
                :key="item.label"
                class="balance-item"
                :title="item.label + '：' + fmtYiFromRaw(item.value) + '（占资产 ' + balanceShare(item) + '）'"
              >
                <div class="balance-bar-area">
                  <span class="balance-value">{{ fmtYiFromRaw(item.value) }}</span>
                  <i class="balance-bar asset" :style="{ height: balanceHeight(item) + 'px' }"></i>
                </div>
                <span class="balance-label">{{ item.label }}</span>
              </div>
            </div>
            <div class="balance-divider"></div>
            <div class="balance-group liability-group">
              <div
                v-for="item in balance.liabilities"
                :key="item.label"
                class="balance-item"
                :title="item.label + '：' + fmtYiFromRaw(item.value) + '（占负债 ' + balanceShare(item) + '）'"
              >
                <div class="balance-bar-area">
                  <span class="balance-value">{{ fmtYiFromRaw(item.value) }}</span>
                  <i class="balance-bar liability" :style="{ height: balanceHeight(item) + 'px' }"></i>
                </div>
                <span class="balance-label">{{ item.label }}</span>
              </div>
            </div>
          </div>
        </template>
        <div v-else class="chart-empty" style="height: 240px">暂无资产负债表数据</div>
      </section>

      <section v-else-if="activeTab === 'valuation'" class="fund-section panel">
        <div class="fund-section-head">
          <div>
            <h3 class="fund-section-title">公司估值趋势</h3>
            <p class="fund-section-sub">
              周频 · 8年窗口 · 黄线为历史均值，红色虚线为上轨，绿色虚线为下轨（历史统计刻度，不是涨跌预测）
            </p>
          </div>
          <div class="metric-tabs">
            <button
              v-for="option in metricOptions"
              :key="option.key"
              type="button"
              :class="{ active: activeMetric === option.key }"
              @click="activeMetric = option.key"
            >
              {{ option.label }}
            </button>
          </div>
        </div>

        <div class="valuation-cards">
          <div v-for="card in valuationCards" :key="card.label" class="f-card">
            <span class="f-card-label">{{ card.label }}</span>
            <strong class="f-card-value">{{ card.value }}</strong>
            <span class="f-card-sub">{{ card.sub }}</span>
          </div>
        </div>

        <SvgChart
          :series="valuationSeries"
          :ref-lines="valuationRefLines"
          :left-format="valuationAxisFormat"
          :height="330"
          :empty-text="metricLabel + ' 暂无可用数据'"
        />
        <div class="chart-note">
          <span v-if="metricStats">
            观测点数 {{ metricStats.samples }} 个 · 最新 {{ metricLabel }} {{ fmtMetric(metricStats.current) }}
            · 历史均值 {{ fmtMetric(metricStats.mean) }} · 标准差 σ {{ metricIsPercent ? Number(metricStats.std).toFixed(2) + '%' : Number(metricStats.std).toFixed(2) }}
            · 历史区间 {{ fmtMetric(metricStats.min) }} ~ {{ fmtMetric(metricStats.max) }}
            · 当前分位 {{ Number(metricStats.percentile).toFixed(1) }}%
          </span>
          <span v-else>切换指标查看历史估值区间。</span>
        </div>
      </section>
    </template>
  </div>
</template>
