<script setup>
import { ref } from 'vue'
import { submitScan, getTask } from '../api/scan.js'
import { ElMessage } from 'element-plus'

const emit = defineEmits(['done'])

const activeType = ref('skills')
const useLlm = ref(false)
const fileRef = ref(null)
const uploading = ref(false)
const steps = ref(0)   // 0=idle 1=uploading 2=scanning 3=done

const scanTypes = [
  { value: 'prompt',  label: 'Prompt 文本',  icon: 'Document',   accept: '.txt,.md',  tip: '上传包含 Prompt 的 .txt 或 .md 文件' },
  { value: 'skills',  label: 'Skills 包',    icon: 'Tools',      accept: '.zip',       tip: '上传 Agent Skills 的 ZIP 压缩包' },
  { value: 'mcp',     label: 'MCP 包',       icon: 'Connection', accept: '.zip',       tip: '上传 MCP Server 的 ZIP 压缩包（stdio 模式）' },
]

const current = () => scanTypes.find(t => t.value === activeType.value)

let pollTimer = null

async function handleUpload(file) {
  uploading.value = true
  steps.value = 1
  fileRef.value = file.raw || file
  try {
    const res = await submitScan(activeType.value, fileRef.value, useLlm.value)
    steps.value = 2
    ElMessage.success('任务已提交，扫描中…')
    poll(res.task_id)
  } catch (e) {
    ElMessage.error('提交失败：' + (e?.response?.data?.detail || e.message))
    uploading.value = false
    steps.value = 0
  }
  return false // prevent el-upload auto upload
}

function poll(taskId) {
  pollTimer = setInterval(async () => {
    try {
      const task = await getTask(taskId)
      if (task.status === 'completed' || task.status === 'failed') {
        clearInterval(pollTimer)
        uploading.value = false
        steps.value = 3
        if (task.status === 'failed') {
          ElMessage.error('扫描失败：' + task.error)
        } else {
          ElMessage.success('扫描完成！')
          emit('done', task)
        }
      }
    } catch {
      clearInterval(pollTimer)
      uploading.value = false
      steps.value = 0
      ElMessage.error('轮询状态失败')
    }
  }, 2000)
}

function reset() {
  steps.value = 0
  uploading.value = false
  fileRef.value = null
  if (pollTimer) clearInterval(pollTimer)
}
</script>

<template>
  <div class="scan-panel">
    <!-- Type selector -->
    <el-radio-group v-model="activeType" size="large" class="type-group" :disabled="uploading">
      <el-radio-button v-for="t in scanTypes" :key="t.value" :value="t.value">
        <el-icon><component :is="t.icon" /></el-icon>
        {{ t.label }}
      </el-radio-button>
    </el-radio-group>

    <!-- Upload area -->
    <el-card class="upload-card" shadow="hover">
      <template #header>
        <div class="card-head">
          <el-icon size="20"><component :is="current().icon" /></el-icon>
          <span>{{ current().label }} 安全扫描</span>
          <el-tag type="info" size="small">{{ current().tip }}</el-tag>
        </div>
      </template>

      <el-upload
        drag
        :auto-upload="false"
        :accept="current().accept"
        :limit="1"
        :disabled="uploading"
        :on-change="handleUpload"
        :show-file-list="false"
        class="uploader"
      >
        <el-icon class="el-icon--upload" size="48"><UploadFilled /></el-icon>
        <div class="el-upload__text">
          拖拽文件到此处，或 <em>点击选择文件</em>
        </div>
        <template #tip>
          <div class="el-upload__tip">接受格式：{{ current().accept }}</div>
        </template>
      </el-upload>

      <!-- LLM toggle -->
      <el-divider />
      <el-form-item label="启用 LLM 语义评估">
        <el-switch v-model="useLlm" :disabled="uploading"
          active-text="开启（需配置 API Key）" inactive-text="关闭（仅规则匹配）" />
      </el-form-item>

      <!-- Progress steps -->
      <el-steps v-if="steps > 0" :active="steps" finish-status="success" class="steps">
        <el-step title="上传" />
        <el-step title="扫描中" :icon="steps === 2 ? 'Loading' : undefined" />
        <el-step title="完成" />
      </el-steps>

      <div v-if="steps === 3" class="done-actions">
        <el-button type="success" @click="reset">再扫一次</el-button>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.scan-panel { max-width: 720px; margin: 0 auto; }
.type-group { display: flex; gap: 8px; margin-bottom: 20px; }
.card-head { display: flex; align-items: center; gap: 8px; }
.uploader { width: 100%; }
.steps { margin-top: 24px; }
.done-actions { margin-top: 16px; text-align: center; }
</style>
