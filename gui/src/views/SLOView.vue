<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { fetchSlo } from '@/api'
import type { SloMetrics } from '@/api/types'

const loading = ref(true)
const error = ref('')
const data = ref<SloMetrics | null>(null)

onMounted(async () => {
  try {
    data.value = await fetchSlo()
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    loading.value = false
  }
})

function pct(v: number | null) {
  if (v == null) return '—'
  return (v * 100).toFixed(1) + '%'
}

function level(v: number | null) {
  if (v == null) return 'info'
  if (v >= 0.9) return 'ok'
  if (v >= 0.6) return 'warn'
  return 'crit'
}
</script>

<template>
  <div>
    <header class="pagehead">
      <div>
        <h1>SLO 指标</h1>
        <p class="sub">服务等级指标——一眼判断记忆仓库运行是否正常</p>
      </div>
    </header>

    <div v-if="loading" class="state">加载中…</div>
    <div v-else-if="error" class="state error" role="alert">{{ error }}</div>
    <template v-else-if="data">
      <div class="card-grid">
        <div class="slo-card" :data-level="level(data.coverage)">
          <div class="card-label">覆盖率</div>
          <div class="card-val">{{ pct(data.coverage) }}</div>
          <div class="card-sub">记忆中有来源链的占比</div>
        </div>
        <div class="slo-card" :data-level="level(data.freshness)">
          <div class="card-label">新鲜度</div>
          <div class="card-val">{{ pct(data.freshness) }}</div>
          <div class="card-sub">近 90 天更新过的占比</div>
        </div>
        <div class="slo-card" :data-level="data.recent_access > 0 ? 'ok' : 'info'">
          <div class="card-label">查询负载</div>
          <div class="card-val">{{ data.recent_access }}</div>
          <div class="card-sub">近 7 天被查询的记忆数</div>
        </div>
        <div class="slo-card" :data-level="level(data.distill_success_rate)">
          <div class="card-label">蒸馏成功率</div>
          <div class="card-val">{{ pct(data.distill_success_rate) }}</div>
          <div class="card-sub">{{ data.distill_stored }}/{{ data.distill_total }} 条已入库</div>
        </div>
      </div>

      <section class="panel">
        <h2 class="section-title">分级告警</h2>
        <div class="alerts">
          <div v-if="(data.coverage ?? 1) < 0.9" class="alert warn">
            <span class="a-level">P1</span>
            <span>覆盖率低于 90%——{{ data.total - Math.round(data.coverage * data.total) }} 条记忆缺来源</span>
          </div>
          <div v-if="(data.freshness ?? 1) < 0.6" class="alert crit">
            <span class="a-level">P0</span>
            <span>新鲜度低于 60%——超过 40% 记忆超过 90 天未更新</span>
          </div>
          <div v-if="data.distill_success_rate != null && data.distill_success_rate < 0.8" class="alert warn">
            <span class="a-level">P1</span>
            <span>蒸馏成功率低于 80%——{{ data.distill_total - data.distill_stored }} 条蒸馏记录未入库</span>
          </div>
          <div v-if="data.distill_total === 0" class="alert info">
            <span class="a-level">P3</span>
            <span>尚无蒸馏记录——蒸馏功能可能未启用或尚未运行</span>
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

.card-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 20px;
}
.slo-card {
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-md);
  padding: 18px 20px;
  box-shadow: var(--shadow-panel);
}
.slo-card[data-level='ok'] { border-color: var(--success); }
.slo-card[data-level='warn'] { border-color: var(--warning); }
.slo-card[data-level='crit'] { border-color: var(--danger); }
.card-label { font-size: 12px; color: var(--content-muted); margin-bottom: 6px; font-weight: 600; letter-spacing: 0.5px; }
.card-val { font-size: 28px; font-weight: 700; line-height: 1.2; }
.slo-card[data-level='ok'] .card-val { color: var(--success); }
.slo-card[data-level='warn'] .card-val { color: var(--warning); }
.slo-card[data-level='crit'] .card-val { color: var(--danger); }
.card-sub { font-size: 12px; color: var(--content-secondary); margin-top: 4px; }

.panel {
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-md);
  padding: 16px 20px;
  box-shadow: var(--shadow-panel);
}
.section-title { font-size: 13px; color: var(--content-secondary); margin-bottom: 14px; font-weight: 600; }

.alerts { display: flex; flex-direction: column; gap: 10px; }
.alert {
  display: flex; align-items: center; gap: 12px;
  padding: 10px 14px; border-radius: var(--radius-sm);
  font-size: 13px; border: 1px solid var(--border-base);
}
.alert.warn { background: rgba(255, 125, 0, 0.08); border-color: var(--warning); }
.alert.crit { background: rgba(245, 63, 63, 0.08); border-color: var(--danger); }
.alert.info { color: var(--content-muted); }
.a-level {
  font-size: 11px; font-weight: 700; padding: 2px 8px;
  border-radius: 4px; flex-shrink: 0;
}
.alert.warn .a-level { background: var(--warning); color: #fff; }
.alert.crit .a-level { background: var(--danger); color: #fff; }
.alert.info .a-level { background: var(--content-muted); color: #fff; }

.state { padding: 40px; text-align: center; color: var(--content-muted); font-size: 14px; }
.state.error { color: var(--danger); }

@media (max-width: 720px) {
  .card-grid { grid-template-columns: repeat(2, 1fr); }
}
</style>