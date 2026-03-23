<script setup>
import { computed } from 'vue'

const props = defineProps({ task: Object })

const report = computed(() => props.task?.result?.report)
const scanResults = computed(() => report.value?.scan_results)
const novaAnalysis = computed(() => report.value?.nova_analysis)
const scanType = computed(() => props.task?.result?.scan_type || props.task?.scan_type)

// Prompt 扫描专属字段
const isPrompt = computed(() => scanType.value === 'prompt')
const promptFindings = computed(() => report.value?.findings || [])
const promptSummary = computed(() => report.value?.summary || {})
const promptRisk = computed(() => report.value?.overall_risk || 'safe')

// Compute overall risk from nova analysis
const riskSummary = computed(() => {
  const na = novaAnalysis.value
  if (!na) return null

  let findings = []

  // Skills/MCP 格式：{ analysis_results: [{ nova_evaluation, source, type, ... }] }
  if (na.analysis_results) {
    findings = na.analysis_results
      .filter(item => item.nova_evaluation?.matched)
      .map(item => {
        const ev = item.nova_evaluation
        const kws = Object.keys(ev?.matching_keywords || {}).join('、') || '语义匹配'
        return {
          rule_name: ev?.rule_name || '未知规则',
          severity: 'high',
          level: 'high',
          description: `来源：${item.source}（${item.type}）`,
          match: kws,
          matched_rules: ev?.matched_rules || [],
          remediation: '请检查该 Skill 的指令内容，确认是否包含数据外泄或注入风险。',
        }
      })
  } else if (Array.isArray(na)) {
    // Prompt NOVA 格式：直接 findings 数组
    findings = na.flatMap(item => item.findings || [])
  } else if (na.findings) {
    findings = na.findings
  }

  const high   = findings.filter(f => (f.severity || f.level || '').toLowerCase() === 'high').length
  const medium = findings.filter(f => (f.severity || f.level || '').toLowerCase() === 'medium').length
  const low    = findings.filter(f => (f.severity || f.level || '').toLowerCase() === 'low').length
  const info   = findings.length - high - medium - low
  return { high, medium, low, info, total: findings.length, findings }
})

// Skills scan: security_flags
const securityFlags = computed(() => scanResults.value?.security_flags || [])
const skills = computed(() => scanResults.value?.skills || [])

// MCP scan: tools/prompts/meta
const tools = computed(() => scanResults.value?.tools || [])
const prompts = computed(() => scanResults.value?.prompts || [])
const mcpMeta = computed(() => {
  const sr = scanResults.value
  if (!sr || !sr.protocol_version) return null
  return {
    protocol_version: sr.protocol_version,
    capabilities: sr.capabilities || {},
    endpoints: sr.endpoints || [],
    transport_types: sr.transport_types || [],
  }
})

function severityType(sev) {
  const s = (sev || '').toLowerCase()
  if (s === 'high' || s === 'critical') return 'danger'
  if (s === 'medium') return 'warning'
  if (s === 'low') return 'info'
  return ''
}

