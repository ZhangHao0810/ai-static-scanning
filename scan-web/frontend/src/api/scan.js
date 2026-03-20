import axios from 'axios'

const BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

const http = axios.create({ baseURL: BASE })

export async function submitScan(type, file, useLlm = true) {
  const form = new FormData()
  form.append('file', file)
  form.append('use_llm', useLlm)
  const { data } = await http.post(`/api/scan/${type}`, form)
  return data
}

export async function submitPromptText(text, useLlm = false) {
  const form = new FormData()
  form.append('text', text)
  form.append('use_llm', useLlm)
  const { data } = await http.post('/api/scan/prompt-text', form)
  return data  // 直接返回含 task_id + status=completed 的结果（同步完成）
}

export async function getTask(taskId) {
  const { data } = await http.get(`/api/task/${taskId}`)
  return data
}

export async function listTasks() {
  const { data } = await http.get('/api/tasks')
  return data
}
