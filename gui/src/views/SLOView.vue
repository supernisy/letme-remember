<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { fetchSlo } from '@/api'
import type { SloMetrics } from '@/api/types'

const loading = ref(true)
const error = ref('')
const data = ref<SloMetrics | null>(null)
const expanded = ref<string | null>(null)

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
        <div class="slo-card" :data-level="level(data.coverage)" role="button" @click="expanded = expanded === 'coverage' ? null : 'coverage'">
          <div class="card-label">覆盖率 ▾</div>
          <div class="card-val">{{ pct(data.coverage) }}</div>
          <div class="card-sub">覆盖率 = 有来源链条目 / 总活跃条目</div>
        </div>
        <div class="slo-card" :data-level="level(data.freshness)" role="button" @click="expanded = expanded === 'freshness' ? null : 'freshness'">
          <div class="card-label">新鲜度 ▾</div>
          <div class="card-val">{{ pct(data.freshness) }}</div>
          <div class="card-sub">新鲜度 = 近 90 天更新条目 / 总活跃条目</div>
        </div>
        <div class="slo-card info-card" role="button" @click="expanded = expanded === 'access' ? null : 'access'">
          <div class="card-label">查询负载 ▾</div>
          <div class="card-val">{{ data.recent_access }}</div>
          <div class="card-sub">查询负载 = 近 7 天被召回条目数</div>
        </div>
        <div class="slo-card info-card" role="button" @click="expanded = expanded === 'distill' ? null : 'distill'">
          <div class="card-label">蒸馏成功率 ▾</div>
          <div class="card-val">{{ pct(data.distill_success_rate) }}</div>
          <div class="card-sub">蒸馏成功率 = 已入库蒸馏 / 蒸馏总数（{{ data.distill_stored }}/{{ data.distill_total }}）</div>
        </div>
      </div>

      <!-- 下钻详情 -->
      <section v-if="expanded" class="panel detail-panel">
        <template v-if="expanded === 'coverage'">
          <h3>覆盖率详情</h3>
          <p>总记忆 {{ data.total }} 条，其中 {{ Math.round(data.coverage * data.total) }} 条含来源链（provenance）。</p>
          <p>覆盖率 = 有来源链条目数 / 总活跃条目数 = {{ pct(data.coverage) }}</p>
          <p class="detail-note">来源链缺失的条目可能来自蒸馏未完整写入、人工录入无记录、或旧版导入缺字段。建议在记忆体检页面筛选「缺来源」问题逐条补全。</p>
        </template>
        <template v-else-if="expanded === 'freshness'">
          <h3>新鲜度详情</h3>
          <p>总记忆 {{ data.total }} 条，其中 {{ Math.round(data.freshness * data.total) }} 条在近 90 天内被创建或更新过。</p>
          <p>新鲜度 = 近 90 天内更新条目数 / 总活跃条目数 = {{ pct(data.freshness) }}</p>
          <p class="detail-note">低于 60% 意味超过 40% 的记忆超过 90 天未更新，可能产生过期信息风险。建议定期蒸馏最新对话以补充新鲜记忆。</p>
        </template>
        <template v-else-if="expanded === 'access'">
          <h3>查询负载详情</h3>
          <p>近 7 天内共有 {{ data.recent_access }} 条记忆被检索召回过。</p>
          <p>此指标反映记忆库的实际使用频率。持续为零可能意味检索策略需调整或记忆内容与当前需求脱节。</p>
        </template>
        <template v-else-if="expanded === 'distill'">
          <h3>蒸馏成功率详情</h3>
          <p>共 {{ data.distill_total }} 条蒸馏记录，其中 {{ data.distill_stored }} 条已关联到入库记忆，{{ data.distill_total - data.distill_stored }} 条待入库。</p>
          <p>蒸馏成功率 = 已入库蒸馏数 / 蒸馏总数 = {{ pct(data.distill_success_rate) }}</p>
          <p class="detail-note">待入库的蒸馏记录通常是 hook 产出的 staging 候选——尚未经过人工审批或自动入库流程。可在蒸馏溯源页面查看具体记录。</p>
        </template>
      </section>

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
  cursor: pointer;
  transition: transform 0.15s;
}
.slo-card:hover { transform: translateY(-2px); }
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

.detail-panel { margin-top: 16px; }
.detail-panel h3 { font-size: 15px; font-weight: 600; margin-bottom: 10px; }
.detail-panel p { font-size: 13px; color: var(--content-secondary); line-height: 1.8; }
.detail-note { color: var(--content-muted); font-style: italic; margin-top: 8px; }

@media (max-width: 720px) {
  .card-grid { grid-template-columns: repeat(2, 1fr); }
}
</style>