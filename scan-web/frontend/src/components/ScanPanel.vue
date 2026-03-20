<script setup>
import { ref, watch } from 'vue'
import { submitScan, submitPromptText, getTask } from '../api/scan.js'
import { ElMessage } from 'element-plus'

const emit = defineEmits(['done'])

const activeType = ref('skills')
const promptInputMode = ref('file')   // 'file' | 'text'  (仅 prompt 模式生效)
const pastedText = ref('')
const useLlm = ref(false)
const uploading = ref(false)
const steps = ref(0)   // 0=idle 1=上传 2=扫描中 3=完成

const scanTypes = [
  { value: 'prompt',  label: 'Prompt 文本',  icon: 'Document',   accept: '.txt,.md',  tip: '支持文件上传或直接粘贴文本' },
  { value: 'skills',  label: 'Skills 包',    icon: 'Tools',      accept: '.zip',       tip: '上传 Agent Skills 的 ZIP 压缩包' },
  { value: 'mcp',     label: 'MCP 包',       icon: 'Connection', accept: '.zip',       tip: '上传 MCP Server 的 ZIP 压缩包（stdio 模式）' },
]

const current = () => scanTypes.find(t => t.value === activeType.value)

// 切换扫描类型时重置状态
watch(activeType, () => { if (steps.value === 0) pastedText.value = '' })

let pollTimer = null

async function handleUpload(file) {
  if (activeType.value === 'prompt') {
    // Prompt 文件上传也是同步完成
    uploading.value = true
    steps.value = 1
    try {
      const res = await submitScan('prompt', file.raw || file, useLlm.value)
      steps.value = 3
      uploading.value = false
      ElMessage.success('扫描完成！')
      const task = await getTask(res.task_id)
      emit('done', task)
    } catch (e) {
      ElMessage.error('扫描失败：' + (e?.response?.data?.detail || e.message))
      uploading.value = false
      steps.value = 0
    }
  } else {
    await startScan(() => submitScan(activeType.value, file.raw || file, useLlm.value))
  }
  return false
}

async function handlePasteSubmit() {
  if (!pastedText.value.trim()) {
    ElMessage.warning('请先粘贴或输入 Prompt 内容')
    return
  }
  // Prompt 扫描同步完成，直接拿 task，无需轮询
  uploading.value = true
  steps.value = 1
  try {
    const res = await submitPromptText(pastedText.value, useLlm.value)
    steps.value = 3
    uploading.value = false
    ElMessage.success('扫描完成！')
    // 后端返回的 res 含 task_id，再 getTask 拿完整结构
    const task = await getTask(res.task_id)
    emit('done', task)
  } catch (e) {
    ElMessage.error('扫描失败：' + (e?.response?.data?.detail || e.message))
    uploading.value = false
    steps.value = 0
  }
}

async function startScan(submitFn) {
  uploading.value = true
  steps.value = 1
  try {
    const res = await submitFn()
    steps.value = 2
    ElMessage.success('任务已提交，扫描中…')
    poll(res.task_id)
  } catch (e) {
    ElMessage.error('提交失败：' + (e?.response?.data?.detail || e.message))
    uploading.value = false
    steps.value = 0
  }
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
  pastedText.value = ''
  if (pollTimer) clearInterval(pollTimer)
}

const charCount = () => pastedText.value.length
</script>

<template>
  <div class="scan-panel">
    <!-- 扫描类型选择 -->
    <el-radio-group v-model="activeType" size="large" class="type-group" :disabled="uploading">
      <el-radio-button v-for="t in scanTypes" :key="t.value" :value="t.value">
        <el-icon><component :is="t.icon" /></el-icon>
        {{ t.label }}
      </el-radio-button>
    </el-radio-group>

    <el-card class="upload-card" shadow="hover">
      <template #header>
        <div class="card-head">
          <el-icon size="20"><component :is="current().icon" /></el-icon>
          <span>{{ current().label }} 安全扫描</span>
          <el-tag type="info" size="small">{{ current().tip }}</el-tag>
        </div>
      </template>

      <!-- Prompt 模式：文件/粘贴双标签 -->
      <template v-if="activeType === 'prompt'">
        <el-tabs v-model="promptInputMode" :disabled="uploading" class="prompt-tabs">
          <!-- 文件上传 -->
          <el-tab-pane label="上传文件" name="file">
            <el-upload
              drag
              :auto-upload="false"
              accept=".txt,.md"
              :limit="1"
              :disabled="uploading"
              :on-change="handleUpload"
              :show-file-list="false"
              class="uploader"
            >
              <el-icon class="el-icon--upload" size="48"><UploadFilled /></el-icon>
              <div class="el-upload__text">拖拽文件到此处，或 <em>点击选择文件</em></div>
              <template #tip>
                <div class="el-upload__tip">支持 .txt / .md 格式</div>
              </template>
            </el-upload>
          </el-tab-pane>

          <!-- 粘贴文本 -->
          <el-tab-pane label="粘贴文本" name="text">
            <el-input
              v-model="pastedText"
              type="textarea"
              :rows="10"
              placeholder="将 Prompt 内容粘贴到此处…"
              :disabled="uploading"
              resize="vertical"
              class="prompt-textarea"
            />
            <div class="paste-footer">
              <span class="char-count">{{ charCount() }} 字符</span>
              <el-button
                type="primary"
                :loading="uploading"
                :disabled="!pastedText.trim()"
                @click="handlePasteSubmit"
              >
                <el-icon><Search /></el-icon>
                开始扫描
              </el-button>
            </div>
          </el-tab-pane>
        </el-tabs>
      </template>

      <!-- Skills / MCP 模式：仅文件上传 -->
      <template v-else>
        <el-upload
          drag
          :auto-upload="false"
          accept=".zip"
          :limit="1"
          :disabled="uploading"
          :on-change="handleUpload"
          :show-file-list="false"
          class="uploader"
        >
          <el-icon class="el-icon--upload" size="48"><UploadFilled /></el-icon>
          <div class="el-upload__text">拖拽文件到此处，或 <em>点击选择文件</em></div>
          <template #tip>
            <div class="el-upload__tip">接受格式：.zip</div>
          </template>
        </el-upload>
      </template>

      <!-- LLM 开关 -->
      <el-divider />
      <el-form-item label="启用 LLM 语义评估">
        <el-switch
          v-model="useLlm"
          :disabled="uploading"
          active-text="开启（需配置 API Key）"
          inactive-text="关闭（仅规则匹配）"
        />
      </el-form-item>

      <!-- 进度步骤 -->
      <el-steps v-if="steps > 0" :active="steps" finish-status="success" class="steps">
        <el-step title="上传" />
        <el-step title="扫描中" />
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
.prompt-tabs { margin-bottom: 4px; }
.prompt-textarea { width: 100%; font-family: monospace; font-size: 13px; }
.paste-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 10px;
}
.char-count { font-size: 12px; color: #999; }
.steps { margin-top: 24px; }
.done-actions { margin-top: 16px; text-align: center; }
</style>
