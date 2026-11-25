<script setup lang="ts">
import { ref, reactive, watch, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { fetchMemories, fetchMemoryDetail, batchArchive } from '@/api'
import type { Memory, MemoryDetail, BatchArchiveResponse } from '@/api/types'

const route = useRoute()

const loading = ref(true)
const error = ref('')
const items = ref<Memory[]>([])
const total = ref(0)

const q = ref('')
const typeFilter = ref('')
const supFilter = ref(false)
const page = ref(1)
const pageSize = 20

const detail = ref<MemoryDetail | null>(null)
const detailLoading = ref(false)

// 已选条目 id：只存在前端内存，翻页/改过滤都不清空
const selected = reactive(new Set<string>())
// 选中条目的名称缓存：跨页选中也要能在确认区把每一条报出来
const nameCache = reactive(new Map<string, string>())

function rememberNames(list: Memory[]) {
  for (const m of list) nameCache.set(m.id, m.name || m.id)
}

function nameOf(id: string): string {
  return nameCache.get(id) ?? id
}

function toggle(id: string) {
  if (selected.has(id)) selected.delete(id)
  else selected.add(id)
}

function selectPage() {
  for (const m of items.value) selected.add(m.id)
}

function clearSelection() {
  selected.clear()
}

// ── 批量归档：先页内确认，再提交选中 id ──
const confirmOpen = ref(false)
const batchRunning = ref(false)
const batchResult = ref<BatchArchiveResponse | null>(null)
const batchError = ref('')

const selectedEntries = computed(() =>
  Array.from(selected).map((id) => ({ id, name: nameOf(id) })),
)

function openConfirm() {
  if (batchRunning.value || !selected.size) return
  batchResult.value = null
  batchError.value = ''
  confirmOpen.value = true
}

// 取消只收起确认区，不发任何请求
function cancelConfirm() {
  if (batchRunning.value) return
  confirmOpen.value = false
}

async function runBatchArchive() {
  // 请求进行中重复点击不再发第二次请求
  if (batchRunning.value || !selected.size) return
  const ids = Array.from(selected)
  batchRunning.value = true
  batchError.value = ''
  batchResult.value = null
  try {
    const res = await batchArchive(ids)
    batchResult.value = res
    confirmOpen.value = false
    // 成功项移出已选，失败项保持选中以便重试
    const failed = new Set(res.errors.map((e) => e.id))
    for (const id of ids) {
      if (!failed.has(id)) selected.delete(id)
    }
    await load()
  } catch (e) {
    batchError.value = e instanceof Error ? e.message : String(e)
    confirmOpen.value = false
  } finally {
    batchRunning.value = false
  }
}

const typeLabels: Record<string, string> = {
  semantic: '语义记忆',
  episodic: '情景记忆',
  procedural: '程序记忆',
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const res = await fetchMemories({
      q: q.value || undefined,
      type: typeFilter.value || undefined,
      sup: supFilter.value,
      limit: pageSize,
      offset: (page.value - 1) * pageSize,
    })
    items.value = res.items
    total.value = res.total
    rememberNames(res.items)
    // 总数缩水（批量归档后）时当前页可能越界：退到最后一页再取一次
    const maxPage = Math.max(1, Math.ceil(res.total / pageSize))
    if (page.value > maxPage) {
      page.value = maxPage
      return
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    loading.value = false
  }
}

async function openDetail(id: string) {
  detailLoading.value = true
  detail.value = null
  try {
    detail.value = await fetchMemoryDetail(id)
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    detailLoading.value = false
  }
}

watch([q, typeFilter, supFilter], () => {
  page.value = 1
  load()
})
watch(page, load)
// 选中清空时收起确认区，避免留下一个无对象的确认
watch(
  () => selected.size,
  (n) => {
    if (!n) confirmOpen.value = false
  },
)
onMounted(() => {
  // 从 route query 恢复下钻过滤条件
  const qp = route.query
  if (qp.type) typeFilter.value = String(qp.type)
  if (qp.sup === '1') supFilter.value = true
  load()
})
</script>

<template>
  <div>
    <header class="pagehead">
      <div>
        <h1>记忆浏览</h1>
        <p class="sub">检索全部记忆，点开查看完整元数据与内容（可多选后批量归档）</p>
      </div>
      <span class="readonly">当前只读 · 写/编辑待开放（批量归档除外）</span>
    </header>

    <div class="browse-content">
    <div class="toolbar">
      <input
        v-model="q"
        type="search"
        placeholder="搜索名称或摘要…"
        aria-label="搜索记忆"
        class="search"
      />
      <select v-model="typeFilter" aria-label="按类型过滤" class="select">
        <option value="">全部类型</option>
        <option value="semantic">语义记忆</option>
        <option value="episodic">情景记忆</option>
        <option value="procedural">程序记忆</option>
      </select>
      <label class="check">
        <input v-model="supFilter" type="checkbox" />
        只看被取代
      </label>
      <button class="btn" :disabled="batchRunning" @click="selectPage">全选本页</button>
      <button class="btn" :disabled="!selected.size || batchRunning" @click="clearSelection">取消全选</button>
      <button
        v-if="selected.size"
        class="btn btn-strong"
        :disabled="batchRunning"
        @click="openConfirm"
      >
        {{ batchRunning ? '执行中…' : '执行批量操作' }}
      </button>
      <span v-if="selected.size" class="selcount">已选中 {{ selected.size }} 条</span>
    </div>

    <div v-if="batchError" class="batch-error" role="alert">批量归档失败：{{ batchError }}</div>

    <section
      v-if="confirmOpen"
      class="batch-confirm"
      role="region"
      aria-label="批量归档确认"
    >
      <h3>确认批量归档</h3>
      <p class="bc-lead">
        将归档 <strong>{{ selectedEntries.length }}</strong> 条记忆。
        归档后这些条目不再出现在默认检索结果里（只移入 archive/，不删除任何数据）。
        操作前会自动打快照，可凭快照文件自行恢复。
      </p>
      <ol class="bc-names">
        <li v-for="e in selectedEntries" :key="e.id">
          <span class="bc-name">{{ e.name }}</span>
          <span class="bc-id">{{ e.id }}</span>
        </li>
      </ol>
      <div class="bc-actions">
        <button class="btn" :disabled="batchRunning" @click="cancelConfirm">取消</button>
        <button class="btn btn-strong" :disabled="batchRunning" @click="runBatchArchive">
          {{ batchRunning ? '执行中…' : '确认归档' }}
        </button>
      </div>
    </section>

    <section v-if="batchResult" class="batch-result" role="status" aria-live="polite">
      <h3>批量归档结果</h3>
      <p class="br-counts">
        成功 {{ batchResult.archived }} 条 · 失败 {{ batchResult.failed }} 条
      </p>
      <ul v-if="batchResult.errors.length" class="br-errors">
        <li v-for="err in batchResult.errors" :key="err.id" class="br-error">
          <span class="br-error-id">{{ err.id }}</span>
          <span class="br-error-name">{{ nameOf(err.id) }}</span>
          <span class="br-error-reason">{{ err.error }}</span>
        </li>
      </ul>
      <p class="br-note">
        {{
          batchResult.failed
            ? '失败条目仍保持选中，可修正后重试；成功条目已移出已选集合。'
            : '全部条目已归档，列表已刷新，已归档条目已移出已选集合。'
        }}
      </p>
      <p class="br-snapshot">
        快照文件：<code>{{ batchResult.snapshot }}</code>
      </p>
    </section>

    <div v-if="loading" class="state">加载中…</div>
    <div v-else-if="error" class="state error" role="alert">{{ error }}</div>
    <div v-else-if="!items.length" class="state">无匹配记忆</div>
    <ul v-else class="mem-list" aria-label="记忆列表">
      <li v-for="m in items" :key="m.id" class="mem">
        <div class="mem-row">
          <input
            class="pick"
            type="checkbox"
            :checked="selected.has(m.id)"
            :aria-label="`选择 记忆：${m.name || m.id}`"
            @change="toggle(m.id)"
          />
          <button class="mem-main" @click="openDetail(m.id)">
            <span class="ttag">{{ typeLabels[m.type] ?? m.type }}</span>
            <span class="tname">{{ m.name || m.id }}</span>
            <span class="mmeta">boost {{ m.boost }}</span>
          </button>
        </div>
        <p v-if="m.abstract" class="mabs">{{ m.abstract }}</p>
      </li>
    </ul>

    <div v-if="total > pageSize" class="pager">
      <button :disabled="page <= 1" @click="page--">上一页</button>
      <span>第 {{ page }} 页 · 共 {{ Math.ceil(total / pageSize) }} 页</span>
      <button :disabled="page >= Math.ceil(total / pageSize)" @click="page++">下一页</button>
    </div>

    </div>
    <!-- 详情抽屉 -->
    <div v-if="detail || detailLoading" class="drawer-mask" @click.self="detail = null">
      <aside class="drawer" role="dialog" aria-label="记忆详情">
        <div v-if="detailLoading" class="state">加载中…</div>
        <template v-else-if="detail">
          <button class="close" aria-label="关闭" @click="detail = null">×</button>
          <h2>{{ detail.meta.name || detail.id }}</h2>
          <h3>元数据</h3>
          <div class="kv-list">
            <div v-for="(v, k) in detail.meta" :key="k" class="kv">
              <span class="k">{{ k }}</span>
              <span class="v">{{ v }}</span>
            </div>
          </div>
          <template v-if="detail.conclusion">
            <h3>结论</h3>
            <p class="body conclusion">{{ detail.conclusion }}</p>
          </template>
          <template v-if="detail.reason">
            <h3>理由</h3>
            <p class="body">{{ detail.reason }}</p>
          </template>
        </template>
      </aside>
    </div>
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

.toolbar {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-bottom: 16px;
  flex-wrap: wrap;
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
.check {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--content-secondary);
  cursor: pointer;
}
.btn {
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  color: var(--content-primary);
  padding: 7px 12px;
  border-radius: var(--radius-sm);
  font-size: 13px;
  cursor: pointer;
}
.btn:hover:not(:disabled) {
  background: var(--surface-hover);
}
.btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.btn-strong {
  background: var(--action-primary);
  border-color: var(--action-primary);
  color: var(--surface-panel);
  font-weight: 500;
}
.btn-strong:hover:not(:disabled) {
  background: var(--action-hover);
  border-color: var(--action-hover);
}

.batch-confirm,
.batch-result {
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  border-left: 3px solid var(--warning);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-panel);
  padding: var(--space-4);
  margin-bottom: var(--space-4);
}
.batch-result {
  border-left-color: var(--success);
}
.batch-confirm h3,
.batch-result h3 {
  font-size: 14px;
  font-weight: 600;
  color: var(--content-primary);
  margin-bottom: var(--space-2);
}
.bc-lead,
.br-note,
.br-counts,
.br-snapshot {
  font-size: 13px;
  color: var(--content-secondary);
  line-height: 1.7;
}
.br-counts {
  font-size: 14px;
  font-weight: 600;
  color: var(--content-primary);
}
.bc-lead strong {
  color: var(--warning);
  font-weight: 600;
}
.bc-names {
  margin: var(--space-2) 0 0 var(--space-5);
  padding: 0;
  font-size: 13px;
}
.bc-names li {
  margin-bottom: var(--space-1);
}
.bc-name {
  color: var(--content-primary);
  font-weight: 500;
}
.bc-id,
.br-error-id {
  font-size: 12px;
  color: var(--content-muted);
  word-break: break-all;
}
.bc-id {
  margin-left: var(--space-2);
}
.bc-actions {
  display: flex;
  gap: var(--space-2);
  justify-content: flex-end;
  margin-top: var(--space-4);
}
.br-errors {
  list-style: none;
  margin: var(--space-2) 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.br-error {
  background: var(--surface-panel-2);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-sm);
  padding: var(--space-2) var(--space-3);
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 13px;
}
.br-error-reason {
  color: var(--danger);
  word-break: break-all;
}
.br-error-name {
  color: var(--content-primary);
  font-weight: 500;
}
.br-snapshot code {
  background: var(--surface-panel-2);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-sm);
  padding: 2px 6px;
  font-size: 12px;
  color: var(--content-primary);
  word-break: break-all;
}
.batch-error {
  background: var(--surface-panel);
  border: 1px solid var(--danger);
  border-radius: var(--radius-md);
  color: var(--danger);
  padding: var(--space-3) var(--space-4);
  margin-bottom: var(--space-4);
  font-size: 13px;
}
.selcount {
  margin-left: auto;
  font-size: 13px;
  font-weight: 500;
  color: var(--action-primary);
  white-space: nowrap;
}

