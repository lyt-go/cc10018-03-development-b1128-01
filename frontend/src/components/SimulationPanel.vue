<template>
  <section class="sim-panel" data-testid="simulation-panel">
    <header class="sim-panel-head">
      <div>
        <h3>海流选样面板</h3>
        <p class="page-desc">
          流速与流向必须取自同站同次已校验测量；受理时冻结读数与版本，迟到更正不覆盖已受理结果。
        </p>
      </div>
      <button class="btn" type="button" data-testid="refresh-panel" @click="loadAll">刷新面板</button>
    </header>

    <table class="data-table">
      <thead>
        <tr>
          <th>模拟记录</th>
          <th>状态</th>
          <th>已受理海流输入</th>
          <th>选样与运行</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="sim in simulations" :key="String(sim.id)" :data-testid="`sim-row-${sim.id}`">
          <td>{{ sim['模拟主题'] }}（#{{ sim.id }}）</td>
          <td>{{ sim.status }}</td>
          <td>
            <template v-if="sheetOf(sim)">
              <strong>{{ sheetOf(sim)?.['输入单编号'] }}</strong>
              <span class="sheet-line">
                {{ sheetOf(sim)?.['测量站点'] }} v{{ sheetOf(sim)?.['版本号'] }}｜
                流速 {{ sheetOf(sim)?.['流速数据'] }}｜流向 {{ sheetOf(sim)?.['流向数据'] }}
              </span>
            </template>
            <span v-else class="muted-text">未受理输入单</span>
          </td>
          <td class="row-actions">
            <button class="link" type="button" :data-testid="`open-select-${sim.id}`" @click="openSelect(sim)">
              选样提交
            </button>
            <button class="link" type="button" :data-testid="`open-detail-${sim.id}`" @click="openDetail(sim)">
              输入单详情
            </button>
            <button class="link" type="button" :data-testid="`start-${sim.id}`" @click="onStart(sim, false)">
              开始模拟
            </button>
            <button class="link" type="button" :data-testid="`replay-${sim.id}`" @click="onStart(sim, true)">
              回执重放
            </button>
            <button class="link" type="button" :data-testid="`recompute-${sim.id}`" @click="onRecompute(sim)">
              验证复算
            </button>
          </td>
        </tr>
      </tbody>
    </table>

    <p v-if="panelMessage" class="panel-message" :class="panelOk ? 'ok-text' : 'error-text'">
      {{ panelMessage }}
    </p>

    <!-- 选样弹窗 -->
    <div v-if="selectOpen" class="modal-backdrop" data-testid="select-modal">
      <div class="modal modal-wide">
        <h3>为「{{ activeSim?.['模拟主题'] }}」选择海流测量</h3>
        <form class="filter-bar" @submit.prevent="loadCandidates">
          <label class="filter-item">
            <span>按站点筛选</span>
            <input v-model="stationFilter" data-testid="station-filter" placeholder="如：黄海" />
          </label>
          <button class="btn" type="submit">筛选</button>
        </form>
        <p v-if="!candidates.length" class="muted-text">没有已校验且流速流向齐全的海流测量可选。</p>
        <table v-else class="data-table candidate-table">
          <thead>
            <tr>
              <th>选择</th><th>测量站点</th><th>流速</th><th>流向</th><th>版本</th><th>层次/方法</th><th>测量时间</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="candidate in candidates" :key="String(candidate['测量记录ID'])">
              <td>
                <input
                  v-model="pickedMeasureId"
                  type="radio"
                  name="candidate"
                  :value="candidate['测量记录ID']"
                  :data-testid="`pick-${candidate['测量记录ID']}`"
                />
              </td>
              <td>{{ candidate['测量站点'] }}</td>
              <td>{{ candidate['流速数据'] }}</td>
              <td>{{ candidate['流向数据'] }}</td>
              <td>v{{ candidate['版本号'] }}</td>
              <td>{{ candidate['测量层次'] }} / {{ candidate['测量方法'] }}</td>
              <td>{{ candidate['测量时间'] }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="selectError" class="error-text">{{ selectError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="selectOpen = false">取消</button>
          <button class="btn primary" type="button" data-testid="confirm-select" :disabled="!pickedMeasureId" @click="onSubmitSelection(false)">
            提交输入单
          </button>
          <button class="btn" type="button" data-testid="confirm-reselect" :disabled="!pickedMeasureId" @click="onSubmitSelection(true)">
            重新选样（作废旧单）
          </button>
        </div>
      </div>
    </div>

    <!-- 输入单详情弹窗：启动失败/中断后重开仍可查看已采用向量 -->
    <div v-if="detailOpen" class="modal-backdrop" data-testid="detail-modal">
      <div class="modal modal-wide">
        <h3>输入单详情：{{ detail?.['模拟主题'] }}</h3>
        <div v-if="detail?.['存在更新候选版本']" class="warn-banner" data-testid="newer-warning">
          该测量已有迟到更正候选版本；本轮模拟仍按已受理 v{{ detail['输入单']?.['版本号'] }}
          的冻结流速/流向运行与复算，如需采用新版本请先等候选版本校验通过后重新选样。
        </div>
        <template v-if="detail?.['输入单']">
          <dl class="sheet-detail">
            <dt>输入单编号</dt><dd>{{ detail['输入单']['输入单编号'] }}</dd>
            <dt>测量站点</dt><dd>{{ detail['输入单']['测量站点'] }}</dd>
            <dt>流速（已采用）</dt><dd>{{ detail['输入单']['流速数据'] }}</dd>
            <dt>流向（已采用）</dt><dd>{{ detail['输入单']['流向数据'] }}</dd>
            <dt>采用版本</dt><dd>v{{ detail['输入单']['版本号'] }}</dd>
            <dt>受理时间</dt><dd>{{ detail['输入单']['受理时间'] }}</dd>
            <dt>单据状态</dt><dd>{{ detail['输入单']['状态'] }}</dd>
          </dl>
          <h4>测量侧候选版本</h4>
          <table class="data-table">
            <thead><tr><th>版本</th><th>流速</th><th>流向</th><th>状态</th></tr></thead>
            <tbody>
              <tr v-for="version in detail['测量侧候选版本']" :key="String(version['版本号'])">
                <td>v{{ version['版本号'] }}</td>
                <td>{{ version['流速数据'] }}</td>
                <td>{{ version['流向数据'] }}</td>
                <td>{{ version['状态'] }}</td>
              </tr>
            </tbody>
          </table>
        </template>
        <p v-else class="muted-text">本轮尚未受理输入单，请先选样。</p>
        <h4 v-if="detail?.['输入单历史'].length">历史输入单（已作废）</h4>
        <table v-if="detail?.['输入单历史'].length" class="data-table">
          <thead><tr><th>编号</th><th>站点</th><th>流速</th><th>流向</th><th>版本</th><th>作废时间</th></tr></thead>
          <tbody>
            <tr v-for="old in detail['输入单历史']" :key="old['输入单编号']">
              <td>{{ old['输入单编号'] }}</td>
              <td>{{ old['测量站点'] }}</td>
              <td>{{ old['流速数据'] }}</td>
              <td>{{ old['流向数据'] }}</td>
              <td>v{{ old['版本号'] }}</td>
              <td>{{ old['作废时间'] }}</td>
            </tr>
          </tbody>
        </table>
        <div class="page-actions">
          <button class="btn primary" type="button" @click="detailOpen = false">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  fetchCurrentCandidates,
  fetchInputDetail,
  listEntries,
  recomputeSimulation,
  reselectInputSheet,
  startSimulation,
  submitInputSheet,
} from '@/api/backend-service'
import type {
  CurrentCandidate,
  EntryRow,
  InputDetail,
  InputSheet,
  RecomputeResult,
  StartVerdict,
} from '@/data/types'

const props = defineProps<{ reload: () => Promise<void> }>()

const simulations = ref<EntryRow[]>([])
const candidates = ref<CurrentCandidate[]>([])
const panelMessage = ref('')
const panelOk = ref(true)

const selectOpen = ref(false)
const detailOpen = ref(false)
const activeSim = ref<EntryRow | null>(null)
const pickedMeasureId = ref<number | null>(null)
const stationFilter = ref('')
const selectError = ref('')
const detail = ref<InputDetail | null>(null)

function sheetOf(sim: EntryRow): InputSheet | null {
  const sheet = sim['海流输入单']
  return sheet ? (sheet as InputSheet) : null
}

function flash(message: string, ok = true) {
  panelMessage.value = message
  panelOk.value = ok
}

async function loadAll() {
  const page = await listEntries('model_simulation', {})
  simulations.value = page.items
  await loadCandidates()
}

async function loadCandidates() {
  candidates.value = await fetchCurrentCandidates(stationFilter.value.trim())
}

async function openSelect(sim: EntryRow) {
  activeSim.value = sim
  pickedMeasureId.value = null
  selectError.value = ''
  selectOpen.value = true
  await loadCandidates()
}

async function openDetail(sim: EntryRow) {
  activeSim.value = sim
  detail.value = await fetchInputDetail(Number(sim.id))
  detailOpen.value = true
}

async function onSubmitSelection(reselect: boolean) {
  if (!activeSim.value || pickedMeasureId.value === null) return
  selectError.value = ''
  const simId = Number(activeSim.value.id)
  const result = reselect
    ? await reselectInputSheet(simId, pickedMeasureId.value)
    : await submitInputSheet(simId, pickedMeasureId.value)
  if (!result.ok) {
    selectError.value = result.message
    return
  }
  flash(result.message, true)
  selectOpen.value = false
  await loadAll()
  await props.reload()
}

async function onStart(sim: EntryRow, replay: boolean) {
  const sheet = sheetOf(sim)
  const receiptNo = replay ? sheet?.['输入单编号'] : undefined
  if (replay && !sheet) {
    flash('该轮模拟没有已受理输入单，无法按回执重放，请先选样。', false)
    return
  }
  const verdict: StartVerdict = await startSimulation(Number(sim.id), receiptNo)
  if (verdict.ok) {
    flash(verdict.message, true)
  } else {
    flash(verdict.message, false)
    if (verdict.must_reselect) {
      await openSelect(sim)
    }
  }
  await loadAll()
  await props.reload()
}

async function onRecompute(sim: EntryRow) {
  const result: RecomputeResult = await recomputeSimulation(Number(sim.id))
  if (!result.ok) {
    flash(result.message, false)
    if (result.must_reselect) await openSelect(sim)
    return
  }
  const reading = result['采用读数']
  flash(
    `${result.message}｜采用 ${reading?.['测量站点']} v${reading?.['版本号']}：` +
      `流速 ${reading?.['流速数据']}、流向 ${reading?.['流向数据']}｜${result['复算结果']}`,
    true,
  )
}

onMounted(loadAll)
</script>
