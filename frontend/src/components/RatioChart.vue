<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import {
  CrosshairMode,
  LineSeries,
  LineStyle,
  LineType,
  createChart,
} from 'lightweight-charts'
import { formatChartDate, formatChartTick } from '../utils'

const props = defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  unit: { type: String, default: '' },
  primaryLabel: { type: String, default: '' },
  primary: { type: Array, default: () => [] },
  benchmark: { type: Object, default: null },
  stats: { type: Object, default: null },
  step: { type: Boolean, default: false },
  percent: { type: Boolean, default: false },
  height: { type: Number, default: 200 },
  emptyText: { type: String, default: '暂无数据' },
  fromTime: { type: String, default: '' },
  toTime: { type: String, default: '' },
  times: { type: Array, default: () => [] },
})

const container = ref(null)
const seriesMap = {}
const visible = reactive({ benchmark: true, mean: false, low: false, high: false })
const hover = reactive({ primary: null, benchmark: null })
let chart = null

const COLORS = {
  primary: '#4b9cff',
  benchmark: '#20b979',
  mean: '#f2c94c',
  low: '#19b97a',
  high: '#f2555a',
}

const STAT_LABELS = { mean: '均值', low: '低估线', high: '高估线' }

function normalize(points) {
  return (points || [])
    .filter((point) => point && point.time && Number.isFinite(Number(point.value)))
    .map((point) => ({ time: point.time, value: Number(point.value) }))
    .sort((left, right) => left.time.localeCompare(right.time))
}

const primaryPoints = computed(() => normalize(props.primary))
const benchmarkPoints = computed(() => normalize(props.benchmark?.points))
const chartTimes = computed(() => {
  const explicit = (props.times || []).filter((time) => typeof time === 'string')
  if (explicit.length) return explicit
  return Array.from(
    new Set([
      ...primaryPoints.value.map((point) => point.time),
      ...benchmarkPoints.value.map((point) => point.time),
    ]),
  ).sort()
})

function lineDataWithGaps(points) {
  const values = new Map(points.map((point) => [point.time, point.value]))
  return chartTimes.value.map((time) =>
    values.has(time) ? { time, value: values.get(time) } : { time },
  )
}

function lastValue(points) {
  return points.length ? points[points.length - 1].value : null
}

function statValue(key) {
  if (!props.stats || !Number.isFinite(Number(props.stats[key]))) return null
  return Number(props.stats[key])
}

const legendItems = computed(() => {
  const items = [
    {
      key: 'primary',
      label: props.primaryLabel || props.title,
      color: COLORS.primary,
      active: true,
      value: hover.primary ?? lastValue(primaryPoints.value),
    },
  ]
  if (benchmarkPoints.value.length) {
    items.push({
      key: 'benchmark',
      label: props.benchmark?.name || '沪深300市盈率',
      color: COLORS.benchmark,
      active: visible.benchmark,
      value: hover.benchmark ?? lastValue(benchmarkPoints.value),
    })
  }
  if (props.stats) {
    for (const key of ['mean', 'low', 'high']) {
      if (statValue(key) === null) continue
      items.push({
        key,
        label: STAT_LABELS[key],
        color: COLORS[key],
        active: visible[key],
        value: statValue(key),
      })
    }
  }
  return items
})

function formatValue(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—'
  const number = Number(value)
  return props.percent ? `${number.toFixed(2)}%` : number.toFixed(2)
}

function formatAxis(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return ''
  return props.percent ? `${Number(value).toFixed(1)}%` : Number(value).toFixed(2)
}

function toggle(key) {
  visible[key] = !visible[key]
  const series = seriesMap[key]
  if (series) series.applyOptions({ visible: visible[key] })
}

