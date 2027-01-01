<script setup>
import { computed, onBeforeUnmount, onMounted, ref, useId } from 'vue'

const props = defineProps({
  series: { type: Array, default: () => [] },
  refLines: { type: Array, default: () => [] },
  height: { type: Number, default: 280 },
  leftFormat: { type: Function, default: (value) => Number(value).toFixed(2) },
  rightFormat: { type: Function, default: (value) => Number(value).toFixed(2) },
  leftLabel: { type: String, default: '' },
  rightLabel: { type: String, default: '' },
  leftMin: { type: Number, default: null },
  leftMax: { type: Number, default: null },
  rightMin: { type: Number, default: null },
  rightMax: { type: Number, default: null },
  emptyText: { type: String, default: '暂无数据' },
  legend: { type: Boolean, default: true },
})

const uid = useId().replace(/[^a-zA-Z0-9_-]/g, '')
const host = ref(null)
const width = ref(720)
const hover = ref(null)
let observer = null

onMounted(() => {
  if (!host.value) return
  width.value = Math.max(320, host.value.clientWidth || 720)
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver((entries) => {
      const next = entries[0]?.contentRect?.width
      if (next) width.value = Math.max(320, next)
    })
    observer.observe(host.value)
  }
})

onBeforeUnmount(() => observer?.disconnect())

