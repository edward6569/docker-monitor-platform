<template>
  <div class="metric-chart">
    <div class="head">
      <span class="title">{{ title }}</span>
      <span v-if="lastValue != null" class="value">{{ formatValue(lastValue) }}</span>
    </div>
    <div ref="el" :style="{ height: `${height}px` }" />
  </div>
</template>

<script setup>
// 单指标折线图（时间轴）：CPU、内存各用一张图，不做双 Y 轴。
// points: [[时间毫秒, 数值, 附加信息?], ...]，按时间升序；相邻两点间隔超过 gapMs 时断开连线，
// 表示这段时间没有数据（主机离线），而不是用直线把离线期间"连"过去造成误解。
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import * as echarts from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, DataZoomComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { formatTime } from '@/utils/format'

echarts.use([LineChart, GridComponent, TooltipComponent, DataZoomComponent, CanvasRenderer])

const props = defineProps({
  title: { type: String, required: true },
  points: { type: Array, default: () => [] },
  color: { type: String, default: '#257de0' }, // 系列色：参考调色板第 1 槽蓝色
  yMax: { type: Number, default: 100 },
  unit: { type: String, default: '%' },
  height: { type: Number, default: 240 },
  gapMs: { type: Number, default: 20000 },
  xMin: { type: Number, default: null }, // 固定时间窗口（实时曲线用），为空时按数据自适应
  xMax: { type: Number, default: null },
  zoom: { type: Boolean, default: false }, // 历史曲线允许滚轮/拖动缩放
  extraLabel: { type: Function, default: null }, // 提示框里的附加说明，如内存的"已用 / 上限"
})

const el = ref()
const chart = shallowRef(null)
let ro = null

const formatValue = (v) => (v == null ? '-' : `${Number(v).toFixed(1)}${props.unit}`)
const lastValue = computed(() => {
  for (let i = props.points.length - 1; i >= 0; i--) if (props.points[i][1] != null) return props.points[i][1]
  return null
})

// 在间隔过大的两点之间插入空值，折线在此断开。
// 前后都断开的"孤立点"连不成线，不画标记就完全看不见（如 7 天视图里只有一个桶的数据段），单独画成小圆点
function withGaps(points) {
  const out = []
  const gapBefore = (i) => i === 0 || points[i][0] - points[i - 1][0] > props.gapMs
  const gapAfter = (i) => i === points.length - 1 || points[i + 1][0] - points[i][0] > props.gapMs
  for (let i = 0; i < points.length; i++) {
    if (i > 0 && gapBefore(i)) out.push([points[i - 1][0] + 1, null])
    out.push(points.length > 1 && gapBefore(i) && gapAfter(i) ? { value: points[i], symbol: 'circle', symbolSize: 6 } : points[i])
  }
  return out
}

function option() {
  return {
    animation: false,
    grid: { left: 44, right: 16, top: 12, bottom: props.zoom ? 56 : 28 },
    xAxis: {
      type: 'time',
      min: props.xMin ?? undefined,
      max: props.xMax ?? undefined,
      axisLine: { lineStyle: { color: '#c2c2c2' } },
      axisLabel: { color: '#666666', hideOverlap: true },
      splitLine: { show: false },
    },
    yAxis: {
      type: 'value',
      min: 0,
      max: props.yMax,
      axisLabel: { color: '#666666', formatter: (v) => `${v}${props.unit}` },
      splitLine: { lineStyle: { color: '#e7e7e7' } },
    },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'line', lineStyle: { color: '#c2c2c2' } },
      formatter: (params) => {
        const p = params.find((x) => x.value && x.value[1] != null)
        if (!p) return ''
        const extra = props.extraLabel ? props.extraLabel(p.value) : ''
        return `${formatTime(new Date(p.value[0]).toISOString())}<br/>${props.title}：<b>${formatValue(p.value[1])}</b>${extra ? `<br/>${extra}` : ''}`
      },
    },
    dataZoom: props.zoom ? [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 8 }] : [],
    series: [
      {
        type: 'line',
        name: props.title,
        data: withGaps(props.points),
        // 默认不画点标记（5 秒一个点太密），只有孤立点在数据项上单独开启
        showSymbol: true,
        symbol: 'none',
        connectNulls: false,
        lineStyle: { width: 2, color: props.color },
        itemStyle: { color: props.color },
        areaStyle: { color: props.color, opacity: 0.08 },
      },
    ],
  }
}

function render() {
  // dataZoom 存在时用合并模式，避免刷新数据时用户的缩放位置被重置
  chart.value?.setOption(option(), { notMerge: !props.zoom, lazyUpdate: true })
}

onMounted(() => {
  chart.value = echarts.init(el.value)
  render()
  ro = new ResizeObserver(() => chart.value?.resize())
  ro.observe(el.value)
})
onBeforeUnmount(() => {
  ro?.disconnect()
  chart.value?.dispose()
})
watch(() => [props.points, props.xMin, props.xMax], render)
</script>

<style scoped>
.metric-chart { background: #fff; }
.head { display: flex; justify-content: space-between; align-items: baseline; padding: 0 4px 4px; }
.title { font-size: 14px; color: #666; }
.value { font-size: 20px; font-weight: 600; color: #191919; font-variant-numeric: tabular-nums; }
</style>
