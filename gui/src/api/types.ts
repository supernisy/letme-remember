// letme-remember GUI 数据类型定义（对齐后端 gui_server.py 的 JSON API）

/** 记忆条目（/api/memories、/api/overview 返回的记忆结构） */
export interface Memory {
  id: string
  name: string
  abstract: string
  type: 'semantic' | 'episodic' | 'procedural'
  boost: number
  created: string
  updated: string
  valid_from: string | null
  invalid_at: string | null
  superseded_by: string | null
  author: string
  provenance: string | null
}

/** 健康四维（/api/overview 的 health 字段） */
export interface HealthDimension {
  score: number | null
  [key: string]: unknown
}

/** 总览（/api/overview） */
export interface Overview {
  total: number
  type_count: Record<string, number>
  superseded: number
  has_provenance: number
  has_boost: number
  files: { store: number; archive: number }
  authors: { name: string; n: number }[]
  vector: { indexed?: number; dim?: number; [k: string]: unknown }
  embedding: { enabled: boolean; model: string }
  serve_state: string
  health: Record<string, HealthDimension>
}

/** 系统状态（/api/status） */
export interface Status {
  serve_state: string
  embedding: { enabled: boolean; model: string }
  vector: { indexed?: number; dim?: number; [k: string]: unknown }
  data_dir: string
  files: { store: number; archive: number }
}

/** 记忆列表（/api/memories） */
export interface MemoryList {
  total: number
  items: Memory[]
}

/** 记忆详情（/api/memory/{id}） */
export interface MemoryDetail {
  id: string
  meta: Record<string, string>
  conclusion: string
  reason: string
  access: { count: number; last_at: string }
  path: string
}

/** 健康诊断条目（/api/health） */
export interface HealthIssue {
  id: string
  name: string
  type: string
  abstract: string
  flags: string[]
  access_count: number
  last_accessed: string
  stale_days: number | null
  has_provenance: boolean
}

/** 参数预览请求体 */
export interface PreviewRequest {
  query: string
  injection_budget_bytes?: number
  max_results?: number
  recency_half_life_days?: number
  semantic_mix?: number
  supersede_penalty?: number
  expired_penalty?: number
  access_gain?: number
  importance_link?: number
  boost_norm?: number
  app_audience_bonus?: number
  app_scenario_bonus?: number
  llm_enabled?: boolean
  llm_model?: string
}

/** 参数面板当前生效值 */
export interface SettingsSnapshot {
  injection_budget_bytes: number
  max_results: number
  recency_half_life_days: number
  semantic_mix: number
  supersede_penalty: number
  expired_penalty: number
  access_gain: number
  importance_link: number
  llm_enabled: boolean
  llm_model: string
  llm_key_set?: boolean
}

/** 参数预览单条结果 */
export interface PreviewResultItem {
  id: string
  abstract: string
  score: number
  fused?: number
  boost_val?: number
  recency?: number
  penalty?: number
}

/** 参数预览响应 */
export interface PreviewResponse {
  query: string
  results: PreviewResultItem[]
}

/** 批量归档响应 */
export interface BatchArchiveResponse {
  archived: number
  failed: number
  errors: { id: string; error: string }[]
  snapshot: string
}

/** SLO 指标（/api/slo） */
export interface SloMetrics {
  total: number
  coverage: number
  freshness: number
  recent_access: number
  distill_success_rate: number | null
  distill_total: number
  distill_stored: number
}

/** Trace 记录（/api/trace） */
export interface TraceRecord {
  trace_id: string
  source_file: string
  chunk_range: string | null
  llm_model: string | null
  llm_temperature: number | null
  stored_memory_id: string | null
  created_at: string
}

/** Trace 响应 */
export interface TraceResponse {
  trace_total: number
  recent: TraceRecord[]
  top_queries: { id: string; count: number }[]
}