function build() {
  destroy()
  if (!container.value || !primaryPoints.value.length) return
  chart = createChart(container.value, {
    autoSize: true,
    layout: {
      background: { type: 'solid', color: 'transparent' },
      textColor: '#8b9bb0',
      fontFamily: "'JetBrains Mono', 'SFMono-Regular', ui-monospace, monospace",
      fontSize: 11,
      attributionLogo: false,
    },
    grid: {
      vertLines: { color: 'rgba(255, 255, 255, 0.025)' },
      horzLines: { color: 'rgba(255, 255, 255, 0.045)' },
    },
    crosshair: {
      mode: CrosshairMode.Normal,
      vertLine: {
        color: 'rgba(240, 179, 91, 0.35)',
        width: 1,
        style: LineStyle.Dashed,
        labelBackgroundColor: '#1d2836',
      },
      horzLine: {
        color: 'rgba(240, 179, 91, 0.25)',
        width: 1,
        style: LineStyle.Dashed,
        labelBackgroundColor: '#1d2836',
      },
    },
    rightPriceScale: {
      borderVisible: false,
      entireTextOnly: true,
      minimumWidth: 68,
    },
    timeScale: {
      borderVisible: false,
      rightOffset: 2,
      barSpacing: 6,
      minBarSpacing: 2,
      tickMarkFormatter: formatChartTick,
    },
    localization: {
      locale: 'zh-CN',
      priceFormatter: formatAxis,
      timeFormatter: formatChartDate,
    },
  })

  const common = {
    priceLineVisible: false,
    lastValueVisible: false,
    priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
  }

  const primarySeries = chart.addSeries(LineSeries, {
    ...common,
    color: COLORS.primary,
    lineWidth: 2,
    lineType: props.step ? LineType.WithSteps : LineType.Simple,
    crosshairMarkerVisible: true,
    crosshairMarkerRadius: 3,
    crosshairMarkerBorderColor: '#0d131a',
    crosshairMarkerBackgroundColor: COLORS.primary,
  })
  primarySeries.setData(lineDataWithGaps(primaryPoints.value))
  seriesMap.primary = primarySeries

  if (benchmarkPoints.value.length) {
    const benchmarkSeries = chart.addSeries(LineSeries, {
      ...common,
      color: COLORS.benchmark,
      lineWidth: 1.5,
      visible: visible.benchmark,
      crosshairMarkerVisible: true,
      crosshairMarkerRadius: 3,
      crosshairMarkerBorderColor: '#0d131a',
      crosshairMarkerBackgroundColor: COLORS.benchmark,
    })
    benchmarkSeries.setData(lineDataWithGaps(benchmarkPoints.value))
    seriesMap.benchmark = benchmarkSeries
  }

  if (props.stats && chartTimes.value.length) {
    const times = chartTimes.value
    for (const key of ['mean', 'low', 'high']) {
      const value = statValue(key)
      if (value === null) continue
      const data = times.length > 1
        ? [
            { time: times[0], value },
            { time: times[times.length - 1], value },
          ]
        : [{ time: times[0], value }]
      const statSeries = chart.addSeries(LineSeries, {
        ...common,
        color: COLORS[key],
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        visible: visible[key],
        crosshairMarkerVisible: false,
      })
      statSeries.setData(data)
      seriesMap[key] = statSeries
    }
  }

  if (props.fromTime && props.toTime) {
    try {
      chart.timeScale().setVisibleRange({
        from: props.fromTime,
        to: props.toTime,
      })
    } catch {
      chart.timeScale().fitContent()
    }
  } else {
    chart.timeScale().fitContent()
  }
  chart.subscribeCrosshairMove((param) => {
    if (!param.point || !param.time) {
      hover.primary = null
      hover.benchmark = null
      return
    }
    const primaryData = param.seriesData.get(seriesMap.primary)
    const benchmarkData = seriesMap.benchmark
      ? param.seriesData.get(seriesMap.benchmark)
      : null
    hover.primary = primaryData?.value ?? null
    hover.benchmark = benchmarkData?.value ?? null
  })
}

function destroy() {
  if (chart) {
    chart.remove()
    chart = null
  }
  for (const key of Object.keys(seriesMap)) delete seriesMap[key]
  hover.primary = null
  hover.benchmark = null
}

onMounted(async () => {
  await nextTick()
  build()
})

onBeforeUnmount(destroy)

watch(
  () => [
    props.primary,
    props.benchmark,
    props.stats,
    props.step,
    props.percent,
    props.height,
    props.fromTime,
    props.toTime,
    props.times,
  ],
  async () => {
    await nextTick()
    build()
  },
  { deep: true },
)
</script>

<template>
  <section class="ratio-card">
    <div class="ratio-head">
      <div>
        <h3 class="ratio-title">{{ title }}</h3>
        <div v-if="subtitle" class="ratio-sub">{{ subtitle }}</div>
      </div>
      <span v-if="unit" class="ratio-unit">{{ unit }}</span>
    </div>
    <div class="ratio-legend">
      <button
        v-for="item in legendItems"
        :key="item.key"
        type="button"
        class="ratio-legend-item"
        :class="{ off: !item.active }"
        :title="item.active ? '点击隐藏' : '点击显示'"
        @click="item.key !== 'primary' && toggle(item.key)"
      >
        <span class="ratio-dot" :style="{ background: item.color }"></span>
        <span>{{ item.label }}</span>
        <b>{{ formatValue(item.value) }}</b>
      </button>
    </div>
    <div
      v-show="primaryPoints.length"
      ref="container"
      class="ratio-host"
      :style="{ height: `${height}px` }"
    ></div>
    <div v-if="!primaryPoints.length" class="ratio-empty" :style="{ height: `${height}px` }">
      {{ emptyText }}
    </div>
  </section>
</template>

<style scoped>
.ratio-card {
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.02), transparent 28%),
    var(--panel);
  padding: 14px 0 10px;
  overflow: hidden;
}

.ratio-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 0 16px;
}

.ratio-title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
}

.ratio-sub {
  margin-top: 2px;
  color: var(--faint);
  font-size: 11px;
}

.ratio-unit {
  color: var(--accent);
  font-family: var(--font-mono);
  font-size: 11px;
}

.ratio-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin: 10px 0 4px;
  padding: 0 16px;
}

.ratio-legend-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 0;
  border: 0;
  background: transparent;
  color: var(--muted);
  font-family: var(--font-mono);
  font-size: 11px;
  cursor: pointer;
}

.ratio-legend-item b {
  color: var(--text);
  font-weight: 500;
}

.ratio-legend-item:hover {
  color: var(--text);
}

.ratio-legend-item.off {
  opacity: 0.45;
}

.ratio-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  display: inline-block;
}

.ratio-host {
  width: 100%;
}

.ratio-empty {
  display: grid;
  place-items: center;
  color: var(--faint);
  font-size: 12px;
  padding: 0 16px;
}
</style>
