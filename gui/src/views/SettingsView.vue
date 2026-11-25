<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { previewSettings, saveSettings, fetchSettings } from '@/api'
import type { PreviewResultItem } from '@/api/types'

const params = ref({
  injection_budget_bytes: 8192,
  max_results: 20,
  recency_half_life_days: 90,
  supersede_penalty: 0.5,
  expired_penalty: 0.1,
  semantic_mix: 0.5,
  access_gain: 0.2,
  importance_link: 0.5,
  boost_norm: 1.0,
  app_audience_bonus: 1.15,
  app_scenario_bonus: 1.1,
  llm_enabled: false,
  llm_model: '',
})

type ParamKey = keyof typeof params.value

interface FieldSpec {
  key: ParamKey
  label: string
  hint: string
  kind: 'number' | 'slider' | 'switch' | 'select'
  min?: number
  max?: number
  step?: number
  unit?: string
  options?: { label: string; value: string }[]
}

const fields: FieldSpec[] = [
  {
    key: 'injection_budget_bytes',
    label: '注入预算上限',
    hint: '一次注入给模型上下文的记忆正文上限，超出按分数截断',
    kind: 'number',
    min: 256,
    max: 65536,
    step: 512,
    unit: '字节',
  },
  {
    key: 'max_results',
    label: '最大召回数',
    hint: '单次检索默认返回的条目上限',
    kind: 'number',
    min: 1,
    max: 200,
    step: 1,
    unit: '条',
  },
  {
    key: 'recency_half_life_days',
    label: '新鲜度半衰期',
    hint: '新鲜度衰减到一半所需天数；越大越偏向近期记忆',
    kind: 'slider',
    min: 7,
    max: 365,
    step: 1,
    unit: '天',
  },
  {
    key: 'supersede_penalty',
    label: '被取代降权系数',
    hint: '已有新版的旧条目在排序里的惩罚系数（越小压得越狠）',
    kind: 'slider',
    min: 0,
    max: 1,
    step: 0.05,
  },
  {
    key: 'expired_penalty',
    label: '过期降权系数',
    hint: '已失效条目在排序里的惩罚系数（不硬排除，只降权）',
    kind: 'slider',
    min: 0,
    max: 1,
    step: 0.05,
  },
  {
    key: 'semantic_mix',
    label: '语义关键词混合比',
    hint: '关键词与语义的权重分配。0=纯关键词，1=纯语义',
    kind: 'slider',
    min: 0,
    max: 1,
    step: 0.05,
  },
  {
    key: 'access_gain',
    label: '访问热度增益',
    hint: '被反复取用的条目排序上浮幅度（随访问次数对数增长）',
    kind: 'slider',
    min: 0,
    max: 1,
    step: 0.02,
  },
  {
    key: 'importance_link',
    label: '重要度联动强度',
    hint: '重要度对新鲜度的拉伸强度。0=关闭联动，回到固定半衰期',
    kind: 'slider',
    min: 0,
    max: 1,
    step: 0.05,
  },
  {
    key: 'boost_norm',
    label: '排序乘数基准',
    hint: '联动计算里的中性基准；条目乘数等于该值时不拉伸半衰期',
    kind: 'slider',
    min: 0.2,
    max: 5,
    step: 0.1,
  },
  {
    key: 'app_audience_bonus',
    label: '适用人群加成',
    hint: '查询命中条目的适用人群时，分数上浮倍率（1=不加成）',
    kind: 'slider',
    min: 1,
    max: 2,
    step: 0.01,
  },
  {
    key: 'app_scenario_bonus',
    label: '适用场景加成',
    hint: '查询命中条目的适用场景时，分数上浮倍率（1=不加成）',
    kind: 'slider',
    min: 1,
    max: 2,
    step: 0.01,
  },
  {
    key: 'llm_enabled',
    label: '启用大模型蒸馏',
    hint: '开启后批量蒸馏走模型软判断；关闭时只用确定性规则',
    kind: 'switch',
  },
  {
    key: 'llm_model',
    label: '模型选择',
    hint: '蒸馏使用的大模型；留空则沿用配置文件里的值',
    kind: 'select',
    options: [
      { label: '不指定（沿用配置）', value: '' },
      { label: 'gpt-4o-mini', value: 'gpt-4o-mini' },
      { label: 'deepseek-chat', value: 'deepseek-chat' },
      { label: 'qwen-plus', value: 'qwen-plus' },
      { label: 'glm-4-air', value: 'glm-4-air' },
    ],
  },
]

const query = ref('')
const loading = ref(false)
const error = ref('')
const results = ref<PreviewResultItem[]>([])
const saving = ref(false)
const saved = ref(false)
const keyConfigured = ref(false)

/** 模型下拉：预置常用模型 + 当前配置里的模型（避免把已配的值显示成空） */
const modelOptions = computed(() => {
  const preset = fields.find(f => f.key === 'llm_model')?.options ?? []
  const current = params.value.llm_model
  if (!current || preset.some(o => o.value === current)) return preset
  return [...preset, { label: `${current}（当前配置）`, value: current }]
})