function downloadJson() {
  const blob = new Blob([JSON.stringify(report.value, null, 2)], { type: 'application/json' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `scan_report_${props.task.task_id.slice(0, 8)}.json`
  a.click()
}
</script>

<template>
  <div class="report-view">
    <!-- Header -->
    <el-row :gutter="16" class="summary-row">
      <el-col :span="6">
        <el-statistic title="扫描类型" :value="scanType?.toUpperCase()" />
      </el-col>
      <el-col :span="6">
        <el-statistic title="文件名" :value="task.filename" />
      </el-col>
      <el-col :span="6">
        <el-statistic title="完成时间" :value="task.finished_at?.slice(0,19).replace('T',' ') || '-'" />
      </el-col>
      <el-col :span="6">
        <el-statistic title="发现总数" :value="riskSummary?.total ?? securityFlags.length" />
      </el-col>
    </el-row>

    <!-- Risk badges -->
    <div v-if="riskSummary" class="risk-badges">
      <el-tag v-if="riskSummary.high > 0"    type="danger"  size="large" effect="dark">高危 {{ riskSummary.high }}</el-tag>
      <el-tag v-if="riskSummary.medium > 0"  type="warning" size="large" effect="dark">中危 {{ riskSummary.medium }}</el-tag>
      <el-tag v-if="riskSummary.low > 0"     type="info"    size="large" effect="dark">低危 {{ riskSummary.low }}</el-tag>
      <el-tag v-if="riskSummary.info > 0"    size="large">提示 {{ riskSummary.info }}</el-tag>
      <el-tag v-if="riskSummary.total === 0" type="success" size="large" effect="dark">未发现安全问题</el-tag>
    </div>

    <!-- Prompt 扫描结果 -->
    <template v-if="isPrompt">
      <div class="risk-badges">
        <el-tag v-if="promptRisk === 'high'"   type="danger"  size="large" effect="dark">高风险</el-tag>
        <el-tag v-if="promptRisk === 'medium'" type="warning" size="large" effect="dark">中风险</el-tag>
        <el-tag v-if="promptRisk === 'low'"    type="info"    size="large" effect="dark">低风险</el-tag>
        <el-tag v-if="promptRisk === 'safe'"   type="success" size="large" effect="dark">未发现风险</el-tag>
        <el-tag v-if="promptSummary.high"   type="danger"  size="small">高危 {{ promptSummary.high }}</el-tag>
        <el-tag v-if="promptSummary.medium" type="warning" size="small">中危 {{ promptSummary.medium }}</el-tag>
        <el-tag v-if="promptSummary.low"    type="info"    size="small">低危 {{ promptSummary.low }}</el-tag>
      </div>

      <el-card v-if="promptFindings.length" shadow="never" class="section-card">
        <template #header><b>Prompt 安全发现（{{ promptFindings.length }}）</b></template>
        <el-collapse>
          <el-collapse-item v-for="(f, i) in promptFindings" :key="i" :name="i">
            <template #title>
              <el-tag :type="severityType(f.severity)" size="small" style="margin-right:8px">
                {{ f.severity?.toUpperCase() }}
              </el-tag>
              <span style="margin-right:8px">【{{ f.category }}】</span>
              <span style="color:#666;font-size:13px">{{ f.description }}</span>
            </template>
            <el-descriptions :column="1" border size="small">
              <el-descriptions-item label="规则 ID">{{ f.rule_id }}</el-descriptions-item>
              <el-descriptions-item label="匹配内容">
                <code style="color:#c0392b">{{ f.match }}</code>
              </el-descriptions-item>
              <el-descriptions-item label="上下文">
                <span style="font-size:12px;color:#555">{{ f.context }}</span>
              </el-descriptions-item>
              <el-descriptions-item label="修复建议">{{ f.remediation }}</el-descriptions-item>
            </el-descriptions>
          </el-collapse-item>
        </el-collapse>
      </el-card>

      <el-alert v-if="promptRisk === 'safe'" title="未发现已知 Prompt 注入或越狱模式" type="success" show-icon :closable="false" style="margin-bottom:16px" />
    </template>

    <!-- NOVA Findings -->
    <el-card v-if="riskSummary?.findings?.length" shadow="never" class="section-card">
      <template #header><b>NOVA 安全规则发现</b></template>
      <el-collapse>
        <el-collapse-item
          v-for="(f, i) in riskSummary.findings"
          :key="i"
          :name="i"
        >
          <template #title>
            <el-tag :type="severityType(f.severity || f.level)" size="small" style="margin-right:8px">
              {{ (f.severity || f.level || 'INFO').toUpperCase() }}
            </el-tag>
            <span>{{ f.rule_name || f.name || f.pattern || '发现项 ' + (i+1) }}</span>
          </template>
          <el-descriptions :column="1" border size="small">
            <el-descriptions-item v-if="f.description" label="描述">{{ f.description }}</el-descriptions-item>
            <el-descriptions-item v-if="f.match || f.matched_text" label="匹配内容">
              <code>{{ f.match || f.matched_text }}</code>
            </el-descriptions-item>
            <el-descriptions-item v-if="f.file || f.location" label="位置">{{ f.file || f.location }}</el-descriptions-item>
            <el-descriptions-item v-if="f.remediation || f.fix" label="修复建议">{{ f.remediation || f.fix }}</el-descriptions-item>
          </el-descriptions>
        </el-collapse-item>
      </el-collapse>
    </el-card>

    <!-- Skills security flags -->
    <el-card v-if="securityFlags.length" shadow="never" class="section-card">
      <template #header><b>Skills 安全标记</b></template>
      <el-table :data="securityFlags" stripe>
        <el-table-column prop="skill" label="Skill" min-width="120" />
        <el-table-column prop="file" label="文件" min-width="160" />
        <el-table-column prop="pattern" label="可疑模式" min-width="200" />
        <el-table-column prop="line" label="行号" width="80" />
      </el-table>
    </el-card>

    <!-- Skills overview -->
    <el-card v-if="skills.length" shadow="never" class="section-card">
      <template #header><b>Skills 概览（{{ skills.length }}）</b></template>
      <el-table :data="skills" stripe>
        <el-table-column prop="name" label="名称" min-width="140" />
        <el-table-column prop="author" label="作者" min-width="100" />
        <el-table-column prop="version" label="版本" width="80" />
        <el-table-column prop="license" label="许可证" min-width="100" />
        <el-table-column label="脚本数" width="80">
          <template #default="{ row }">{{ row.scripts?.length || 0 }}</template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- MCP 基本信息 -->
    <el-card v-if="mcpMeta" shadow="never" class="section-card">
      <template #header><b>MCP Server 信息</b></template>
      <el-descriptions :column="3" border size="small">
        <el-descriptions-item label="协议版本">{{ mcpMeta.protocol_version }}</el-descriptions-item>
        <el-descriptions-item label="Tools">
          <el-tag :type="mcpMeta.capabilities.tools ? 'success' : 'info'" size="small">{{ mcpMeta.capabilities.tools ? '支持' : '不支持' }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="Prompts">
          <el-tag :type="mcpMeta.capabilities.prompts ? 'success' : 'info'" size="small">{{ mcpMeta.capabilities.prompts ? '支持' : '不支持' }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="Resources">
          <el-tag :type="mcpMeta.capabilities.resources ? 'success' : 'info'" size="small">{{ mcpMeta.capabilities.resources ? '支持' : '不支持' }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item v-if="mcpMeta.transport_types.length" label="传输类型">{{ mcpMeta.transport_types.join(', ') }}</el-descriptions-item>
        <el-descriptions-item v-if="mcpMeta.endpoints.length" label="Endpoints">{{ mcpMeta.endpoints.join(', ') }}</el-descriptions-item>
      </el-descriptions>
    </el-card>

    <!-- MCP tools -->
    <el-card v-if="tools.length" shadow="never" class="section-card">
      <template #header><b>MCP Tools（{{ tools.length }}）</b></template>
      <el-collapse>
        <el-collapse-item v-for="(t, i) in tools" :key="i" :name="i">
          <template #title>
            <el-tag :type="t.complexity === 'complex' ? 'danger' : t.complexity === 'moderate' ? 'warning' : 'success'" size="small" style="margin-right:8px">
              {{ t.complexity }}
            </el-tag>
            <code style="margin-right:8px">{{ t.function_signature || t.name }}</code>
          </template>
          <el-descriptions :column="1" border size="small">
            <el-descriptions-item label="描述">
              <span style="white-space:pre-wrap;font-size:12px;color:#555">{{ t.description }}</span>
            </el-descriptions-item>
            <el-descriptions-item v-if="t.parameters?.length" label="参数">
              <el-tag v-for="p in t.parameters" :key="p.name" size="small" style="margin:2px">
                {{ p.name }}: {{ p.type }}{{ p.required ? ' *' : '' }}
              </el-tag>
            </el-descriptions-item>
          </el-descriptions>
        </el-collapse-item>
      </el-collapse>
    </el-card>

    <!-- MCP prompts -->
    <el-card v-if="prompts.length" shadow="never" class="section-card">
      <template #header><b>MCP Prompts（{{ prompts.length }}）</b></template>
      <el-table :data="prompts" stripe>
        <el-table-column prop="name" label="名称" min-width="140" />
        <el-table-column prop="description" label="描述" min-width="240" />
      </el-table>
    </el-card>

    <!-- Raw error -->
    <el-alert v-if="task.status === 'failed'" :title="'扫描失败: ' + task.error" type="error" show-icon />

    <!-- Download -->
    <div class="download-bar">
      <el-button type="primary" :icon="'Download'" @click="downloadJson" :disabled="!report">
        下载 JSON 报告
      </el-button>
    </div>

    <!-- Raw JSON fallback -->
    <el-card shadow="never" class="section-card">
      <template #header>
        <b>原始数据</b>
        <el-tag size="small" style="margin-left:8px">{{ task.status }}</el-tag>
      </template>
      <el-scrollbar max-height="300px">
        <pre class="raw-json">{{ JSON.stringify(report || task.result, null, 2) }}</pre>
      </el-scrollbar>
    </el-card>
  </div>
</template>

<style scoped>
.report-view { padding: 8px; }
.summary-row { margin-bottom: 20px; }
.risk-badges { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 20px; }
.section-card { margin-bottom: 16px; }
.download-bar { margin: 16px 0; }
.raw-json { font-size: 12px; white-space: pre-wrap; word-break: break-all; }
</style>
