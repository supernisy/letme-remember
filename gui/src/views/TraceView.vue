<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { fetchTrace } from '@/api'
import type { TraceRecord } from '@/api/types'

const loading = ref(true)
const error = ref('')
const recent = ref<TraceRecord[]>([])
const total = ref(0)
const topQueries = ref<{ id: string; count: number }[]>([])
const storedCount = ref(0)
const pendingCount = ref(0)

onMounted(async () => {
  try {
    const res = await fetchTrace(20, 30)
    recent.value = res.recent
    total.value = res.trace_total
    topQueries.value = res.top_queries
    storedCount.value = res.recent.filter(r => r.stored_memory_id).length
    pendingCount.value = total.value - res.recent.filter(r => r.stored_memory_id).length
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    loading.value = false
  }
})

function shortFile(path: string) {
  const parts = path.replace(/\\/g, '/').split('/')
  return parts.slice(-2).join('/')
}
</script>

<template>
  <div>
    <header class="pagehead">
      <div>
        <h1>蒸馏溯源</h1>
        <p class="sub">共 {{ total }} 条蒸馏记录——追踪每条记忆从哪份对话提炼而来</p>
      </div>
    </header>

    <div v-if="loading" class="state">加载中…</div>
    <div v-else-if="error" class="state error" role="alert">{{ error }}</div>
    <template v-else>
      <!-- 汇总卡片 -->
      <div class="summary-row">
        <div class="sum-card"><div class="sum-val">{{ total }}</div><div class="sum-lab">蒸馏总数</div></div>
        <div class="sum-card ok"><div class="sum-val">{{ storedCount }}</div><div class="sum-lab">已入库</div></div>
        <div class="sum-card warn"><div class="sum-val">{{ pendingCount }}</div><div class="sum-lab">待入库</div></div>
        <div class="sum-card"><div class="sum-val">{{ topQueries.length }}</div><div class="sum-lab">热门查询</div></div>
      </div>
      <section class="panel" v-if="topQueries.length">
        <h2 class="section-title">热门查询</h2>
        <div class="top-list">
          <span v-for="q in topQueries.slice(0, 8)" :key="q.id" class="top-tag">
            {{ q.id }} <small>{{ q.count }}次</small>
          </span>
        </div>
      </section>

      <section class="panel">
        <h2 class="section-title">近期蒸馏</h2>
        <div v-if="!recent.length" class="state">暂无蒸馏记录</div>
        <div v-else class="trace-list">
          <div v-for="t in recent" :key="t.trace_id" class="trace-item">
            <div class="trace-head">
              <span class="trace-id">{{ t.trace_id.slice(0, 24) }}…</span>
              <span v-if="t.stored_memory_id" class="tag stored">已入库</span>
              <span v-else class="tag pending">待入库</span>
            </div>
            <div class="trace-meta">
              <span>源: {{ shortFile(t.source_file) }}</span>
              <span v-if="t.chunk_range">位置: {{ t.chunk_range }}</span>
              <span v-if="t.llm_model">模型: {{ t.llm_model }}</span>
              <span v-if="t.llm_temperature != null">温度: {{ t.llm_temperature }}</span>
            </div>
            <div v-if="t.stored_memory_id" class="trace-link">
              入记忆: {{ t.stored_memory_id }}
            </div>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.pagehead { margin-bottom: 22px; }
.pagehead h1 { font-size: 19px; font-weight: 600; }
.sub { color: var(--content-secondary); font-size: 13px; margin-top: 3px; }

.panel {
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-md);
  padding: 16px 20px;
  margin-bottom: 16px;
  box-shadow: var(--shadow-panel);
}
.section-title { font-size: 13px; color: var(--content-secondary); margin-bottom: 14px; font-weight: 600; }

.top-list { display: flex; gap: 8px; flex-wrap: wrap; }
.top-tag {
  background: var(--surface-panel-2); border: 1px solid var(--border-base);
  padding: 5px 12px; border-radius: 20px; font-size: 13px;
}
.top-tag small { color: var(--content-muted); margin-left: 4px; }

.trace-list { display: flex; flex-direction: column; gap: 10px; }
.trace-item {
  border: 1px solid var(--border-base); border-radius: var(--radius-sm);
  padding: 12px 14px;
}
.trace-head { display: flex; align-items: center; gap: 10px; margin-bottom: 6px; }
.trace-id { font-size: 12px; color: var(--content-muted); font-family: monospace; }
.tag { font-size: 11px; padding: 2px 8px; border-radius: 4px; font-weight: 600; }
.tag.stored { background: rgba(0, 180, 42, 0.12); color: var(--success); }
.tag.pending { background: rgba(255, 125, 0, 0.12); color: var(--warning); }
.trace-meta { font-size: 12px; color: var(--content-secondary); display: flex; gap: 16px; flex-wrap: wrap; }
.trace-link { font-size: 12px; color: var(--action-primary); margin-top: 4px; }

.state { padding: 24px; text-align: center; color: var(--content-muted); }
.state.error { color: var(--danger); }

.summary-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 20px; }
.sum-card {
  background: var(--surface-panel); border: 1px solid var(--border-base);
  border-radius: var(--radius-md); padding: 14px 16px; text-align: center;
  box-shadow: var(--shadow-panel);
}
.sum-card.ok { border-color: var(--success); }
.sum-card.warn { border-color: var(--warning); }
.sum-val { font-size: 24px; font-weight: 700; }
.sum-lab { font-size: 12px; color: var(--content-secondary); margin-top: 2px; }
</style>