let timer: ReturnType<typeof setTimeout> | null = null

function numValue(key: ParamKey): number {
  return Number(params.value[key] ?? 0)
}

function boolValue(key: ParamKey): boolean {
  return Boolean(params.value[key])
}

function strValue(key: ParamKey): string {
  return String(params.value[key] ?? '')
}

function setNumber(key: ParamKey, event: Event) {
  const raw = (event.target as HTMLInputElement).value
  const target = params.value as Record<string, unknown>
  target[key] = raw === '' ? 0 : Number(raw)
}

function setText(key: ParamKey, event: Event) {
  const target = params.value as Record<string, unknown>
  target[key] = (event.target as HTMLInputElement | HTMLSelectElement).value
}

function setFlip(key: ParamKey, event: Event) {
  const target = params.value as Record<string, unknown>
  target[key] = (event.target as HTMLInputElement).checked
}

function display(spec: FieldSpec, value: unknown) {
  if (typeof value !== 'number') return String(value ?? '')
  const text = spec.step && spec.step < 1 ? value.toFixed(2) : String(Math.round(value))
  return spec.unit ? `${text} ${spec.unit}` : text
}

async function loadCurrent() {
  try {
    const res = await fetchSettings()
    const s = res.settings
    for (const spec of fields) {
      const value = (s as Record<string, unknown>)[spec.key]
      if (value !== undefined && value !== null) {
        (params.value as Record<string, unknown>)[spec.key] = value
      }
    }
    keyConfigured.value = Boolean(s.llm_key_set)
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  }
}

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
    const res = await saveSettings({ ...params.value })
    saved.value = true
    if (res.errors && res.errors.length) error.value = res.errors.join('；')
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

onMounted(loadCurrent)
</script>

<template>
  <div>
    <header class="pagehead">
      <div>
        <h1>参数调试</h1>
        <p class="sub">调参数实时看检索效果变化，满意后保存到 config.json</p>
      </div>
      <button class="save-btn" :disabled="saving" @click="doSave">
        {{ saving ? '保存中…' : saved ? '已保存 ✓' : '保存配置' }}
      </button>
    </header>

    <div class="layout">
      <!-- 左侧参数面板 -->
      <aside class="panel params-panel" aria-label="检索参数">
        <h2 class="section-title">参数（共 {{ fields.length }} 项）</h2>

        <div v-for="spec in fields" :key="spec.key" class="field">
          <div class="field-head">
            <label :for="'field-' + spec.key">{{ spec.label }}</label>
            <span class="val">{{ display(spec, params[spec.key]) }}</span>
          </div>

          <input
            v-if="spec.kind === 'slider'"
            :id="'field-' + spec.key"
            :value="numValue(spec.key)"
            type="range"
            :min="spec.min"
            :max="spec.max"
            :step="spec.step"
            :aria-label="spec.label"
            class="slider"
            @input="setNumber(spec.key, $event)"
          />

          <input
            v-else-if="spec.kind === 'number'"
            :id="'field-' + spec.key"
            :value="numValue(spec.key)"
            type="number"
            :min="spec.min"
            :max="spec.max"
            :step="spec.step"
            :aria-label="spec.label"
            class="num"
            @input="setNumber(spec.key, $event)"
          />

          <label v-else-if="spec.kind === 'switch'" class="switch-row">
            <input
              :id="'field-' + spec.key"
              :checked="boolValue(spec.key)"
              type="checkbox"
              :aria-label="spec.label"
              class="switch"
              @change="setFlip(spec.key, $event)"
            />
            <span class="switch-text">{{ boolValue(spec.key) ? '已启用' : '已关闭' }}</span>
          </label>

          <select
            v-else
            :id="'field-' + spec.key"
            :value="strValue(spec.key)"
            :aria-label="spec.label"
            class="select"
            @change="setText(spec.key, $event)"
          >
            <option v-for="opt in modelOptions" :key="opt.value" :value="opt.value">
              {{ opt.label }}
            </option>
          </select>

          <p class="hint">{{ spec.hint }}</p>
          <p v-if="spec.key === 'llm_model' && !keyConfigured" class="hint warn">
            当前未配置模型密钥，选择模型不会生效
          </p>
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
  grid-template-columns: 300px minmax(0, 1fr);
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

.field {
  margin-bottom: 16px;
}
.field-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 4px;
}
.field-head label {
  font-size: 13px;
  font-weight: 500;
}
.field-head .val {
  font-size: 12px;
  color: var(--action-primary);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.slider {
  width: 100%;
  accent-color: var(--action-primary);
}
.num,
.select {
  width: 100%;
  background: var(--surface-panel-2);
  border: 1px solid var(--border-base);
  color: var(--content-primary);
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  font-size: 13px;
}
.switch-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.switch {
  width: 16px;
  height: 16px;
  accent-color: var(--action-primary);
}
.switch-text {
  font-size: 12px;
  color: var(--content-secondary);
}
.hint {
  font-size: 11px;
  color: var(--content-muted);
  margin-top: 2px;
  line-height: 1.4;
}
.hint.warn { color: var(--danger); }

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
