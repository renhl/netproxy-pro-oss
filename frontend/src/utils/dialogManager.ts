/**
 * 弹窗管理器 - 用于控制弹窗打开时禁用背景滚动
 * 优化版本：增强健壮性，解决页面滑动问题
 */

let dialogCount = 0
let savedScrollY = 0

/**
 * 弹窗打开时调用
 */
export const onDialogOpen = () => {
  dialogCount++
  if (dialogCount === 1) {
    try {
      // 记录当前滚动位置
      savedScrollY = window.scrollY || window.pageYOffset || 0
      document.body.style.top = `-${savedScrollY}px`
      document.body.classList.add('dialog-open')
      
      // 防止 iOS Safari 弹性滚动
      document.body.style.position = 'fixed'
      document.body.style.width = '100%'
    } catch (error) {
      console.warn('[DialogManager] 弹窗打开错误:', error)
    }
  }
}

/**
 * 弹窗关闭时调用
 */
export const onDialogClose = () => {
  dialogCount = Math.max(0, dialogCount - 1)
  if (dialogCount === 0) {
    try {
      // 移除固定定位相关样式
      document.body.classList.remove('dialog-open')
      document.body.style.position = ''
      document.body.style.width = ''
      document.body.style.top = ''
      
      // 恢复滚动位置
      if (savedScrollY > 0) {
        window.scrollTo({
          top: savedScrollY,
          behavior: 'instant' as ScrollBehavior
        })
      }
      
      // 重置保存的滚动位置
      savedScrollY = 0
    } catch (error) {
      console.warn('[DialogManager] 弹窗关闭错误:', error)
      // 发生错误时强制重置
      forceReset()
    }
  }
}

/**
 * 获取当前打开的弹窗数量
 */
export const getDialogCount = () => dialogCount

/**
 * 强制重置（用于页面卸载时或出错时）
 */
export const resetDialogState = () => {
  forceReset()
}

/**
 * 内部强制重置方法
 */
const forceReset = () => {
  try {
    dialogCount = 0
    savedScrollY = 0
    
    // 移除所有相关样式和类
    document.body.classList.remove('dialog-open')
    document.body.style.position = ''
    document.body.style.width = ''
    document.body.style.top = ''
    document.body.style.overflow = ''
    
    // 确保页面可以滚动
    document.documentElement.style.overflow = ''
  } catch (error) {
    console.error('[DialogManager] 强制重置失败:', error)
  }
}


