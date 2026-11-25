// letme-remember GUI API 层：封装后端读写 JSON API

import type { MemoryDetail, MemoryList, Overview, Status, HealthIssue, PreviewRequest, PreviewResponse, BatchArchiveResponse, SloMetrics, TraceResponse, SettingsSnapshot } from './types'

const BASE = '' // 同源；dev 模式由 vite proxy 转发 /api

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) {
    throw new Error(`请求失败：${res.status} ${res.statusText}（${path}）`)
  }
  return res.json() as Promise<T>
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    throw new Error(`请求失败：${res.status} ${res.statusText}（${path}）`)
  }
  return res.json() as Promise<T>
}

export function fetchOverview(): Promise<Overview> {
  return get<Overview>('/api/overview')
}

export function fetchStatus(): Promise<Status> {
  return get<Status>('/api/status')
}

export function fetchMemories(params: {
  q?: string
  type?: string
  sup?: boolean
  limit?: number
  offset?: number
} = {}): Promise<MemoryList> {
  const qs = new URLSearchParams()
  if (params.q) qs.set('q', params.q)
  if (params.type) qs.set('type', params.type)
  if (params.sup) qs.set('sup', '1')
  if (params.limit != null) qs.set('limit', String(params.limit))
  if (params.offset != null) qs.set('offset', String(params.offset))
  const query = qs.toString()
  return get<MemoryList>(`/api/memories${query ? `?${query}` : ''}`)
}

export function fetchMemoryDetail(id: string): Promise<MemoryDetail> {
  return get<MemoryDetail>(`/api/memory/${encodeURIComponent(id)}`)
}

export function fetchHealth(): Promise<{ issues: HealthIssue[] }> {
  return get<{ issues: HealthIssue[] }>('/api/health')
}

// ── 写操作 ──

export function previewSettings(req: PreviewRequest): Promise<PreviewResponse> {
  return post<PreviewResponse>('/api/settings/preview', req)
}

export function batchArchive(entry_ids: string[]): Promise<BatchArchiveResponse> {
  return post<BatchArchiveResponse>('/api/batch/archive', { entry_ids })
}

export function saveSettings(updates: Record<string, number | boolean | string>): Promise<{ saved: Record<string, unknown>; path: string; errors?: string[] }> {
  return post<{ saved: Record<string, unknown>; path: string; errors?: string[] }>('/api/settings/save', updates)
}

export function fetchSettings(): Promise<{ settings: SettingsSnapshot }> {
  return get<{ settings: SettingsSnapshot }>('/api/settings')
}

export function fetchSlo(): Promise<SloMetrics> {
  return get<SloMetrics>('/api/slo')
}

export function fetchTrace(limit = 10, days = 30): Promise<TraceResponse> {
  return get<TraceResponse>(`/api/trace?limit=${limit}&days=${days}`)
}
