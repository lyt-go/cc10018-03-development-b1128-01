<template>
  <section class="sim-panel" data-testid="current-panel">
    <header class="sim-panel-head">
      <div>
        <h3>海流测量版本管理</h3>
        <p class="page-desc">
          迟到更正会把原流速、流向整体归档为历史版本（流向按原记录保存，不做反向折算），
          新版本回到「已测量」，重新校验通过后才能进入模拟选样。
        </p>
      </div>
    </header>

    <p v-if="panelMessage" class="panel-message" :class="panelOk ? 'ok-text' : 'error-text'">
      {{ panelMessage }}
    </p>

    <div v-if="correctOpen" class="modal-backdrop" data-testid="correction-modal">
      <form class="modal" @submit.prevent="submitCorrectionForm">
        <h3>海流数据 #{{ activeRow?.id }} 迟到更正</h3>
        <p class="muted-text">
          当前版本 v{{ activeRow?.['版本号'] ?? 1 }}：
          流速 {{ activeRow?.['流速数据'] }}，流向 {{ activeRow?.['流向数据'] }}
        </p>
        <label class="create-field">
          <span>更正后流速数据（必填）</span>
          <input v-model="newSpeed" data-testid="correction-speed" required placeholder="如：0.40" />
        </label>
        <label class="create-field">
          <span>更正后流向数据（必填，按原记录文字保存）</span>
          <input v-model="newDirection" data-testid="correction-direction" required placeholder="如：东偏北10°" />
        </label>
        <p v-if="formError" class="error-text">{{ formError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="correctOpen = false">取消</button>
          <button class="btn primary" type="submit" data-testid="submit-correction">提交迟到更正</button>
        </div>
      </form>
    </div>

    <div v-if="versionOpen" class="modal-backdrop" data-testid="version-modal">
      <div class="modal modal-wide">
        <h3>海流数据 #{{ activeRow?.id }} 版本快照</h3>
        <table class="data-table">
          <thead>
            <tr><th>版本</th><th>状态</th><th>流速</th><th>流向</th><th>测量时间</th><th>归档时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="version in versions" :key="String(version['版本号'])">
              <td>v{{ version['版本号'] }}</td>
              <td>{{ version['状态'] }}</td>
              <td>{{ version['流速数据'] }}</td>
              <td>{{ version['流向数据'] }}</td>
              <td>{{ version['测量时间'] ?? '—' }}</td>
              <td>{{ version['归档时间'] ?? '当前版本' }}</td>
            </tr>
          </tbody>
        </table>
        <div class="page-actions">
          <button class="btn primary" type="button" @click="versionOpen = false">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { ref } from 'vue'

import { fetchMeasureVersions, submitCorrection } from '@/api/backend-service'
import type { EntryRow, MeasureVersion } from '@/data/types'

const props = defineProps<{ rows: EntryRow[]; reload: () => Promise<void> }>()

const correctOpen = ref(false)
const versionOpen = ref(false)
const activeRow = ref<EntryRow | null>(null)
const newSpeed = ref('')
const newDirection = ref('')
const formError = ref('')
const versions = ref<MeasureVersion[]>([])
const panelMessage = ref('')
const panelOk = ref(true)

defineExpose({
  openCorrection: (row: EntryRow) => {
    activeRow.value = row
    newSpeed.value = ''
    newDirection.value = ''
    formError.value = ''
    correctOpen.value = true
  },
  openVersions: async (row: EntryRow) => {
    activeRow.value = row
    const body = await fetchMeasureVersions(Number(row.id))
    versions.value = body.versions
    versionOpen.value = true
  },
})

async function submitCorrectionForm() {
  if (!activeRow.value) return
  formError.value = ''
  const speed = newSpeed.value.trim()
  const direction = newDirection.value.trim()
  if (!speed || !direction) {
    formError.value = '流速与流向必须同时填写'
    return
  }
  const result = await submitCorrection(Number(activeRow.value.id), speed, direction)
  if (!result.ok) {
    formError.value = result.message
    return
  }
  panelMessage.value = result.message
  panelOk.value = true
  correctOpen.value = false
  await props.reload()
}
</script>
