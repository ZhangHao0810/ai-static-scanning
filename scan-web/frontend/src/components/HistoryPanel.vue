<script setup>
import { ref, onMounted, defineExpose } from 'vue'
import { listTasks } from '../api/scan.js'
import { ElMessage } from 'element-plus'

const emit = defineEmits(['view'])
const tasks = ref([])
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    tasks.value = await listTasks()
  } catch {
    ElMessage.error('加载历史记录失败')
  } finally {
    loading.value = false
  }
}

onMounted(load)
defineExpose({ load })

function statusType(s) {
  return { pending: 'info', running: 'warning', completed: 'success', failed: 'danger' }[s] || ''
}
</script>

<template>
  <div>
    <div style="display:flex;justify-content:flex-end;margin-bottom:12px">
      <el-button :icon="'Refresh'" @click="load" :loading="loading">刷新</el-button>
    </div>
    <el-table :data="tasks" v-loading="loading" stripe>
      <el-table-column prop="task_id" label="任务 ID" width="280">
        <template #default="{ row }">
          <el-text truncated>{{ row.task_id }}</el-text>
        </template>
      </el-table-column>
      <el-table-column prop="scan_type" label="类型" width="90">
        <template #default="{ row }">
          <el-tag size="small">{{ row.scan_type?.toUpperCase() }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="filename" label="文件名" min-width="160" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="statusType(row.status)" size="small">{{ row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="提交时间" width="170">
        <template #default="{ row }">{{ row.created_at?.slice(0,19).replace('T',' ') }}</template>
      </el-table-column>
      <el-table-column label="操作" width="100">
        <template #default="{ row }">
          <el-button
            size="small"
            type="primary"
            link
            :disabled="row.status !== 'completed'"
            @click="emit('view', row)"
          >查看报告</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>
