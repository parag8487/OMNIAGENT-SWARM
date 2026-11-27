<script setup>
import { computed } from 'vue'

const props = defineProps({ tasks: { type: Array, required: true } })

const COL_W = 210
const ROW_H = 96
const NODE_W = 168
const NODE_H = 58

// Column = dependency depth, so tasks that can run together share a column.
const layout = computed(() => {
  const byId = Object.fromEntries(props.tasks.map((t) => [t.id, t]))
  const depth = {}
  const depthOf = (id, seen = new Set()) => {
    if (depth[id] !== undefined) return depth[id]
    if (seen.has(id)) return 0
    seen.add(id)
    const deps = byId[id]?.depends_on ?? []
    depth[id] = deps.length ? 1 + Math.max(...deps.map((d) => depthOf(d, seen))) : 0
    return depth[id]
  }
  props.tasks.forEach((t) => depthOf(t.id))
  const cols = {}
  props.tasks.forEach((t) => (cols[depth[t.id]] ??= []).push(t))
  const maxRows = Math.max(1, ...Object.values(cols).map((c) => c.length))
  const height = maxRows * ROW_H
  const nodes = {}
  Object.entries(cols).forEach(([c, list]) => {
    const offset = (height - list.length * ROW_H) / 2
    list.forEach((t, i) => {
      nodes[t.id] = { ...t, x: Number(c) * COL_W + 8, y: offset + i * ROW_H + (ROW_H - NODE_H) / 2 }
    })
  })
  const edges = props.tasks.flatMap((t) =>
    (t.depends_on ?? []).filter((d) => nodes[d]).map((d) => ({ from: nodes[d], to: nodes[t.id], key: `${d}-${t.id}` })),
  )
  const width = Math.max(0, ...Object.keys(cols).map(Number)) * COL_W + NODE_W + 16
  return { nodes: Object.values(nodes), edges, width, height }
})

const path = (e) => {
  const x1 = e.from.x + NODE_W, y1 = e.from.y + NODE_H / 2
  const x2 = e.to.x, y2 = e.to.y + NODE_H / 2
  const mx = (x1 + x2) / 2
  return `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`
}
</script>

<template>
  <div class="graph-scroll">
    <svg :viewBox="`0 0 ${layout.width} ${layout.height}`" :style="{ maxWidth: `${layout.width}px` }" class="graph-svg" role="img" aria-label="Task dependency graph">
      <path v-for="e in layout.edges" :key="e.key" :d="path(e)" :class="['edge', `edge-${e.to.status}`]" />
      <g v-for="n in layout.nodes" :key="n.id" :transform="`translate(${n.x},${n.y})`" :class="['node', `node-${n.status}`, `role-${n.role}`]">
        <rect :width="NODE_W" :height="NODE_H" rx="12" />
        <circle class="dot" cx="18" cy="20" r="5" />
        <text class="role" x="30" y="24">{{ n.role }}</text>
        <text class="title" x="14" y="44">{{ n.title.length > 22 ? n.title.slice(0, 21) + '…' : n.title }}</text>
      </g>
    </svg>
  </div>
</template>

<style scoped>
.graph-scroll { padding: 4px 0; }
/* Scale the graph down to fit the panel instead of clipping it */
.graph-svg { display: block; width: 100%; height: auto; overflow: visible; }
.edge { fill: none; stroke: var(--line); stroke-width: 2; transition: stroke 0.4s; }
.edge-running { stroke: var(--accent); stroke-dasharray: 6 6; animation: flow 0.8s linear infinite; }
.edge-done { stroke: var(--ok-dim); }
@keyframes flow { to { stroke-dashoffset: -12; } }
.node rect { fill: var(--panel-2); stroke: var(--line); stroke-width: 1.5; transition: stroke 0.3s, fill 0.3s; }
.node-running rect { stroke: var(--accent); fill: var(--accent-bg); }
.node-done rect { stroke: var(--ok-dim); }
.node-failed rect { stroke: var(--bad); }
.dot { fill: var(--muted); }
.role-researcher .dot { fill: #53d6c3; }
.role-analyst .dot { fill: #8b7bff; }
.role-critic .dot { fill: #ff9f6b; }
.role-writer .dot { fill: #f5d76e; }
.node-running .dot { animation: pulse 1s ease-in-out infinite; }
@keyframes pulse { 50% { opacity: 0.3; } }
.role { fill: var(--muted); font: 600 10px 'JetBrains Mono', monospace; text-transform: uppercase; letter-spacing: 0.08em; }
.title { fill: var(--text); font: 600 12.5px Inter, sans-serif; }
</style>