function toTime(value) {
  if (typeof value === 'number') return value
  const text = String(value || '')
  const match = /^(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?/.exec(text)
  if (!match) {
    const parsed = Date.parse(text)
    return Number.isNaN(parsed) ? null : parsed
  }
  const year = Number(match[1])
  const month = match[2] ? Number(match[2]) - 1 : 0
  const day = match[3] ? Number(match[3]) : 1
  return Date.UTC(year, month, day)
}

function formatDay(timestamp) {
  const date = new Date(timestamp)
  const month = String(date.getUTCMonth() + 1).padStart(2, '0')
  const day = String(date.getUTCDate()).padStart(2, '0')
  return date.getUTCFullYear() + '-' + month + '-' + day
}

function niceStep(span, count) {
  const rough = span / Math.max(count, 1)
  const power = Math.pow(10, Math.floor(Math.log10(rough || 1)))
  const fraction = rough / power
  let nice
  if (fraction <= 1) nice = 1
  else if (fraction <= 2) nice = 2
  else if (fraction <= 2.5) nice = 2.5
  else if (fraction <= 5) nice = 5
  else nice = 10
  return nice * power
}

const normalized = computed(() =>
  props.series.map((item) => {
    const points = (item.data || [])
      .map((point) => {
        const t = toTime(point?.time)
        const value = Number(point?.value)
        if (t === null || !Number.isFinite(value)) return null
        return { ...point, t, value }
      })
      .filter(Boolean)
      .sort((left, right) => left.t - right.t)
    return { ...item, axis: item.axis === 'right' ? 'right' : 'left', points }
  }),
)

const hasData = computed(() => normalized.value.some((item) => item.points.length))

const axisFormat = (axis) => (axis === 'right' ? props.rightFormat : props.leftFormat)

const legendItems = computed(() =>
  normalized.value.map((item) => {
    const latest = item.points.at(-1)
    const format = item.format || axisFormat(item.axis)
    return {
      name: item.name,
      color: item.color,
      type: item.type || 'line',
      value: latest ? format(latest.value) : '—',
    }
  }),
)

const domain = computed(() => {
  const times = normalized.value.flatMap((item) => item.points.map((point) => point.t))
  if (!times.length) return null
  let min = Math.min(...times)
  let max = Math.max(...times)
  const rawMin = min
  const rawMax = max
  if (min === max) {
    min -= 30 * 86400000
    max += 30 * 86400000
  }
  const span = max - min
  const pad = span * 0.025
  return { min: min - pad, max: max + pad, rawMin, rawMax }
})

const hasRightAxis = computed(() => {
  const seriesOnRight = normalized.value.some(
    (item) => item.axis === 'right' && item.points.length,
  )
  const lineOnRight = props.refLines.some(
    (line) => (line.axis || 'left') === 'right' && Number.isFinite(Number(line.value)),
  )
  return seriesOnRight || lineOnRight
})

const hasLeftAxis = computed(() => {
  const seriesOnLeft = normalized.value.some(
    (item) => item.axis === 'left' && item.points.length,
  )
  const lineOnLeft = props.refLines.some(
    (line) => (line.axis || 'left') === 'left' && Number.isFinite(Number(line.value)),
  )
  return seriesOnLeft || lineOnLeft
})

const geom = computed(() => {
  if (!domain.value || !hasData.value) return null
  const margin = {
    top: 34,
    bottom: 30,
    left: hasLeftAxis.value ? 62 : 16,
    right: hasRightAxis.value ? 62 : 18,
  }
  const plotW = Math.max(20, width.value - margin.left - margin.right)
  const plotH = Math.max(20, props.height - margin.top - margin.bottom)
  const x = (t) =>
    margin.left + ((t - domain.value.min) / (domain.value.max - domain.value.min)) * plotW
  const xInv = (px) =>
    domain.value.min + ((px - margin.left) / plotW) * (domain.value.max - domain.value.min)

  function buildAxis(axis) {
    const values = []
    let hasBars = false
    for (const item of normalized.value) {
      if (item.axis !== axis) continue
      if (item.type === 'bar' && item.points.length) hasBars = true
      for (const point of item.points) values.push(point.value)
    }
    for (const line of props.refLines) {
      if ((line.axis || 'left') !== axis) continue
      const value = Number(line.value)
      if (Number.isFinite(value)) values.push(value)
    }
    if (!values.length) return null
    let low = Math.min(...values)
    let high = Math.max(...values)
    let nonNegative = false
    if (hasBars) {
      low = Math.min(low, 0)
      high = Math.max(high, 0)
      nonNegative = Math.min(...values) >= 0
    }
    const explicitMin = axis === 'left' ? props.leftMin : props.rightMin
    const explicitMax = axis === 'left' ? props.leftMax : props.rightMax
    if (explicitMin !== null && Number.isFinite(Number(explicitMin))) {
      low = Math.min(low, Number(explicitMin))
      nonNegative = false
    }
    if (explicitMax !== null && Number.isFinite(Number(explicitMax))) {
      high = Math.max(high, Number(explicitMax))
    }
    if (low === high) {
      const delta = Math.abs(low) * 0.1 || 1
      low -= delta
      high += delta
    }
    const padding = (high - low) * 0.08
    if (explicitMin === null) {
      if (nonNegative) low = 0
      else low -= padding
    }
    if (explicitMax === null) high += padding
    const step = niceStep(high - low, 4)
    const floor = explicitMin !== null ? low : nonNegative ? 0 : Math.floor(low / step) * step
    const ceil = explicitMax !== null ? high : Math.ceil(high / step) * step
    const ticks = []
    for (let value = floor; value <= ceil + step * 1e-9; value += step) {
      ticks.push(Number(value.toPrecision(12)))
    }
    const y = (value) =>
      margin.top + plotH - ((value - floor) / (ceil - floor)) * plotH
    return {
      low: floor,
      high: ceil,
      ticks,
      y,
      format: axisFormat(axis),
      label: axis === 'left' ? props.leftLabel : props.rightLabel,
    }
  }

  const left = buildAxis('left')
  const right = buildAxis('right')

  const xTicks = []
  const startYear = new Date(domain.value.min).getUTCFullYear()
  const endYear = new Date(domain.value.max).getUTCFullYear()
  const years = endYear - startYear
  const maxTicks = Math.max(2, Math.floor(plotW / 58))
  if (years >= 1) {
    const step = Math.max(1, Math.ceil(years / maxTicks))
    for (let year = Math.ceil(startYear / step) * step; year <= endYear; year += step) {
      const t = Date.UTC(year, 0, 1)
      if (t >= domain.value.min && t <= domain.value.rawMax) {
        xTicks.push({ t, label: String(year), x: x(t) })
      }
    }
  }
  if (!xTicks.length) {
    for (let index = 1; index <= 5; index += 1) {
      const t = domain.value.min + ((domain.value.max - domain.value.min) * index) / 6
      xTicks.push({
        t,
        label: formatDay(t).slice(0, 7),
        x: x(t),
      })
    }
  }

  const barSeriesList = normalized.value.filter(
    (item) => item.type === 'bar' && item.points.length,
  )
  const barTimes = [
    ...new Set(barSeriesList.flatMap((item) => item.points.map((point) => point.t))),
  ].sort((a, b) => a - b)
  let minGap = Infinity
  for (let index = 1; index < barTimes.length; index += 1) {
    minGap = Math.min(minGap, barTimes[index] - barTimes[index - 1])
  }
  if (!Number.isFinite(minGap)) minGap = 365 * 86400000 * 0.08
  const fullSlot = Math.max(
    3,
    Math.min(42, (minGap / (domain.value.max - domain.value.min)) * plotW * 0.68),
  )
  const slot = barSeriesList.length
    ? Math.max(2.5, fullSlot / barSeriesList.length)
    : 0

  const bars = []
  barSeriesList.forEach((item, seriesIndex) => {
    const axis = item.axis === 'right' ? right : left
    if (!axis) return
    const zeroY = axis.y(Math.min(Math.max(0, axis.low), axis.high))
    for (const point of item.points) {
      const valueY = axis.y(point.value)
      const top = Math.min(zeroY, valueY)
      const height = Math.max(0.6, Math.abs(zeroY - valueY))
      const center = x(point.t)
      const xPos = center - fullSlot / 2 + seriesIndex * slot + (slot - slot * 0.88) / 2
      bars.push({
        x: xPos,
        y: top,
        width: Math.max(1, slot * 0.88),
        height,
        color: point.color || item.color,
        seriesName: item.name,
        value: point.value,
        label: point.label,
        showLabel: Boolean(item.barLabels) && fullSlot >= 32,
        labelY: point.value >= 0 ? top - 5 : top + height + 11,
        labelText: (item.format || axis.format)(point.value),
        labelColor: point.labelColor || item.labelColor || null,
      })
    }
  })

  const lines = []
  normalized.value
    .filter((item) => item.type !== 'bar' && item.points.length)
    .forEach((item) => {
      const axis = item.axis === 'right' ? right : left
      if (!axis) return
      const coords = item.points.map((point) => ({
        x: x(point.t),
        y: axis.y(point.value),
        t: point.t,
        value: point.value,
      }))
      const path = coords
        .map((point, index) => (index === 0 ? 'M' : 'L') + point.x.toFixed(2) + ' ' + point.y.toFixed(2))
        .join(' ')
      let areaPath = ''
      if (item.type === 'area') {
        const bottom = margin.top + plotH
        areaPath =
          path +
          ' L ' +
          coords[coords.length - 1].x.toFixed(2) +
          ' ' +
          bottom.toFixed(2) +
          ' L ' +
          coords[0].x.toFixed(2) +
          ' ' +
          bottom.toFixed(2) +
          ' Z'
      }
      lines.push({
        name: item.name,
        color: item.color,
        dashed: Boolean(item.dashed),
        lineWidth: item.width || 1.8,
        path,
        areaPath,
        coords,
        axisKey: item.axis,
      })
    })

  const refLines = props.refLines
    .map((line) => {
      const axis = (line.axis || 'left') === 'right' ? right : left
      const value = Number(line.value)
      if (!axis || !Number.isFinite(value)) return null
      return {
        label: line.label || '',
        value,
        color: line.color || 'var(--accent)',
        y: axis.y(value),
        text:
          (line.label ? line.label + ' ' : '') + axis.format(value),
      }
    })
    .filter(Boolean)

  return {
    margin,
    plotW,
    plotH,
    x,
    xInv,
    left,
    right,
    xTicks,
    bars,
    lines,
    refLines,
    slot,
  }
})

function nearestPoint(points, t) {
  if (!points.length) return null
  let low = 0
  let high = points.length - 1
  while (low < high) {
    const mid = Math.floor((low + high) / 2)
    if (points[mid].t < t) low = mid + 1
    else high = mid
  }
  const right = points[low]
  const left = points[Math.max(0, low - 1)]
  return Math.abs(left.t - t) <= Math.abs(right.t - t) ? left : right
}

function onMove(event) {
  if (!geom.value) return
  const rect = event.currentTarget.getBoundingClientRect()
  const px = event.clientX - rect.left
  const t = geom.value.xInv(px)
  const all = normalized.value.flatMap((item) =>
    item.points.map((point) => ({ ...point, series: item })),
  )
  if (!all.length) return
  const primary = nearestPoint(all, t)
  const anchor = geom.value.x(primary.t)
  const rows = normalized.value
    .map((item) => {
      if (!item.points.length) return null
      const point = nearestPoint(item.points, primary.t)
      const format = item.format || axisFormat(item.axis)
      return {
        name: item.name,
        color: item.color,
        type: item.type || 'line',
        valueText: format(point.value),
        y: geom.value[item.axis === 'right' ? 'right' : 'left']?.y(point.value),
      }
    })
    .filter(Boolean)
  const timeLabel = primary.label
    ? String(primary.label)
    : formatDay(primary.t)
  hover.value = {
    x: anchor,
    px,
    timeLabel,
    rows,
    left: anchor > width.value * 0.62 ? Math.max(8, anchor - 188) : Math.min(width.value - 180, anchor + 14),
  }
}

function onLeave() {
  hover.value = null
}

const hoverGuide = computed(() => {
  if (!hover.value || !geom.value) return null
  return {
    x: hover.value.x,
    top: geom.value.margin.top,
    bottom: geom.value.margin.top + geom.value.plotH,
  }
})

const clipId = 'clip-' + uid
</script>

<template>
  <div ref="host" class="svg-chart">
    <div v-if="legend && hasData" class="svg-legend">
      <span v-for="item in legendItems" :key="item.name" class="svg-legend-item">
        <i
          :class="item.type === 'bar' ? 'bar' : 'line'"
          :style="{ background: item.color, borderColor: item.color }"
        ></i>
        <span>{{ item.name }}</span>
        <b>{{ item.value }}</b>
      </span>
    </div>
    <div
      v-if="geom"
      class="svg-plot"
      @pointermove="onMove"
      @pointerleave="onLeave"
    >
      <svg
        :viewBox="'0 0 ' + width + ' ' + props.height"
        :style="{ height: props.height + 'px' }"
        role="img"
      >
        <defs>
          <clipPath :id="clipId">
            <rect
              :x="geom.margin.left"
              :y="geom.margin.top"
              :width="geom.plotW"
              :height="geom.plotH"
            />
          </clipPath>
        </defs>

        <g class="grid">
          <template v-if="geom.left">
            <template v-for="tick in geom.left.ticks" :key="'lg' + tick">
              <line
                :x1="geom.margin.left"
                :x2="geom.margin.left + geom.plotW"
                :y1="geom.left.y(tick)"
                :y2="geom.left.y(tick)"
                class="grid-line"
              />
              <text
                :x="geom.margin.left - 8"
                :y="geom.left.y(tick) + 3.5"
                text-anchor="end"
                class="axis-label"
              >
                {{ geom.left.format(tick) }}
              </text>
            </template>
            <text
              v-if="geom.left.label"
              :x="geom.margin.left - 8"
              :y="geom.margin.top - 15"
              text-anchor="end"
              class="axis-title"
            >
              {{ geom.left.label }}
            </text>
          </template>
          <template v-if="geom.right">
            <template v-for="tick in geom.right.ticks" :key="'rg' + tick">
              <text
                :x="geom.margin.left + geom.plotW + 8"
                :y="geom.right.y(tick) + 3.5"
                text-anchor="start"
                class="axis-label"
              >
                {{ geom.right.format(tick) }}
              </text>
            </template>
            <text
              v-if="geom.right.label"
              :x="geom.margin.left + geom.plotW + 8"
              :y="geom.margin.top - 15"
              text-anchor="start"
              class="axis-title"
            >
              {{ geom.right.label }}
            </text>
          </template>
        </g>

        <g clip-path="url(#clipId)">
          <template v-for="(line, index) in geom.lines" :key="'area' + index">
            <path
              v-if="line.areaPath"
              :d="line.areaPath"
              :fill="line.color"
              fill-opacity="0.11"
            />
          </template>
          <template v-for="(bar, index) in geom.bars" :key="'bar' + index">
            <rect
              :x="bar.x"
              :y="bar.y"
              :width="bar.width"
              :height="bar.height"
              :fill="bar.color"
              fill-opacity="0.86"
              rx="1.8"
            />
          </template>
          <template v-for="(line, index) in geom.lines" :key="'line' + index">
            <path
              :d="line.path"
              fill="none"
              :stroke="line.color"
              :stroke-width="line.lineWidth"
              :stroke-dasharray="line.dashed ? '5 4' : undefined"
              stroke-linejoin="round"
              stroke-linecap="round"
            />
          </template>
          <template v-for="(line, index) in geom.refLines" :key="'ref' + index">
            <line
              :x1="geom.margin.left"
              :x2="geom.margin.left + geom.plotW"
              :y1="line.y"
              :y2="line.y"
              :stroke="line.color"
              stroke-width="1.2"
              stroke-dasharray="5 4"
            />
          </template>
          <template v-if="hoverGuide">
            <line
              :x1="hoverGuide.x"
              :x2="hoverGuide.x"
              :y1="hoverGuide.top"
              :y2="hoverGuide.bottom"
              class="hover-guide"
            />
            <template v-for="(row, index) in hover.rows" :key="'dot' + index">
              <circle
                v-if="row.type !== 'bar' && row.y !== undefined"
                :cx="hover.x"
                :cy="row.y"
                r="3.2"
                :fill="row.color"
                stroke="var(--panel)"
                stroke-width="1.5"
              />
            </template>
          </template>
        </g>

        <g class="ref-labels">
          <template v-for="(line, index) in geom.refLines" :key="'refl' + index">
            <text
              :x="geom.margin.left + geom.plotW - 4"
              :y="line.y - 5"
              text-anchor="end"
              :fill="line.color"
              class="ref-label"
            >
              {{ line.text }}
            </text>
          </template>
        </g>

        <g class="bars-labels">
          <template v-for="(bar, index) in geom.bars" :key="'barl' + index">
            <text
              v-if="bar.showLabel"
              :x="bar.x + bar.width / 2"
              :y="bar.labelY"
              text-anchor="middle"
              :fill="bar.labelColor || 'var(--muted)'"
              class="bar-label"
            >
              {{ bar.labelText }}
            </text>
          </template>
        </g>

        <g class="x-axis">
          <template v-for="tick in geom.xTicks" :key="'xt' + tick.t">
            <line
              :x1="tick.x"
              :x2="tick.x"
              :y1="geom.margin.top + geom.plotH"
              :y2="geom.margin.top + geom.plotH + 4"
              class="axis-tick"
            />
            <text
              :x="tick.x"
              :y="geom.margin.top + geom.plotH + 18"
              text-anchor="middle"
              class="axis-label"
            >
              {{ tick.label }}
            </text>
          </template>
        </g>
      </svg>

      <div
        v-if="hover"
        class="svg-tooltip"
        :style="{ left: hover.left + 'px', top: '6px' }"
      >
        <div class="svg-tooltip-head">{{ hover.timeLabel }}</div>
        <div v-for="row in hover.rows" :key="row.name" class="svg-tooltip-row">
          <span class="svg-tooltip-key">
            <i :style="{ background: row.color }"></i>{{ row.name }}
          </span>
          <b>{{ row.valueText }}</b>
        </div>
      </div>
    </div>
    <div v-else class="svg-empty" :style="{ height: props.height + 'px' }">
      {{ props.emptyText }}
    </div>
  </div>
</template>

<style scoped>
.svg-chart {
  width: 100%;
  min-width: 0;
}

.svg-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 16px;
  padding: 0 2px 8px;
  color: var(--muted);
  font-size: 11px;
  font-family: var(--font-mono);
}

