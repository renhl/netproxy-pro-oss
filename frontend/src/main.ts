import { createApp } from 'vue'
import { createPinia } from 'pinia'
import {
  ElAlert,
  ElAside,
  ElBadge,
  ElButton,
  ElButtonGroup,
  ElCard,
  ElCheckbox,
  ElCheckboxGroup,
  ElCol,
  ElCollapse,
  ElCollapseItem,
  ElContainer,
  ElDescriptions,
  ElDescriptionsItem,
  ElDialog,
  ElDivider,
  ElDrawer,
  ElDropdown,
  ElDropdownItem,
  ElDropdownMenu,
  ElEmpty,
  ElForm,
  ElFormItem,
  ElHeader,
  ElIcon,
  ElInput,
  ElInputNumber,
  ElLoading,
  ElMain,
  ElMenu,
  ElMenuItem,
  ElOption,
  ElPagination,
  ElPopover,
  ElRadio,
  ElRadioGroup,
  ElRow,
  ElSelect,
  ElStatistic,
  ElSwitch,
  ElTabPane,
  ElTable,
  ElTableColumn,
  ElTabs,
  ElTag,
  ElText,
  ElTooltip,
  ElUpload
} from 'element-plus'
import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import App from './App.vue'
import router from './router'
import { installGlobalApiBridges } from './utils/request'
// 引入全局响应式样式
import './styles/responsive.css'
// 引入 JSON 格式化样式
import './styles/json-formatter.css'
// 引入VH布局样式
import './styles/vh-layout.css'
// 引入通用组件样式
import './styles/components.css'

installGlobalApiBridges()

const app = createApp(App)

const elementComponents = [
  ElAlert,
  ElAside,
  ElBadge,
  ElButton,
  ElButtonGroup,
  ElCard,
  ElCheckbox,
  ElCheckboxGroup,
  ElCol,
  ElCollapse,
  ElCollapseItem,
  ElContainer,
  ElDescriptions,
  ElDescriptionsItem,
  ElDialog,
  ElDivider,
  ElDrawer,
  ElDropdown,
  ElDropdownItem,
  ElDropdownMenu,
  ElEmpty,
  ElForm,
  ElFormItem,
  ElHeader,
  ElIcon,
  ElInput,
  ElInputNumber,
  ElMain,
  ElMenu,
  ElMenuItem,
  ElOption,
  ElPagination,
  ElPopover,
  ElRadio,
  ElRadioGroup,
  ElRow,
  ElSelect,
  ElStatistic,
  ElSwitch,
  ElTabPane,
  ElTable,
  ElTableColumn,
  ElTabs,
  ElTag,
  ElText,
  ElTooltip,
  ElUpload
]

// 全局禁用输入框自动大写、自动完成和拼写检查
const hardenInputAttributes = (input: Element) => {
  const htmlInput = input as HTMLInputElement | HTMLTextAreaElement
  htmlInput.setAttribute('autocapitalize', 'off')
  htmlInput.setAttribute('autocomplete', 'off')
  htmlInput.setAttribute('spellcheck', 'false')
}

const hardenInputsIn = (root: ParentNode | Element) => {
  if (root instanceof Element && root.matches('input, textarea')) {
    hardenInputAttributes(root)
  }
  root.querySelectorAll?.('input, textarea').forEach(hardenInputAttributes)
}

app.directive('no-autocapitalize', {
  mounted(el) {
    hardenInputsIn(el)
  }
})

// 监听DOM变化，自动为新添加的输入框设置属性
const pendingInputRoots = new Set<Element>()
let inputObserverFlushTimer: number | null = null
const flushPendingInputRoots = () => {
  inputObserverFlushTimer = null
  pendingInputRoots.forEach(hardenInputsIn)
  pendingInputRoots.clear()
}

const observer = new MutationObserver((mutations) => {
  mutations.forEach((mutation) => {
    mutation.addedNodes.forEach((node) => {
      if (node.nodeType === 1) { // 元素节点
        pendingInputRoots.add(node as Element)
      }
    })
  })

  if (pendingInputRoots.size > 0 && inputObserverFlushTimer === null) {
    inputObserverFlushTimer = window.setTimeout(flushPendingInputRoots, 50)
  }
})

// 在应用挂载后启动监听
app.use(createPinia())
app.use(router)
elementComponents.forEach((component) => app.use(component))
app.use(ElLoading)

app.mount('#app')

// 启动DOM监听
setTimeout(() => {
  observer.observe(document.body, {
    childList: true,
    subtree: true
  })
  
  // 为已存在的所有输入框设置属性
  hardenInputsIn(document)
}, 100)
