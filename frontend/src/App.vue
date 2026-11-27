<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import TaskGraph from './components/TaskGraph.vue'
import HowItWorks from './components/HowItWorks.vue'

const EXAMPLES = [
  'Plan the launch of a student hackathon with 200 participants',
  'Design a CI/CD rollout for a team moving from manual deploys',
  'Compare ways to add real-time chat to a small web app',
]

const health = ref(null)
const goal = ref(EXAMPLES[0])
const state = reactive({ running: false, error: '', engine: '', live: false, plannedByModel: false, tasks: [], board: [], report: '', seconds: null, ok: null })
const roleLabel = { researcher: 'Researcher', analyst: 'Analyst', critic: 'Critic', writer: 'Writer' }

const md = (text) => DOMPurify.sanitize(marked.parse(text || ''))
const counts = computed(() => {
  const c = { pending: 0, running: 0, done: 0, failed: 0 }
  state.tasks.forEach((t) => c[t.status]++)
  return c
})
const peakParallel = ref(0)

onMounted(async () => {
  try {
    health.value = await (await fetch('/api/health')).json()
  } catch {
    health.value = null
  }
})

function apply(event) {
  const task = (id) => state.tasks.find((t) => t.id === id)
  switch (event.type) {
    case 'run.started':
      state.engine = event.engine
      state.live = event.live
      break
    case 'plan.created':
      state.tasks = event.tasks.map((t) => ({ ...t, status: 'pending', output: '' }))
      state.plannedByModel = event.planned_by_model
      break
    case 'task.started':
      task(event.id).status = 'running'
      peakParallel.value = Math.max(peakParallel.value, state.tasks.filter((t) => t.status === 'running').length)
      break
    case 'task.completed': {
      const t = task(event.id)
      t.status = 'done'
      t.output = event.output
      state.board.unshift({ id: t.id, role: t.role, title: t.title, content: event.output, at: new Date() })
      break
    }
    case 'task.failed':
      task(event.id).status = 'failed'
      task(event.id).output = event.error
      break
    case 'run.completed':
      state.report = event.report
      state.seconds = event.seconds
      state.ok = event.ok
      break
  }
}

async function start() {
  if (state.running || goal.value.trim().length < 8) return
  Object.assign(state, { running: true, error: '', tasks: [], board: [], report: '', seconds: null, ok: null })
  peakParallel.value = 0
  try {
    const res = await fetch('/api/runs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ goal: goal.value }),
    })
    if (!res.ok) {
      const detail = await res.json().then((b) => (typeof b.detail === 'string' ? b.detail : '')).catch(() => '')
      throw new Error(detail || `Server responded ${res.status}`)
    }
    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop()
      lines.filter(Boolean).forEach((l) => apply(JSON.parse(l)))
    }
    if (buffer.trim()) apply(JSON.parse(buffer))
  } catch (e) {
    state.error = e.message || 'Something went wrong'
  } finally {
    state.running = false
  }
}
</script>

<template>
  <div class="shell">
    <header class="top">
      <div class="brand">
        <span class="logo" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
        <div>
          <strong>OmniAgent Swarm</strong>
          <small>Multi-agent orchestration</small>
        </div>
      </div>
      <div class="top-actions">
        <span v-if="health" :class="['engine', health.live ? 'live' : 'demo']">
          <span class="pip"></span>{{ health.live ? health.engine : 'Demo mode · add GEMINI_API_KEY for live agents' }}
        </span>
        <HowItWorks :live="Boolean(health?.live)" />
      </div>
    </header>

    <section class="hero">
      <h1>One goal. A team of agents.<br /><span>Working in parallel.</span></h1>
      <p>A planner splits your goal into a task graph. Specialist agents pick up every task that is ready at the same time, share their work on a common board, and a writer turns it into one plan.</p>
      <form class="composer" @submit.prevent="start">
        <textarea v-model="goal" rows="2" maxlength="500" placeholder="Describe a goal for the swarm…" @keydown.enter.exact.prevent="start"></textarea>
        <button :disabled="state.running || goal.trim().length < 8">
          <span v-if="state.running" class="spinner"></span>{{ state.running ? 'Agents working…' : 'Run swarm' }}
        </button>
      </form>
      <div class="examples">
        <button v-for="ex in EXAMPLES" :key="ex" type="button" @click="goal = ex" :disabled="state.running">{{ ex }}</button>
      </div>
      <p v-if="state.error" class="error">{{ state.error }}</p>
    </section>

    <section v-if="state.tasks.length" class="stats">
      <div><b>{{ state.tasks.length }}</b><span>tasks planned{{ state.plannedByModel ? ' by the model' : '' }}</span></div>
      <div><b>{{ peakParallel }}</b><span>agents in parallel (peak)</span></div>
      <div><b>{{ counts.done }}/{{ state.tasks.length }}</b><span>tasks complete</span></div>
      <div><b>{{ state.seconds ?? '…' }}<small v-if="state.seconds">s</small></b><span>total run time</span></div>
    </section>

    <main v-if="state.tasks.length" class="grid">
      <section class="panel graph">
        <h2>Task graph</h2>
        <TaskGraph :tasks="state.tasks" />
        <div class="agents">
          <article v-for="t in state.tasks" :key="t.id" :class="['agent', t.status]">
            <header>
              <span :class="['chip', t.role]">{{ roleLabel[t.role] }}</span>
              <span class="status">{{ t.status === 'running' ? 'working' : t.status }}</span>
            </header>
            <h3>{{ t.title }}</h3>
            <p>{{ t.instructions }}</p>
            <small v-if="t.depends_on.length">after {{ t.depends_on.join(', ') }}</small>
          </article>
        </div>
      </section>

      <section class="panel board">
        <h2>Shared board <small>{{ state.board.length }} posts</small></h2>
        <p v-if="!state.board.length" class="empty">Agents post here as they finish. Each one reads the board before it starts.</p>
        <TransitionGroup name="post" tag="div">
          <article v-for="post in state.board" :key="post.id" class="post">
            <header><span :class="['chip', post.role]">{{ roleLabel[post.role] }}</span><b>{{ post.title }}</b></header>
            <div class="md" v-html="md(post.content)"></div>
          </article>
        </TransitionGroup>
      </section>
    </main>

    <section v-if="state.report" class="panel report">
      <h2>Final plan <small :class="state.ok ? 'ok' : 'bad'">{{ state.ok ? 'all tasks completed' : 'finished with failures' }}</small></h2>
      <div class="md" v-html="md(state.report)"></div>
    </section>

    <footer class="foot">OmniAgent Swarm · FastAPI + Vue · <a href="https://github.com/parag8487/OMNIAGENT-SWARM" target="_blank" rel="noopener">Source on GitHub</a></footer>
  </div>
</template>
