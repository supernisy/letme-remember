<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { fetchHealth } from '@/api'
import type { HealthIssue } from '@/api/types'

const loading = ref(true)
const error = ref('')
const allIssues = ref<HealthIssue[]>([])
const search = ref('')
const typeFilter = ref('')
const flagFilter = ref('')
const page = ref(1)
const pageSize = 20

const typeLabels: Record<string, string> = {
  semantic: '语义记忆',
  episodic: '情景记忆',
  procedural: '程序记忆',
}

const flagLabels: Record<string, string> = {
  conflict: '冲突（已被取代）',
  stale: '过期',
  nosrc: '缺来源',
}

const flagColors: Record<string, string> = {
  conflict: 'var(--danger)',
  stale: 'var(--warning)',
  nosrc: 'var(--content-muted)',
}

const filtered = computed(() => {
  let items = allIssues.value
  if (search.value) {
    const q = search.value.toLowerCase()
    items = items.filter(i =>
      i.name.toLowerCase().includes(q) ||
      i.abstract.toLowerCase().includes(q)
    )
  }
  if (typeFilter.value) {
    items = items.filter(i => i.type === typeFilter.value)
  }
  if (flagFilter.value) {
    items = items.filter(i => i.flags.includes(flagFilter.value))
  }
  return items
})

const paged = computed(() => {
  const start = (page.value - 1) * pageSize
  return filtered.value.slice(start, start + pageSize)
})

const totalPages = computed(() => Math.ceil(filtered.value.length / pageSize))

onMounted(async () => {
  try {
    const res = await fetchHealth()
    allIssues.value = res.issues
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div>
    <header class="pagehead">
      <div>
        <h1>记忆体检</h1>
        <p class="sub">逐条记忆的完整诊断指标（业界 mem-gc 四维模型，当前只读）</p>
      </div>
      <span class="readonly">当前只读 · 写/编辑待开放</span>
    </header>

    <div v-if="loading" class="state">加载中…</div>
    <div v-else-if="error" class="state error" role="alert">{{ error }}</div>
    <template v-else>
      <div class="health-content">
      <div class="toolbar">
        <input
          v-model="search"
          type="search"
          placeholder="搜索记忆名称或摘要…"
          aria-label="搜索记忆"
          class="search"
        />
        <select v-model="typeFilter" aria-label="按类型过滤" class="select">
          <option value="">全部类型</option>
          <option value="semantic">语义记忆</option>
          <option value="episodic">情景记忆</option>
          <option value="procedural">程序记忆</option>
        </select>
        <select v-model="flagFilter" aria-label="按问题过滤" class="select">
          <option value="">全部问题</option>
          <option value="conflict">冲突（已被取代）</option>
          <option value="stale">过期</option>
          <option value="nosrc">缺来源</option>
        </select>
      </div>

      <div v-if="!paged.length" class="state">无匹配结果（共 {{ allIssues.length }} 条问题记忆）</div>
      <ul v-else class="diag-list" aria-label="问题记忆列表">
        <li v-for="iss in paged" :key="iss.id" class="diag">
          <div class="dhead">
            <span class="ttag">{{ typeLabels[iss.type] ?? iss.type }}</span>
            <span class="dname">{{ iss.name }}</span>
          </div>
          <div class="flags">
            <span
              v-for="f in iss.flags"
              :key="f"
              class="flag"
              :style="{ color: flagColors[f] ?? 'var(--content-secondary)', borderColor: flagColors[f] ?? 'var(--border-base)' }"
            >
              {{ flagLabels[f] ?? f }}
            </span>
          </div>
          <p v-if="iss.abstract" class="dabs">{{ iss.abstract }}</p>
          <div class="dmetrics">
            <span>访问 {{ iss.access_count }} 次</span>
            <span v-if="iss.stale_days != null">已存 {{ iss.stale_days }} 天</span>
            <span>{{ iss.has_provenance ? '有来源' : '缺来源' }}</span>
          </div>
        </li>
      </ul>

      <div v-if="totalPages > 1" class="pager">
        <button :disabled="page <= 1" @click="page--">上一页</button>
        <span>第 {{ page }} 页 · 共 {{ totalPages }} 页（{{ filtered.length }} 条）</span>
        <button :disabled="page >= totalPages" @click="page++">下一页</button>
      </div>
    </div>
    </template>
  </div>
</template>

<style scoped>
.pagehead {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 22px;
}
.pagehead h1 {
  font-size: 19px;
  font-weight: 600;
}
.sub {
  color: var(--content-secondary);
  font-size: 13px;
  margin-top: 3px;
}
.readonly {
  font-size: 12px;
  color: var(--warning);
  border: 1px solid var(--border-base);
  padding: 5px 12px;
  border-radius: 20px;
  white-space: nowrap;
}

.diag-list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.diag {
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-md);
  padding: 12px 16px;
  box-shadow: var(--shadow-panel);
}
.dhead {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}
.dname {
  font-weight: 500;
  font-size: 14px;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.flags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  margin-bottom: 6px;
}
.flag {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 6px;
  border: 1px solid var(--border-base);
}
.dabs {
  font-size: 13px;
  color: var(--content-secondary);
  margin-bottom: 6px;
}
.dmetrics {
  display: flex;
  gap: 16px;
  font-size: 12px;
  color: var(--content-muted);
}

.state {
  padding: 24px;
  text-align: center;
  color: var(--content-muted);
}
.state.error {
  color: var(--danger);
}

.toolbar {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-bottom: 16px;
  flex-wrap: wrap;
  max-width: 100%;
}
.search {
  flex: 1;
  min-width: 200px;
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  color: var(--content-primary);
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  font-size: 13px;
}
.select {
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  color: var(--content-primary);
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  font-size: 13px;
}
.pager {
  display: flex;
  align-items: center;
  gap: 12px;
  justify-content: center;
  margin-top: 16px;
  font-size: 13px;
  color: var(--content-secondary);
}
.pager button {
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  color: var(--content-primary);
  padding: 6px 14px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  font-size: 13px;
}
.pager button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

@media (max-width: 720px) {
  .pagehead {
    flex-direction: column;
    gap: 8px;
  }
}
</style>
