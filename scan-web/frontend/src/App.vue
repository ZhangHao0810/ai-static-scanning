<script setup>
import { ref, watch } from 'vue'
import ScanPanel from './components/ScanPanel.vue'
import ReportView from './components/ReportView.vue'
import HistoryPanel from './components/HistoryPanel.vue'

const activeTab = ref('scan')
const currentTask = ref(null)
const historyRef = ref(null)

function onScanDone(task) {
  currentTask.value = task
  activeTab.value = 'report'
}

watch(activeTab, (tab) => {
  if (tab === 'history') historyRef.value?.load()
})
</script>

<template>
  <el-container class="app-container">
    <el-header class="app-header">
      <div class="header-inner">
        <el-icon size="24" color="#fff"><Shield /></el-icon>
        <span class="title">中孚AI 安全静态扫描平台</span>
        <span class="subtitle">Powered by Nova Proximity</span>
      </div>
    </el-header>

    <el-main>
      <el-tabs v-model="activeTab" type="border-card" class="main-tabs">
        <el-tab-pane label="扫描" name="scan">
          <ScanPanel @done="onScanDone" />
        </el-tab-pane>
        <el-tab-pane label="扫描报告" name="report" :disabled="!currentTask">
          <ReportView v-if="currentTask" :task="currentTask" />
          <el-empty v-else description="请先提交一次扫描" />
        </el-tab-pane>
        <el-tab-pane label="历史记录" name="history">
          <HistoryPanel ref="historyRef" @view="t => { currentTask = t; activeTab = 'report' }" />
        </el-tab-pane>
      </el-tabs>
    </el-main>
  </el-container>
</template>

<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: #f4f6fb; font-family: 'PingFang SC', 'Microsoft YaHei', sans-serif; }

.app-container { min-height: 100vh; }

.app-header {
  background: linear-gradient(135deg, #1a1f3e 0%, #2d3561 100%);
  display: flex;
  align-items: center;
  padding: 0 24px;
  height: 60px;
}
.header-inner { display: flex; align-items: center; gap: 12px; }
.title { color: #fff; font-size: 18px; font-weight: 700; }
.subtitle { color: rgba(255,255,255,0.5); font-size: 12px; margin-left: 8px; }

.main-tabs { margin: 16px; }
</style>
