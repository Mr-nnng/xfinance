<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  AreaSeries,
  CrosshairMode,
  LineSeries,
  LineStyle,
  createChart,
} from 'lightweight-charts'
import { fmtPrice, formatChartDate, formatChartTick } from '../utils'
import { chartColors, useTheme } from '../composables/useTheme'

const { theme } = useTheme()

const props = defineProps({
  series: { type: Array, default: () => [] },
  height: { type: Number, default: 260 },
  formatter: { type: Function, default: null },
})

const container = ref(null)
let chart = null

const latest = computed(() =>
  props.series.map((item) => ({
    name: item.name,
    color: item.color,
    value: item.data.at(-1)?.value,
  })),
)

function format(value) {
  return props.formatter ? props.formatter(value) : fmtPrice(value)
}

function build() {
  destroy()
  if (!container.value || !props.series.length) return
  const colors = chartColors()
  chart = createChart(container.value, {
    autoSize: true,
    layout: {
      background: { type: 'solid', color: 'transparent' },
      textColor: colors.text,
      fontFamily: "'JetBrains Mono', 'SFMono-Regular', ui-monospace, monospace",
      fontSize: 11,
      attributionLogo: false,
    },
    grid: {
      vertLines: { color: colors.gridVert },
      horzLines: { color: colors.gridHorz },
    },
    crosshair: {
      mode: CrosshairMode.Normal,
      vertLine: { color: colors.crosshair, width: 1, style: LineStyle.Dashed, labelBackgroundColor: colors.labelBg },
      horzLine: { color: colors.crosshairSoft, width: 1, style: LineStyle.Dashed, labelBackgroundColor: colors.labelBg },
    },
    rightPriceScale: { borderVisible: false, entireTextOnly: true },
    timeScale: {
      borderVisible: false,
      rightOffset: 2,
      barSpacing: 6,
      minBarSpacing: 2,
      tickMarkFormatter: formatChartTick,
    },
    localization: {
      locale: 'zh-CN',
      priceFormatter: format,
      timeFormatter: formatChartDate,
    },
  })

  for (const item of props.series) {
    if (item.area) {
      const series = chart.addSeries(AreaSeries, {
        lineColor: item.color,
        lineWidth: 2,
        topColor: `${item.color}33`,
        bottomColor: `${item.color}00`,
        priceLineVisible: false,
        lastValueVisible: false,
        priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
      })
      series.setData(item.data)
    } else {
      const series = chart.addSeries(LineSeries, {
        color: item.color,
        lineWidth: 1.5,
        lineStyle: item.dashed ? LineStyle.Dashed : LineStyle.Solid,
        priceLineVisible: false,
        lastValueVisible: false,
        priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
      })
      series.setData(item.data)
    }
  }
  chart.timeScale().fitContent()
}

function destroy() {
  if (chart) {
    chart.remove()
    chart = null
  }
}

onMounted(async () => {
  await nextTick()
  build()
})

onBeforeUnmount(destroy)

watch(
  () => [props.series, props.height, theme.value],
  async () => {
    await nextTick()
    build()
  },
  { deep: true },
)
</script>

<template>
  <div class="line-chart">
    <div class="chart-legend" style="padding: 0 0 8px">
      <span v-for="item in latest" :key="item.name" class="legend-ohlc" style="margin-right: 14px">
        <span class="badge-dot" :style="{ background: item.color }"></span>
        <span>{{ item.name }} <b>{{ format(item.value) }}</b></span>
      </span>
    </div>
    <div ref="container" :style="{ height: `${height}px` }" class="chart-host"></div>
  </div>
</template>
