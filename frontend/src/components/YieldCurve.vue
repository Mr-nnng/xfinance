<script setup>
import { computed, useId } from 'vue'

const props = defineProps({
  points: { type: Array, default: () => [] },
})

const gradientId = `yield-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`
const width = 100
const height = 32
const padding = 3.5
const stroke = 'var(--text)'

const items = computed(() => {
  const points = props.points
    .map((point) => ({ tenor: point.tenor, value: Number(point.value) }))
    .filter((point) => Number.isFinite(point.value))
  if (points.length < 2) return []
  const values = points.map((point) => point.value)
  const min = Math.min(...values)
  const span = Math.max(...values) - min
  const count = points.length
  return points.map((point, index) => {
    const ratio = span === 0 ? 0.5 : (point.value - min) / span
    return {
      tenor: point.tenor,
      x: ((index + 0.5) / count) * width,
      y: height - padding - ratio * (height - padding * 2),
    }
  })
})

const linePath = computed(() => {
  const list = items.value
  if (!list.length) return ''
  return list
    .map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x.toFixed(2)} ${point.y.toFixed(2)}`)
    .join(' ')
})

const areaPath = computed(() => {
  const list = items.value
  if (!list.length) return ''
  const first = list[0]
  const last = list[list.length - 1]
  return `${linePath.value} L ${last.x.toFixed(2)} ${height} L ${first.x.toFixed(2)} ${height} Z`
})
</script>

<template>
  <template v-if="items.length">
    <div class="yield-plot">
      <svg class="spark" :viewBox="`0 0 ${width} ${height}`" preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <linearGradient :id="gradientId" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" :stop-color="stroke" stop-opacity="0.22" />
            <stop offset="100%" :stop-color="stroke" stop-opacity="0" />
          </linearGradient>
        </defs>
        <path :d="areaPath" :fill="`url(#${gradientId})`" />
        <path
          :d="linePath"
          fill="none"
          :stroke="stroke"
          stroke-width="2"
          stroke-linejoin="round"
          vector-effect="non-scaling-stroke"
        />
      </svg>
      <span
        v-for="point in items"
        :key="point.tenor"
        class="yield-dot"
        :style="{ left: `${point.x}%`, top: `${(point.y / height) * 100}%` }"
      ></span>
    </div>
    <div class="yield-axis">
      <span v-for="point in items" :key="point.tenor">{{ point.tenor }}</span>
    </div>
  </template>
</template>
