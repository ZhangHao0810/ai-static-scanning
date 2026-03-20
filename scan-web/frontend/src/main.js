import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import * as ElIcons from '@element-plus/icons-vue'
import App from './App.vue'

const app = createApp(App)
app.use(ElementPlus)
Object.entries(ElIcons).forEach(([name, component]) => {
  app.component(name, component)
})
app.mount('#app')