.svg-legend-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
}

.svg-legend-item i {
  display: inline-block;
  width: 10px;
  height: 3px;
  border-radius: 2px;
}

.svg-legend-item i.bar {
  width: 8px;
  height: 8px;
  border-radius: 2px;
}

.svg-legend-item b {
  color: var(--text);
  font-weight: 500;
}

.svg-plot {
  position: relative;
  width: 100%;
  cursor: crosshair;
}

.svg-plot svg {
  display: block;
  width: 100%;
  overflow: visible;
}

.grid-line {
  stroke: var(--border);
  stroke-opacity: 0.65;
  stroke-width: 1;
}

.axis-label,
.axis-title {
  fill: var(--faint);
  font-family: var(--font-mono);
  font-size: 10.5px;
}

.axis-title {
  fill: var(--muted);
  font-family: var(--font-sans);
  font-size: 10.5px;
}

.axis-tick {
  stroke: var(--border-strong);
  stroke-width: 1;
}

.ref-label {
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 500;
}

.bar-label {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 500;
}

.hover-guide {
  stroke: var(--border-strong);
  stroke-width: 1;
  stroke-dasharray: 3 3;
}

.svg-tooltip {
  position: absolute;
  z-index: 5;
  min-width: 164px;
  padding: 8px 10px;
  border: 1px solid var(--tooltip-border);
  border-radius: 8px;
  background: var(--tooltip-bg);
  box-shadow: var(--shadow);
  pointer-events: none;
  font-size: 11px;
  font-family: var(--font-mono);
}

.svg-tooltip-head {
  margin-bottom: 5px;
  color: var(--muted);
}

.svg-tooltip-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 2px 0;
  color: var(--muted);
}

.svg-tooltip-row b {
  color: var(--text);
  font-weight: 500;
}

.svg-tooltip-key {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.svg-tooltip-key i {
  width: 7px;
  height: 7px;
  border-radius: 2px;
  display: inline-block;
}

.svg-empty {
  display: grid;
  place-items: center;
  color: var(--faint);
  font-size: 12px;
}
</style>
