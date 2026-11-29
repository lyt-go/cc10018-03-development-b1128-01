/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean | object | null
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type MeasureVersion = {
  版本号: number
  状态: string
  流速数据: string
  流向数据: string
  测量层次?: string
  测量方法?: string
  测量时间?: string
  备注说明?: string
  归档时间?: string
}

export type CurrentCandidate = {
  测量记录ID: number
  测量站点: string
  流速数据: string
  流向数据: string
  版本号: number
  测量层次: string
  测量方法: string
  测量人: string
  测量时间: string
  状态: string
}

export type InputSheet = {
  输入单编号: string
  测量记录ID: number
  测量站点: string
  流速数据: string
  流向数据: string
  版本号: number
  测量层次: string
  测量方法: string
  测量时间: string
  受理时间: string
  受理人: string
  状态: string
  作废时间?: string
}

export type InputDetail = {
  模拟记录ID: number
  模拟主题: string
  状态: string
  输入单: InputSheet | null
  输入单历史: InputSheet[]
  测量侧候选版本: MeasureVersion[]
  存在更新候选版本: boolean
}

export type SheetSubmitResult = {
  ok: boolean
  already_accepted?: boolean
  message: string
  输入单?: InputSheet
  entry?: EntryRow
}

export type StartVerdict = {
  ok: boolean
  can_proceed: boolean
  must_reselect?: boolean
  replayed?: boolean
  message: string
  输入单?: InputSheet
  采用版本号?: number
  测量侧最新版本号?: number
  存在迟到更正?: boolean
  回执编号?: string
  entry?: EntryRow
}

export type RecomputeResult = {
  ok: boolean
  message: string
  must_reselect?: boolean
  输入单?: InputSheet
  采用读数?: {
    测量记录ID: number
    测量站点: string
    流速数据: string
    流向数据: string
    版本号: number
  }
  复算结果?: string
  entry?: EntryRow
}

export type CorrectionResult = {
  ok: boolean
  message: string
  entry?: EntryRow
}

export type VersionsResult = {
  measure_id: number
  versions: MeasureVersion[]
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
