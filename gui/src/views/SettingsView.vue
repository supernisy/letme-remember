<script setup lang="ts">
import { ref, watch } from 'vue'
import { previewSettings, saveSettings } from '@/api'
import type { PreviewResultItem } from '@/api/types'

const params = ref({
  semantic_mix: 0.5,
  supersede_penalty: 0.5,
  expired_penalty: 0.1,
  boost: 1.0,
})
const query = ref('')
const loading = ref(false)
const error = ref('')
const results = ref<PreviewResultItem[]>([])
const saving = ref(false)
const saved = ref(false)

let timer: ReturnType<typeof setTimeout> | null = null

async function doPreview() {
  if (!query.value.trim()) {
    results.value = []
    return
  }
  loading.value = true
  error.value = ''
  try {
    const res = await previewSettings({
      query: query.value.trim(),
      ...params.value,
    })
    results.value = res.results
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    loading.value = false
  }
}

async function doSave() {
  saving.value = true
  error.value = ''
  saved.value = false
  try {
    await saveSettings({
      semantic_mix: params.value.semantic_mix,
      supersede_penalty: params.value.supersede_penalty,
      expired_penalty: params.value.expired_penalty,
      boost: params.value.boost,
    })
    saved.value = true
    setTimeout(() => { saved.value = false }, 2000)
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    saving.value = false
  }
}

// 300ms debounce
watch([query, params], () => {
  if (timer) clearTimeout(timer)
  timer = setTimeout(doPreview, 300)
}, { deep: true })

const fieldLabels: Record<string, string> = {
  semantic_mix: '语义混合比',
  supersede_penalty: '被取代降权',
  expired_penalty: '过期降权',
  boost: '排序乘数',
}
const fieldHints: Record<string, string> = {
  semantic_mix: '关键词 vs 语义的权重。0=纯关键词，1=纯语义',
  supersede_penalty: '被取代条目在排序中的惩罚系数',
  expired_penalty: '过期条目在排序中的惩罚系数',
  boost: '当前记忆的排序乘数基准',
}
</script>

<template>
  <div>
    <header class="pagehead">
      <div>
        <h1>参数调试</h1>
        <p class="sub">拖滑块实时看检索效果变化，满意后保存到 config.json</p>
      </div>
      <button class="save-btn" :disabled="saving" @click="doSave">
        {{ saving ? '保存中…' : saved ? '已保存 ✓' : '保存配置' }}
      </button>
    </header>

    <div class="layout">
      <!-- 左侧参数面板 -->
      <aside class="panel params-panel">
        <h2 class="section-title">参数</h2>
        <div v-for="(val, key) in params" :key="key" class="slider-group">
          <div class="slider-head">
            <label :for="'slider-' + key">{{ fieldLabels[key] || key }}</label>
            <span class="val">{{ typeof params[key] === 'number' ? params[key].toFixed(2) : params[key] }}</span>
          </div>
          <input
            :id="'slider-' + key"
            v-model.number="params[key]"
            type="range"
            :min="0"
            :max="key === 'boost' ? 10 : 1"
            :step="key === 'boost' ? 0.5 : 0.05"
            class="slider"
          />
          <p class="hint">{{ fieldHints[key] || '' }}</p>
        </div>
      </aside>

      <!-- 右侧预览区 -->
      <main class="preview-area">
        <div class="query-bar">
          <input
            v-model="query"
            type="search"
            placeholder="输入查询词预览 Top-5 效果…"
            aria-label="查询词"
            class="search"
          />
        </div>

        <div v-if="loading && query" class="state">检索中…</div>
        <div v-else-if="error" class="state error" role="alert">{{ error }}</div>
        <div v-else-if="!query.trim()" class="state">输入查询词即可预览</div>
        <div v-else-if="!results.length" class="state">无匹配结果</div>
        <ul v-else class="result-list" aria-label="检索结果">
          <li v-for="(r, i) in results" :key="r.id" class="result-item">
            <div class="r-head">
              <span class="rank">{{ i + 1 }}</span>
              <span class="r-abstract">{{ r.abstract }}</span>
              <span class="r-score" :class="i === 0 ? 'top' : ''">{{ r.score.toFixed(4) }}</span>
            </div>
            <div v-if="r.fused != null" class="r-breakdown">
              匹配度={{ (r.fused ?? 0).toFixed(3) }}
              排序乘数={{ (r.boost_val ?? 0).toFixed(2) }}
              新鲜度={{ (r.recency ?? 0).toFixed(3) }}
              惩罚因子={{ (r.penalty ?? 0).toFixed(3) }}
            </div>
          </li>
        </ul>
      </main>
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
.pagehead h1 { font-size: 19px; font-weight: 600; }
.sub { color: var(--content-secondary); font-size: 13px; margin-top: 3px; }
.save-btn {
  background: var(--action-primary);
  color: #fff;
  border: none;
  padding: 8px 18px;
  border-radius: var(--radius-sm);
  font-size: 13px;
  cursor: pointer;
  transition: opacity 0.2s;
}
.save-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.save-btn:hover:not(:disabled) {
  opacity: 0.9;
}

.layout {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  gap: 20px;
  align-items: start;
}

.panel {
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-md);
  padding: 16px 20px;
  box-shadow: var(--shadow-panel);
}
.section-title {
  font-size: 13px;
  color: var(--content-secondary);
  margin-bottom: 14px;
  font-weight: 600;
}

.slider-group {
  margin-bottom: 16px;
}
.slider-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 4px;
}
.slider-head label {
  font-size: 13px;
  font-weight: 500;
}
.slider-head .val {
  font-size: 12px;
  color: var(--action-primary);
  font-weight: 600;
  tab-size: 5;
}
.slider {
  width: 100%;
  accent-color: var(--action-primary);
}
.hint {
  font-size: 11px;
  color: var(--content-muted);
  margin-top: 2px;
  line-height: 1.4;
}

.query-bar { margin-bottom: 16px; }
.search {
  width: 100%;
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  color: var(--content-primary);
  padding: 10px 14px;
  border-radius: var(--radius-sm);
  font-size: 14px;
}
.search::placeholder { color: var(--content-hint); }

.state {
  padding: 40px;
  text-align: center;
  color: var(--content-muted);
  font-size: 14px;
}
.state.error { color: var(--danger); }

.result-list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.result-item {
  background: var(--surface-panel);
  border: 1px solid var(--border-base);
  border-radius: var(--radius-md);
  padding: 14px 18px;
  box-shadow: var(--shadow-panel);
}
.r-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.rank {
  font-size: 13px;
  color: var(--content-muted);
  font-weight: 600;
  min-width: 20px;
}
.r-abstract {
  flex: 1;
  font-size: 14px;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.r-score {
  font-size: 13px;
  font-weight: 600;
  color: var(--content-secondary);
  flex-shrink: 0;
}
.r-score.top { color: var(--action-primary); }

.r-breakdown {
  margin-top: 8px;
  font-size: 12px;
  color: var(--content-muted);
  padding-left: 30px;
}

@media (max-width: 720px) {
  .layout {
    grid-template-columns: 1fr;
  }
}
</style>