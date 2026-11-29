import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  CorrectionResult,
  CurrentCandidate,
  EntryRow,
  InputDetail,
  OverviewResult,
  PageResult,
  RecomputeResult,
  SheetSubmitResult,
  StartVerdict,
  VersionsResult,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ---- 模型模拟：海流选样面板、输入单、启动裁决、复算 --------------------

export async function fetchCurrentCandidates(station = ''): Promise<CurrentCandidate[]> {
  const query = new URLSearchParams(station ? { station } : {}).toString()
  const response = await request(`/api/simulation/candidates?${query}`)
  if (!response.ok) throw new Error('海流候选测量读取失败')
  const body = await response.json()
  return body.items as CurrentCandidate[]
}

export async function fetchInputDetail(simulationId: number): Promise<InputDetail> {
  const response = await request(`/api/simulation/${simulationId}/input`)
  if (!response.ok) throw new Error('模拟输入单读取失败')
  return await response.json()
}

export async function submitInputSheet(
  simulationId: number,
  measureId: number,
  operator?: string,
): Promise<SheetSubmitResult> {
  const response = await request(`/api/simulation/${simulationId}/input`, {
    method: 'POST',
    body: JSON.stringify({ measure_id: measureId, operator }),
  })
  return await response.json()
}

export async function reselectInputSheet(
  simulationId: number,
  measureId: number,
  operator?: string,
): Promise<SheetSubmitResult> {
  const response = await request(`/api/simulation/${simulationId}/input`, {
    method: 'PUT',
    body: JSON.stringify({ measure_id: measureId, operator }),
  })
  return await response.json()
}

export async function startSimulation(
  simulationId: number,
  receiptNo?: string,
): Promise<StartVerdict> {
  const response = await request(`/api/simulation/${simulationId}/start`, {
    method: 'POST',
    body: JSON.stringify({ receipt_no: receiptNo ?? null }),
  })
  return await response.json()
}

export async function recomputeSimulation(simulationId: number): Promise<RecomputeResult> {
  const response = await request(`/api/simulation/${simulationId}/recompute`, {
    method: 'POST',
    body: JSON.stringify({}),
  })
  return await response.json()
}

// ---- 海流测量：迟到更正与版本快照 --------------------------------------

export async function fetchMeasureVersions(measureId: number): Promise<VersionsResult> {
  const response = await request(`/api/current-measure/${measureId}/versions`)
  if (!response.ok) throw new Error('海流测量版本读取失败')
  return await response.json()
}

export async function submitCorrection(
  measureId: number,
  speed: string,
  direction: string,
): Promise<CorrectionResult> {
  const response = await request(`/api/current-measure/${measureId}/corrections`, {
    method: 'POST',
    body: JSON.stringify({ speed, direction }),
  })
  return await response.json()
}
