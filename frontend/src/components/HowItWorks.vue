<script setup>
import { onMounted, onUnmounted, ref } from 'vue'

defineProps({ live: { type: Boolean, default: false } })

const open = ref(false)
const STEPS = [
  { title: 'Describe a goal', body: 'Type what you want done, or pick one of the examples under the box, then press Run swarm.' },
  { title: 'The planner builds a task graph', body: 'The model splits the goal into up to 7 tasks, each assigned to an agent and linked to the tasks it depends on. The graph is checked for missing links and cycles.' },
  { title: 'Agents work in parallel', body: 'Every task whose inputs are ready starts at once. Researcher, analyst and critic agents run side by side; the graph lights up as they start and finish.' },
  { title: 'They share one board', body: 'Each agent reads the shared board before it starts: the full output of the tasks it depends on, plus a summary of everything else.' },
  { title: 'A writer delivers the plan', body: 'The writer agent combines the team\'s work into one final plan, shown at the bottom of the page.' },
]

const onKey = (e) => { if (e.key === 'Escape') open.value = false }
onMounted(() => {
  window.addEventListener('keydown', onKey)
  try {
    if (!localStorage.getItem('omniagent-guide-seen')) {
      localStorage.setItem('omniagent-guide-seen', '1')
      open.value = true
    }
  } catch {
    /* storage blocked: keep the guide closed */
  }
})
onUnmounted(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <button type="button" class="help-btn" aria-label="How OmniAgent Swarm works" @click="open = true">?</button>
  <Teleport to="body">
    <div v-if="open" class="help-backdrop" @click.self="open = false">
      <div class="help-modal" role="dialog" aria-modal="true" aria-labelledby="help-title">
        <header>
          <h2 id="help-title">How OmniAgent Swarm works</h2>
          <button type="button" class="help-close" aria-label="Close" @click="open = false">×</button>
        </header>
        <p class="help-intro">One goal goes in; a team of AI agents plans the work, runs it in parallel and streams every step to this page.</p>
        <ol>
          <li v-for="(s, i) in STEPS" :key="s.title">
            <span class="num">{{ i + 1 }}</span>
            <div>
              <b>{{ s.title }}</b>
              <p>{{ s.body }}</p>
            </div>
          </li>
        </ol>
        <p class="help-note">
          <template v-if="live">The agents are running on Google Gemini. A typical run takes 30 to 60 seconds.</template>
          <template v-else>This deployment is in <b>demo mode</b>: planning, scheduling and streaming are real, but agent output is labelled placeholder text until a Gemini API key is added.</template>
        </p>
        <button type="button" class="help-go" @click="open = false">Got it, let me try</button>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.help-btn { width: 32px; height: 32px; border-radius: 50%; border: 1px solid var(--line); background: var(--panel); color: var(--text); font: 600 14px Inter, sans-serif; cursor: pointer; }
.help-btn:hover { border-color: var(--accent); color: var(--accent); }
.help-backdrop { position: fixed; inset: 0; z-index: 50; display: grid; place-items: center; padding: 16px; background: rgba(4, 5, 10, 0.72); backdrop-filter: blur(4px); }
.help-modal { width: min(560px, 100%); max-height: 88vh; overflow: auto; background: var(--panel); border: 1px solid var(--line); border-radius: 18px; padding: 22px 24px; box-shadow: 0 30px 80px rgba(0, 0, 0, 0.5); }
.help-modal header { display: flex; justify-content: space-between; align-items: center; }
.help-modal h2 { margin: 0; font-size: 18px; }
.help-close { border: 0; background: none; color: var(--muted); font-size: 24px; line-height: 1; cursor: pointer; }
.help-intro { color: var(--muted); font-size: 14px; margin: 10px 0 16px; }
.help-modal ol { list-style: none; padding: 0; margin: 0; display: grid; gap: 12px; }
.help-modal li { display: flex; gap: 12px; }
.num { flex: none; width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; font: 600 11px 'JetBrains Mono', monospace; color: var(--accent); background: var(--accent-bg); border: 1px solid rgba(139, 123, 255, 0.4); }
.help-modal li b { font-size: 14px; }
.help-modal li p { margin: 2px 0 0; color: var(--muted); font-size: 13.5px; line-height: 1.5; }
.help-note { margin: 16px 0; padding: 10px 12px; border-radius: 10px; background: var(--panel-2); border: 1px solid var(--line); color: var(--muted); font-size: 13px; }
.help-go { width: 100%; border: 0; border-radius: 11px; padding: 11px; font: 600 14px Inter, sans-serif; color: #0b0b12; background: linear-gradient(135deg, #a597ff, var(--accent)); cursor: pointer; }
</style>
