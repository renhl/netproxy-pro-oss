import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    redirect: '/monitor'
  },
  {
    path: '/monitor',
    name: 'Monitor',
    component: () => import('@/views/Monitor.vue'),
    meta: { title: '实时监控' }
  },
  {
    path: '/mock',
    name: 'Mock',
    component: () => import('@/views/MockNew.vue'),
    meta: { title: 'Mock管理' }
  },
  {
    path: '/scenario-test',
    name: 'ScenarioTest',
    component: () => import('@/views/ScenarioTest.vue'),
    meta: { title: '场景测试' }
  },
  {
    path: '/ai-cases',
    name: 'AITestCases',
    component: () => import('@/views/AITestCases.vue'),
    meta: { title: 'AI 用例库' }
  },
  {
    path: '/environments',
    name: 'Environments',
    component: () => import('@/views/Environments.vue'),
    meta: { title: '环境配置' }
  },
  {
    path: '/settings',
    name: 'Settings',
    component: () => import('@/views/Settings.vue'),
    meta: { title: '系统设置' }
  },
  {
    path: '/certificate',
    redirect: {
      path: '/settings',
      query: { section: 'certificate' }
    }
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    redirect: '/monitor'
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

// 路由守卫 - 设置页面标题
router.beforeEach(async (to, _from, next) => {
  if (to.meta.title) {
    document.title = `${to.meta.title} - NetProxy Pro`
  }
  next()
})

export default router
