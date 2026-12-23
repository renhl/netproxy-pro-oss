<template>
  <div class="app-logo" :class="{ 'clickable': clickable }" @click="handleClick">
    <div class="logo-container" :style="logoStyle">
      <!-- SVG Logo -->
      <div class="logo-svg" v-if="type === 'svg'">
        <svg :width="size" :height="size" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="logoGradient" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" style="stop-color:#0f6b7e;stop-opacity:1" />
              <stop offset="100%" style="stop-color:#0f766e;stop-opacity:1" />
            </linearGradient>
          </defs>
          
          <!-- 背景圆形 -->
          <circle cx="32" cy="32" r="30" fill="url(#logoGradient)" />
          
          <!-- 网络节点图标 -->
          <g fill="white">
            <!-- 中心节点 -->
            <circle cx="32" cy="32" r="4" />
            
            <!-- 外围节点 -->
            <circle cx="20" cy="20" r="3" />
            <circle cx="44" cy="20" r="3" />
            <circle cx="20" cy="44" r="3" />
            <circle cx="44" cy="44" r="3" />
            
            <!-- 连接线 -->
            <line x1="32" y1="32" x2="20" y2="20" stroke="white" stroke-width="2" opacity="0.8" />
            <line x1="32" y1="32" x2="44" y2="20" stroke="white" stroke-width="2" opacity="0.8" />
            <line x1="32" y1="32" x2="20" y2="44" stroke="white" stroke-width="2" opacity="0.8" />
            <line x1="32" y1="32" x2="44" y2="44" stroke="white" stroke-width="2" opacity="0.8" />
            
            <!-- 代理符号 -->
            <path d="M28 16 L36 16 M28 48 L36 48" stroke="white" stroke-width="2" stroke-linecap="round" opacity="0.6" />
          </g>
        </svg>
      </div>
      
      <!-- 图片Logo -->
      <img 
        v-else-if="type === 'image' && logoUrl" 
        :src="logoUrl" 
        :alt="alt"
        :width="size"
        :height="size"
        class="logo-image"
        @error="handleImageError"
      />
      
      <!-- 文字Logo -->
      <div v-else class="logo-text" :style="textStyle">
        {{ text || 'NetProxy Pro' }}
      </div>
    </div>
    
    <!-- Logo文字 -->
    <div v-if="showText && !textOnly" class="logo-text-label" :style="textLabelStyle">
      {{ text || 'NetProxy Pro' }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

interface Props {
  size?: number | string
  type?: 'svg' | 'image' | 'text'
  logoUrl?: string
  text?: string
  showText?: boolean
  textOnly?: boolean
  clickable?: boolean
  alt?: string
}

const props = withDefaults(defineProps<Props>(), {
  size: 32,
  type: 'svg',
  text: 'NetProxy Pro',
  showText: false,
  textOnly: false,
  clickable: false,
  alt: 'NetProxy Pro Logo'
})

const emit = defineEmits<{
  click: []
}>()

const logoStyle = computed(() => ({
  width: typeof props.size === 'number' ? `${props.size}px` : props.size,
  height: typeof props.size === 'number' ? `${props.size}px` : props.size
}))

const textStyle = computed(() => ({
  fontSize: typeof props.size === 'number' ? `${Math.max(props.size * 0.3, 12)}px` : '16px',
  fontWeight: '700',
  background: 'linear-gradient(135deg, #0f6b7e 0%, #0f766e 100%)',
  WebkitBackgroundClip: 'text',
  WebkitTextFillColor: 'transparent',
  backgroundClip: 'text'
}))

const textLabelStyle = computed(() => ({
  fontSize: typeof props.size === 'number' ? `${Math.max(props.size * 0.25, 12)}px` : '14px'
}))

const handleClick = () => {
  if (props.clickable) {
    emit('click')
  }
}

const handleImageError = () => {
  console.warn('Logo image failed to load, falling back to SVG')
  // 可以在这里设置fallback逻辑
}
</script>

<style scoped>
.app-logo {
  display: flex;
  align-items: center;
  gap: 8px;
  transition: all 0.3s ease;
}

.app-logo.clickable {
  cursor: pointer;
}

.app-logo.clickable:hover {
  opacity: 0.92;
}

.logo-container {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  overflow: hidden;
  transition: all 0.3s ease;
}

.logo-svg {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  overflow: hidden;
}

.logo-svg svg {
  border-radius: 8px;
  box-shadow: 0 4px 12px rgba(15, 107, 126, 0.18);
  transition: box-shadow 0.3s ease;
}

.app-logo.clickable:hover .logo-svg svg {
  box-shadow: 0 6px 18px rgba(15, 107, 126, 0.22);
}

.logo-image {
  border-radius: 8px;
  object-fit: cover;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
  transition: box-shadow 0.3s ease;
}

.app-logo.clickable:hover .logo-image {
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.15);
}

.logo-text {
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  line-height: 1;
  white-space: nowrap;
}

.logo-text-label {
  font-weight: 600;
  color: #1a1a1a;
  white-space: nowrap;
  transition: color 0.3s ease;
}

.app-logo.clickable:hover .logo-text-label {
  color: #0f6b7e;
}

/* 响应式设计 */
@media (max-width: 768px) {
  .app-logo {
    gap: 6px;
  }
  
  .logo-text-label {
    font-size: 12px !important;
  }
}

@media (max-width: 480px) {
  .app-logo {
    gap: 4px;
  }
  
  .logo-text-label {
    display: none;
  }
}
</style>