.mem-list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.mem {
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-md);
  padding: 12px 16px;
  box-shadow: var(--shadow-panel);
}
.mem-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.pick {
  flex-shrink: 0;
  width: 15px;
  height: 15px;
  accent-color: var(--action-primary);
  cursor: pointer;
}
.mem-main {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
  text-align: left;
  font: inherit;
  color: var(--content-primary);
}
.tname {
  font-weight: 500;
  font-size: 14px;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mmeta {
  font-size: 12px;
  color: var(--content-secondary);
  flex-shrink: 0;
}
.mabs {
  margin-top: 6px;
  padding-left: 25px;
  font-size: 13px;
  color: var(--content-secondary);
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

.drawer-mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.4);
  display: flex;
  justify-content: flex-end;
}
.drawer {
  background: var(--surface-panel);
  width: min(480px, 90vw);
  height: 100%;
  overflow-y: auto;
  padding: 24px;
  position: relative;
}
.close {
  position: absolute;
  top: 12px;
  right: 16px;
  background: none;
  border: none;
  font-size: 22px;
  cursor: pointer;
  color: var(--content-secondary);
  line-height: 1;
}
.drawer h2 {
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 10px;
  padding-right: 30px;
}
.drawer h3 {
  font-size: 13px;
  font-weight: 600;
  color: var(--content-secondary);
  margin: 16px 0 8px;
}
.body {
  font-size: 13px;
  color: var(--content-primary);
  white-space: pre-wrap;
}
.body.conclusion {
  font-weight: 600;
  font-size: 14px;
}
.kv-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.kv {
  display: flex;
  gap: 12px;
  font-size: 13px;
}
.kv .k {
  color: var(--content-secondary);
  flex-shrink: 0;
  min-width: 90px;
}
.kv .v {
  color: var(--content-primary);
  word-break: break-all;
}

.state {
  padding: 24px;
  text-align: center;
  color: var(--content-muted);
}
.state.error {
  color: var(--danger);
}

@media (max-width: 720px) {
  .pagehead {
    flex-direction: column;
    gap: 8px;
  }
  .search {
    min-width: 100%;
  }
}
</style>
