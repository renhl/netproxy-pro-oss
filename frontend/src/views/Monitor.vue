<template>
  <div class="monitor-page monitor-focus-page monitor-desktop-workbench tool-page">
    <Teleport to="#workbench-primary-slot">
      <div class="monitor-search-slot" aria-label="实时抓包搜索">
        <el-input
          v-model="searchKeyword"
          aria-label="搜索抓包请求"
          placeholder="搜索 IP / 域名 / 路径 / 请求头..."
          :prefix-icon="Search"
          clearable
          class="monitor-top-search"
        >
          <template #suffix>
            <kbd class="monitor-top-shortcut">{{ shortcutModifier }}K</kbd>
          </template>
        </el-input>
      </div>
    </Teleport>
    <Teleport to="#workbench-context-slot">
      <div class="monitor-top-filters" aria-label="实时抓包筛选和工具">
        <el-button class="monitor-capture-action" :type="captureStatus.isCapturing && captureStatus.isKnown ? 'default' : 'primary'" :loading="captureChanging" :disabled="!captureStatus.isKnown || !captureStatus.isProxyRunning" :title="!captureStatus.isKnown ? '请先确认服务连接' : !captureStatus.isProxyRunning ? '请先启动代理服务' : '仅控制是否记录流量，不改变系统代理'" @click="changeCaptureState">
          <el-icon><VideoPause v-if="captureStatus.isCapturing && captureStatus.isKnown" /><VideoPlay v-else /></el-icon>
          {{ captureStatus.isCapturing && captureStatus.isKnown ? '暂停抓包' : '开始抓包' }}
        </el-button>
        <el-select v-model="filterMethod" placeholder="方法" clearable filterable class="monitor-top-select" aria-label="请求方法">
          <el-option label="GET" value="GET" />
          <el-option label="POST" value="POST" />
          <el-option label="PUT" value="PUT" />
          <el-option label="PATCH" value="PATCH" />
          <el-option label="DELETE" value="DELETE" />
          <el-option label="HEAD" value="HEAD" />
          <el-option label="OPTIONS" value="OPTIONS" />
        </el-select>

        <el-select v-model="filterContentType" placeholder="类型" clearable filterable class="monitor-top-select" aria-label="内容类型">
          <el-option label="JSON" value="json" />
          <el-option label="HTML" value="html" />
          <el-option label="JS" value="js" />
          <el-option label="CSS" value="css" />
          <el-option label="图片" value="image" />
          <el-option label="二进制" value="binary" />
        </el-select>

        <el-dropdown trigger="click" split-button size="small" class="monitor-top-dropdown" @click="openFilterDialog" @command="handleNetworkFilterCommand">
          <span class="dropdown-label">
            <el-icon><Filter /></el-icon>
            {{ networkFilterButtonText }}
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="open">
                <el-icon><Setting /></el-icon> 管理 IP / 域名
              </el-dropdown-item>
              <el-dropdown-item command="toggle">
                <el-icon><SwitchButton /></el-icon> {{ filterEnabled ? '禁用过滤' : '启用过滤' }}
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>

        <el-dropdown trigger="click" split-button size="small" class="monitor-top-dropdown monitor-top-dropdown--region" @click="openRegionDialog" @command="handleRegionCommand">
          <span class="dropdown-label">
            <el-icon><Location /></el-icon>
            {{ regionButtonText }}
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="open">
                <el-icon><Setting /></el-icon> 管理地区
              </el-dropdown-item>
              <el-dropdown-item command="toggle">
                <el-icon><SwitchButton /></el-icon> {{ regionEnabled ? '禁用地区切换' : '启用地区切换' }}
              </el-dropdown-item>
              <el-dropdown-item divided command="delay">
                <el-icon><Timer /></el-icon> 网络延迟: {{ delayEnabled ? '开启' : '关闭' }}
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>

        <el-button
          v-if="hasActiveQuickFilters"
          size="small"
          text
          bg
          class="monitor-top-clear"
          @click="clearMonitorFilters"
        >
          清除
        </el-button>

        <div class="monitor-top-tools" aria-label="抓包工具">
          <el-dropdown
            trigger="click"
            split-button
            size="small"
            class="ai-dropdown-btn monitor-top-action-dropdown"
            :disabled="filteredRequests.length === 0 || aiLoading"
            @click="analyzeTrafficWithAI('monitor_filtered')"
          >
            <span class="dropdown-label">
              <el-icon><MagicStick /></el-icon>
              AI 分析
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item @click="analyzeTrafficWithAI('monitor_filtered')">
                  分析当前筛选流量
                </el-dropdown-item>
                <el-dropdown-item @click="analyzeTrafficWithAI('monitor_errors')">
                  分析异常请求
                </el-dropdown-item>
                <el-dropdown-item @click="analyzeTrafficWithAI('monitor_all')">
                  分析全量抓包
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>

          <el-dropdown
            trigger="click"
            split-button
            size="small"
            class="export-dropdown-btn monitor-top-action-dropdown"
            :disabled="exportLoading"
            @click="exportRequests('json')"
          >
            <span class="dropdown-label">
              <el-icon><Download /></el-icon>
              {{ exportLoading ? '导出中' : '导出' }}
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item :disabled="exportLoading" @click="exportRequests('json')">
                  导出 JSON
                </el-dropdown-item>
                <el-dropdown-item :disabled="exportLoading" @click="exportRequests('har')">
                  导出 HAR
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </div>
    </Teleport>

    <!-- 隐藏的配置组件 (保留其逻辑和弹窗) -->
    <div style="display: none;">
      <RegionSwitcher ref="regionSwitcherRef" />
      <DomainFilter ref="domainFilterRef" />
    </div>

    <!-- 主内容区域 - 使用vh布局 -->
    <div
      ref="layoutRef"
      class="vh-layout horizontal"
      :class="{ 'is-resizing': isResizingPanels }"
      :style="{ '--request-list-panel-width': `${requestListPanelWidth}%` }"
    >
      <!-- 请求列表 -->
      <div class="vh-container request-list-panel">
        <el-card class="vh-card">
          <template #header>
            <div class="card-header">
              <div class="header-title-group">
                <span class="header-title">请求列表</span>
                <el-button-group class="list-view-toggle">
                  <el-button
                    size="small"
                    :type="requestListViewMode === 'table' ? 'primary' : 'default'"
                    @click="setRequestListViewMode('table')"
                  >
                    表格
                  </el-button>
                  <el-button
                    size="small"
                    :type="requestListViewMode === 'domain' ? 'primary' : 'default'"
                    @click="setRequestListViewMode('domain')"
                  >
                    域名树
                  </el-button>
                </el-button-group>
              </div>
              <div class="header-right">
                <el-tag
                  type="info"
                  size="small"
                  effect="light"
                >
                  {{ requestListCountText }}
                </el-tag>

                <!-- 刷新和清空按钮 -->
                <el-tooltip content="刷新列表" placement="bottom">
                  <el-button size="small" text circle aria-label="刷新列表" @click="refreshRequests" :loading="requestRefreshLoading" class="action-btn">
                    <el-icon><Refresh /></el-icon>
                  </el-button>
                </el-tooltip>

                <el-tooltip content="清空请求列表" placement="bottom">
                  <el-button size="small" text circle aria-label="清空请求列表" @click="confirmClearRequests" :loading="requestClearLoading" class="action-btn clear-btn">
                    <el-icon><Delete /></el-icon>
                  </el-button>
                </el-tooltip>

              </div>
            </div>
          </template>

          <div
            class="vh-content request-list-content"
            :class="{ 'table-mode': requestListViewMode === 'table' }"
            tabindex="0"
            role="listbox"
            aria-label="请求列表，使用上下方向键浏览请求，Home 和 End 跳转首尾，Ctrl 或 Cmd 组合键复制选中请求"
            @keydown="handleRequestListKeydown"
          >
            <!-- 空状态 -->
            <div v-if="filteredRequests.length === 0" class="empty-requests">
              <el-empty :description="monitorEmptyState.title" :image-size="64">
                <template #image>
                  <span class="capture-empty-icon"><el-icon :size="28"><Search v-if="hasActiveQuickFilters" /><Link v-else /></el-icon></span>
                </template>
                <p class="capture-empty-description">{{ monitorEmptyState.description }}</p>
                <div class="empty-state-actions">
                  <el-button v-if="hasActiveQuickFilters" type="primary" @click="clearMonitorFilters">清除筛选</el-button>
                  <el-button v-else-if="captureStatus.isKnown && captureStatus.isProxyRunning && !captureStatus.isCapturing" type="primary" :loading="captureChanging" @click="changeCaptureState">恢复抓包</el-button>
                  <el-button v-else type="primary" @click="openConnectionGuide">查看接入指南</el-button>
                  <el-button v-if="hasActiveQuickFilters" @click="openConnectionGuide">接入指南</el-button>
                  <el-button v-else @click="router.push('/settings?section=proxy')">检查代理设置</el-button>
                </div>
              </el-empty>
            </div>

            <!-- 自定义域名分组展示 -->
            <template v-else-if="requestListViewMode === 'domain'">
              <div v-for="domainGroup in treeData" :key="domainGroup.id" class="domain-group">
                <!-- 域名头部 -->
                <div
                  class="domain-header"
                  @click="toggleDomain(domainGroup.id)"
                  :class="{
                    expanded: expandedDomains.has(domainGroup.id),
                    flashing: flashingDomains.has(domainGroup.id)
                  }"
                >
                  <div class="domain-header-left">
                    <el-icon class="expand-icon">
                      <ArrowRight v-if="!expandedDomains.has(domainGroup.id)" />
                      <ArrowDown v-else />
                    </el-icon>
                    <el-icon class="domain-icon"><Folder /></el-icon>
                    <span class="domain-name">{{ domainGroup.label }}</span>
                  </div>
                  <span class="domain-count">{{ domainGroup.count }}</span>
                </div>

                <!-- 请求列表 -->
                <div
                  v-if="expandedDomains.has(domainGroup.id)"
                  class="request-items-container"
                >
                  <div class="request-items">
                    <div
                      v-for="request in domainGroup.children"
                      :key="request.id"
                      class="request-item"
                      :class="{ active: selectedRequest?.id === request.id }"
                      role="option"
                      :aria-selected="selectedRequest?.id === request.id"
                      @click="handleRequestClick(request)"
                      @contextmenu.prevent="openRequestContextMenu($event, request)"
                    >
                      <div class="request-content">
                        <span class="method-tag" :class="request.method.toLowerCase()">
                          {{ request.method }}
                        </span>

                        <span class="request-path">{{ request.label }}</span>

                        <div class="request-meta">
                          <span class="status-tag" :class="hasResponseStatus(request) ? getStatusCodeType(request.response_status as number) : getStatusClass(request.status)">
                            {{ hasResponseStatus(request) ? request.response_status : translateStatus(request.status) }}
                          </span>
                          <span v-if="hasTimingTotalDuration(request)" class="time-tag">
                            {{ getTimingTotalDuration(request) }}
                          </span>
                          <span v-if="request.source === 'replay'" class="replay-tag">
                            <el-icon><Refresh /></el-icon>
                            重发
                          </span>
                          <span v-if="request.source === 'compose'" class="compose-tag">
                            <el-icon><Plus /></el-icon>
                            新建
                          </span>
                          <span v-if="isImageResponse(request)" class="image-tag">
                            <el-icon><Picture /></el-icon>
                            图片
                          </span>
                          <span v-else-if="isBinaryResponse(request)" class="image-tag binary-tag">
                            <el-icon><Document /></el-icon>
                            二进制
                          </span>
                        </div>
                      </div>
                    </div>
                    <div v-if="domainGroup.hiddenCount > 0" class="request-limit-hint">
                      仅渲染最近 {{ domainRenderLimit }} 条，已隐藏较早 {{ domainGroup.hiddenCount }} 条
                    </div>
                  </div>
                </div>
              </div>
            </template>

            <div v-else class="compact-request-table">
              <div class="compact-table-head">
                <span>时间</span>
                <span>方法</span>
                <span>域名</span>
                <span>路径</span>
                <span>状态</span>
                <span>类型</span>
                <span>大小</span>
                <span>耗时</span>
                <span>规则</span>
              </div>
              <div
                v-for="request in compactTableRequests"
                :key="request.id"
                class="compact-table-row"
                :class="{ active: selectedRequest?.id === request.id }"
                role="option"
                :aria-selected="selectedRequest?.id === request.id"
                @click="handleRequestClick(request)"
                @contextmenu.prevent="openRequestContextMenu($event, request)"
              >
                <span class="compact-cell time-cell">{{ formatTime(request.timestamp) }}</span>
                <span class="compact-cell method-cell">
                  <span class="method-tag" :class="request.method.toLowerCase()">{{ request.method }}</span>
                </span>
                <span class="compact-cell domain-cell" :title="getRequestDomainDisplayText(request)">
                  {{ getRequestDomainDisplayText(request) }}
                </span>
                <span class="compact-cell path-cell" :title="getDecodedUrl(request.url)">
                  {{ getRequestPathLabel(request.url) }}
                </span>
                <span class="compact-cell status-cell">
                  <span class="status-tag" :class="hasResponseStatus(request) ? getStatusCodeType(request.response_status as number) : getStatusClass(request.status)">
                    {{ hasResponseStatus(request) ? request.response_status : translateStatus(request.status) }}
                  </span>
                </span>
                <span class="compact-cell type-cell">{{ getRequestTypeLabel(request) }}</span>
                <span class="compact-cell size-cell">{{ getRequestListSizeText(request) }}</span>
                <span class="compact-cell duration-cell">{{ getTimingTotalDuration(request) }}</span>
                <span class="compact-cell source-cell">
                  {{ getRequestRuleLabel(request) }}
                </span>
              </div>
              <div v-if="compactTableHiddenCount > 0" class="request-limit-hint">
                表格仅渲染最近 {{ requestTableRenderLimit }} 条，已隐藏较早 {{ compactTableHiddenCount }} 条
              </div>
            </div>
          </div>
        </el-card>
      </div>

      <div
        class="panel-resizer"
        role="separator"
        aria-orientation="vertical"
        aria-label="调整请求列表和请求详情宽度"
        tabindex="0"
        :aria-valuemin="MIN_REQUEST_LIST_PANEL_WIDTH"
        :aria-valuemax="MAX_REQUEST_LIST_PANEL_WIDTH"
        :aria-valuenow="Math.round(requestListPanelWidth)"
        @pointerdown="startPanelResize"
        @keydown="handlePanelResizeKeydown"
      >
        <span class="panel-resizer__handle"></span>
      </div>

      <!-- 请求详情 -->
      <div class="vh-container request-detail-panel">
        <el-card class="vh-card">
          <template #header>
            <div class="card-header">
              <span class="header-title">请求详情</span>
              <div v-if="selectedRequest" class="detail-action-bar" aria-label="请求详情快捷操作">
                <el-tag v-if="requestDetailLoading" class="detail-state-tag" type="info" size="small" effect="light">
                  加载完整详情...
                </el-tag>
                <el-tag v-else-if="isRequestPayloadTruncated(selectedRequest)" class="detail-state-tag" type="warning" size="small" effect="light">
                  正文已截断
                </el-tag>
                <el-tooltip content="AI 生成用例" placement="bottom">
                  <el-button
                    class="detail-icon-action detail-icon-action--ai"
                    size="small"
                    plain
                    :loading="aiLoading && aiMode === 'test-cases'"
                    aria-label="AI 生成用例"
                    @click="generateAITestCases"
                  >
                    <el-icon><MagicStick /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="错误分析" placement="bottom">
                  <el-button
                    class="detail-icon-action detail-icon-action--risk"
                    size="small"
                    plain
                    :loading="aiLoading && aiMode === 'error'"
                    aria-label="错误分析"
                    @click="analyzeSelectedRequestError"
                  >
                    <el-icon><Warning /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="复制 URL" placement="bottom">
                  <el-button class="detail-icon-action" size="small" aria-label="复制 URL" @click="copySelectedRequestUrl" plain>
                    <el-icon><Link /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="复制请求体" placement="bottom">
                  <el-button class="detail-icon-action" size="small" aria-label="复制请求体" @click="copySelectedRequestBody" plain>
                    <el-icon><CopyDocument /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="复制响应体" placement="bottom">
                  <el-button class="detail-icon-action" size="small" aria-label="复制响应体" @click="copySelectedResponseBody" plain>
                    <el-icon><CopyDocument /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="复制 cURL" placement="bottom">
                  <el-button class="detail-icon-action" size="small" aria-label="复制 cURL" @click="copyCurl" plain>
                    <el-icon><CopyDocument /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="重发" placement="bottom">
                  <el-button class="detail-icon-action" size="small" aria-label="重发" @click="replaySelectedRequest()" :loading="replayLoading" plain>
                    <el-icon><Refresh /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="编辑重发" placement="bottom">
                  <el-button class="detail-icon-action" size="small" aria-label="编辑重发" @click="openReplayDialog" :loading="replayLoading" plain>
                    <el-icon><Setting /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="转 Mock" placement="bottom">
                  <el-button class="detail-icon-action" size="small" aria-label="转 Mock" @click="saveToMock" plain>
                    <el-icon><Plus /></el-icon>
                  </el-button>
                </el-tooltip>
              </div>
            </div>
          </template>

          <div v-if="selectedRequest" class="vh-content">
            <!-- 标签切换 -->
            <div class="detail-tabs-container">
              <div class="detail-request-banner" aria-label="当前请求摘要">
                <div class="detail-request-banner__main">
                  <span class="detail-request-banner__method">{{ selectedRequest.method }}</span>
                  <span class="detail-request-banner__url" :title="selectedDetailEndpoint">
                    {{ selectedDetailEndpoint }}
                  </span>
                  <span class="detail-request-banner__arrow">→</span>
                  <span
                    class="detail-request-banner__status"
                    :class="hasResponseStatus(selectedRequest) ? getStatusCodeClass(selectedRequest.response_status) : getStatusClass(selectedRequest.status)"
                  >
                    {{ selectedDetailStatusText }}
                  </span>
                </div>
                <div class="detail-request-banner__meta">
                  <span
                    v-for="item in selectedDetailMetaItems"
                    :key="item.label"
                    class="detail-request-banner__meta-item"
                  >
                    <span class="detail-request-banner__meta-label">{{ item.label }}</span>
                    <span class="detail-request-banner__meta-value" :title="item.value">{{ item.value }}</span>
                  </span>
                </div>
              </div>

              <div class="detail-tabs-header" role="tablist" aria-label="请求详情视图">
                <div
                  v-for="tab in detailTabs"
                  :id="`detail-tab-${tab.value}`"
                  :key="tab.value"
                  class="detail-tab-item"
                  :class="{ active: detailViewMode === tab.value }"
                  role="tab"
                  :aria-selected="detailViewMode === tab.value"
                  :aria-controls="`detail-panel-${tab.value}`"
                  :tabindex="detailViewMode === tab.value ? 0 : -1"
                  :data-detail-tab="tab.value"
                  @click="setDetailViewMode(tab.value)"
                  @keydown="handleDetailTabKeydown($event, tab.value)"
                >
                  {{ tab.label }}
                </div>
              </div>

              <div class="detail-tabs-content">
                <!-- 概览视图 -->
                <div v-if="detailViewMode === 'overview'" id="detail-panel-overview" class="detail-scroll-container overview-scroll-container" role="tabpanel" aria-labelledby="detail-tab-overview">
                  <div class="request-overview-shell">
                    <div class="request-overview-title">
                      <span class="request-overview-method">{{ selectedRequest.method }}</span>
                      <span class="request-overview-url" :title="getDecodedUrl(selectedRequest.url)">
                        {{ getDecodedUrl(selectedRequest.url) }}
                      </span>
                      <span
                        class="status-tag"
                        :class="hasResponseStatus(selectedRequest) ? getStatusCodeClass(selectedRequest.response_status) : getStatusClass(selectedRequest.status)"
                      >
                        {{ hasResponseStatus(selectedRequest) ? selectedRequest.response_status : translateStatus(selectedRequest.status) }}
                      </span>
                    </div>

                    <div class="request-overview-summary" aria-label="请求概览关键指标">
                      <div
                        v-for="metric in requestOverviewSummaryMetrics"
                        :key="metric.label"
                        class="request-overview-summary__item"
                        :class="`is-${metric.tone}`"
                      >
                        <div class="request-overview-summary__label">{{ metric.label }}</div>
                        <div class="request-overview-summary__value" :title="metric.value">{{ metric.value }}</div>
                      </div>
                    </div>

                    <div
                      v-for="section in requestOverviewSections"
                      :key="section.title"
                      class="request-overview-section"
                    >
                      <div class="request-overview-section__title">{{ section.title }}</div>
                      <div class="request-overview-grid">
                        <template v-for="row in section.rows" :key="`${section.title}-${row.label}`">
                          <div class="request-overview-label">{{ row.label }}</div>
                          <div class="request-overview-value" :title="row.value">{{ row.value }}</div>
                        </template>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- JSON 视图 -->
                <div v-if="detailViewMode === 'body'" id="detail-panel-body" class="detail-scroll-container body-detail-scroll" role="tabpanel" aria-labelledby="detail-tab-body">
                  <el-alert
                    v-if="requestDetailError"
                    class="detail-alert"
                    type="warning"
                    :title="requestDetailError"
                    show-icon
                    :closable="false"
                  />
                  <el-alert
                    v-else-if="isRequestPayloadTruncated(selectedRequest)"
                    class="detail-alert"
                    type="warning"
                    title="当前正文为列表预览截断内容，正在尝试加载完整详情"
                    show-icon
                    :closable="false"
                  />
                  <div
                    class="content-body-grid"
                    :class="{
                      'has-request-context': Boolean(getRequestQueryParams(selectedRequest)) || hasRequestBodyContent(selectedRequest),
                      'has-query-and-body': Boolean(getRequestQueryParams(selectedRequest)) && hasRequestBodyContent(selectedRequest),
                    }"
                  >
                    <div v-if="getRequestQueryParams(selectedRequest)" class="content-payload-panel content-payload-panel--query">
                      <div class="detail-section">
                        <JsonViewer
                          :data="getRequestQueryParams(selectedRequest)"
                          title="查询参数"
                          :rows="8"
                        >
                          <template #title>
                            <span class="content-viewer-title">
                              <span>查询参数</span>
                              <span class="content-viewer-meta">{{ getQueryParamsMetaText(selectedRequest) }}</span>
                            </span>
                          </template>
                        </JsonViewer>
                      </div>
                    </div>

                    <div v-if="hasRequestBodyContent(selectedRequest)" class="content-payload-panel content-payload-panel--request">
                      <div v-if="isBinaryRequestBody(selectedRequest)" class="detail-section">
                        <div class="section-title">
                          <span class="section-badge request-badge">请求体</span>
                          <span class="section-meta">{{ getRequestBodyMetaText(selectedRequest) }}</span>
                        </div>
                        <div class="binary-preview-panel">
                          <div class="image-preview-toolbar">
                            <div class="image-preview-title">
                              <el-icon><Document /></el-icon>
                              <span>{{ getRequestContentType(selectedRequest) || 'application/octet-stream' }}</span>
                            </div>
                            <span v-if="hasRequestBodySize(selectedRequest)" class="image-preview-size">
                              {{ formatBytes(selectedRequest.request_body_size as number) }}
                            </span>
                            <el-button type="primary" link :loading="savingBody.request" @click="saveSelectedBody('request')">
                              保存请求体
                            </el-button>
                          </div>
                          <div class="image-preview-empty">
                            <el-icon><Document /></el-icon>
                            <span>{{ getBinaryRequestBodyReason(selectedRequest) }}</span>
                          </div>
                        </div>
                      </div>

                      <div v-else class="detail-section">
                        <JsonViewer
                          :data="getDisplayRequestBody(selectedRequest)"
                          title="请求体"
                          :rows="10"
                        >
                          <template #title>
                            <span class="content-viewer-title">
                              <span>请求体</span>
                              <span class="content-viewer-meta">{{ getRequestBodyMetaText(selectedRequest) }}</span>
                            </span>
                          </template>
                        </JsonViewer>
                      </div>

                    </div>

                    <div class="content-payload-panel content-payload-panel--response">
                      <div v-if="isImageResponse(selectedRequest)" class="detail-section">
                        <div class="image-preview-panel">
                          <div class="image-preview-toolbar">
                            <div class="image-preview-title">
                              <el-icon><Picture /></el-icon>
                              <span>{{ getResponseContentType(selectedRequest) || 'image/*' }}</span>
                            </div>
                            <span v-if="hasResponseBodySize(selectedRequest)" class="image-preview-size">
                              {{ formatBytes(selectedRequest.response_body_size) }}
                            </span>
                            <el-button type="primary" link :loading="savingBody.response" @click="saveSelectedBody('response')">
                              保存响应体
                            </el-button>
                          </div>
                          <div v-if="getImagePreviewSrc(selectedRequest) && !isImagePreviewFailed(selectedRequest)" class="image-preview-stage">
                            <img
                              :src="getImagePreviewSrc(selectedRequest)"
                              :alt="getDecodedUrl(selectedRequest.url)"
                              class="image-preview-img"
                              loading="lazy"
                              decoding="async"
                              @error="markImagePreviewFailed(selectedRequest)"
                            />
                          </div>
                          <div v-else class="image-preview-empty">
                            <el-icon><Picture /></el-icon>
                            <span>{{ getImagePreviewReason(selectedRequest) }}</span>
                          </div>
                        </div>
                      </div>
                      <div v-else-if="isBinaryResponse(selectedRequest)" class="detail-section">
                        <div class="binary-preview-panel">
                          <div class="image-preview-toolbar">
                            <div class="image-preview-title">
                              <el-icon><Document /></el-icon>
                              <span>{{ getResponseContentType(selectedRequest) || 'application/octet-stream' }}</span>
                            </div>
                            <span v-if="hasResponseBodySize(selectedRequest)" class="image-preview-size">
                              {{ formatBytes(selectedRequest.response_body_size) }}
                            </span>
                            <el-button type="primary" link :loading="savingBody.response" @click="saveSelectedBody('response')">
                              保存响应体
                            </el-button>
                          </div>
                          <div class="image-preview-empty">
                            <el-icon><Document /></el-icon>
                            <span>{{ getBinaryResponseReason(selectedRequest) }}</span>
                          </div>
                        </div>
                      </div>
                      <div v-else-if="hasTextResponseBody(selectedRequest)" class="detail-section">
                        <JsonViewer
                          :data="selectedRequest.response_body"
                          title="响应体"
                          :rows="10"
                        >
                          <template #title>
                            <span class="content-viewer-title">
                              <span>响应体</span>
                              <span class="content-viewer-meta">{{ getResponseBodyMetaText(selectedRequest) }}</span>
                            </span>
                          </template>
                        </JsonViewer>
                      </div>
                      <div v-else class="empty-content empty-response content-payload-empty">
                        <span class="empty-text">{{ getEmptyResponseText(selectedRequest) }}</span>
                        <span v-if="getResponseMetaText(selectedRequest)" class="empty-meta">{{ getResponseMetaText(selectedRequest) }}</span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- Headers 视图 -->
                <div v-if="detailViewMode === 'headers'" id="detail-panel-headers" class="detail-scroll-container" role="tabpanel" aria-labelledby="detail-tab-headers">
                  <div class="section-block">
                    <JsonViewer :data="requestHeadersText" title="请求头" :rows="10" />
                  </div>
                  <div class="section-block">
                    <JsonViewer v-if="hasResponseHeaders(selectedRequest)" :data="responseHeadersText" title="响应头" :rows="10" />
                    <div v-else class="empty-content"><span class="empty-text">无响应头</span></div>
                  </div>
                </div>

                <!-- SSL 视图 -->
                <div v-if="detailViewMode === 'ssl'" id="detail-panel-ssl" class="detail-scroll-container charles-detail-scroll" role="tabpanel" aria-labelledby="detail-tab-ssl">
                  <div class="charles-detail-section">
                    <div class="charles-detail-title">SSL</div>
                    <div class="request-overview-grid charles-detail-grid">
                      <template v-for="row in requestSslRows" :key="`ssl-${row.label}`">
                        <div class="request-overview-label">{{ row.label }}</div>
                        <div class="request-overview-value" :title="row.value">{{ row.value }}</div>
                      </template>
                    </div>
                  </div>
                  <div v-if="requestSslEmptyText" class="empty-content charles-empty-note">
                    <span class="empty-text">{{ requestSslEmptyText }}</span>
                  </div>
                </div>

                <!-- Summary 视图 -->
                <div v-if="detailViewMode === 'summary'" id="detail-panel-summary" class="detail-scroll-container charles-detail-scroll" role="tabpanel" aria-labelledby="detail-tab-summary">
                  <div class="charles-detail-section">
                    <div class="charles-detail-title">概要</div>
                    <div class="request-overview-grid charles-detail-grid">
                      <template v-for="row in requestSummaryRows" :key="`summary-${row.label}`">
                        <div class="request-overview-label">{{ row.label }}</div>
                        <div class="request-overview-value" :title="row.value">{{ row.value }}</div>
                      </template>
                    </div>
                  </div>
                </div>

                <!-- Timing 视图 -->
                <div v-if="detailViewMode === 'timing'" id="detail-panel-timing" class="detail-scroll-container charles-detail-scroll" role="tabpanel" aria-labelledby="detail-tab-timing">
                  <div class="charles-detail-section">
                    <div class="charles-detail-title">耗时</div>
                    <div class="request-overview-grid charles-detail-grid">
                      <template v-for="row in requestTimingRows" :key="`timing-${row.label}`">
                        <div class="request-overview-label">{{ row.label }}</div>
                        <div class="request-overview-value" :title="row.value">{{ row.value }}</div>
                      </template>
                    </div>
                  </div>
                </div>

                <!-- Notes 视图 -->
                <div v-if="detailViewMode === 'notes'" id="detail-panel-notes" class="detail-scroll-container charles-detail-scroll" role="tabpanel" aria-labelledby="detail-tab-notes">
                  <div class="charles-detail-section">
                    <div class="charles-detail-title">备注</div>
                    <div class="charles-note-list">
                      <div v-for="note in requestNotes" :key="note" class="charles-note-item">
                        {{ note }}
                      </div>
                    </div>
                  </div>
                </div>

                <!-- Info 视图 -->
                <div v-if="detailViewMode === 'info'" id="detail-panel-info" class="detail-scroll-container" role="tabpanel" aria-labelledby="detail-tab-info">
                  <div class="section-block">
                    <div class="section-title"><span class="section-badge request-badge">请求信息</span></div>
                    <el-descriptions :column="1" border size="small">
                      <el-descriptions-item label="URL">{{ getDecodedUrl(selectedRequest.url) }}</el-descriptions-item>
                      <el-descriptions-item label="方法">{{ selectedRequest.method }}</el-descriptions-item>
                      <el-descriptions-item label="域名">{{ getRequestDomainDisplayText(selectedRequest) }}</el-descriptions-item>
                      <el-descriptions-item label="IP" v-if="getRequestIpText(selectedRequest) !== '-'">{{ getRequestIpText(selectedRequest) }}</el-descriptions-item>
                      <el-descriptions-item label="时间">{{ formatTime(selectedRequest.timestamp) }}</el-descriptions-item>
                      <el-descriptions-item label="来源" v-if="selectedRequest.source">{{ getRequestSourceLabel(selectedRequest.source) }}</el-descriptions-item>
                      <el-descriptions-item label="原请求" v-if="selectedRequest.replayed_from">{{ selectedRequest.replayed_from }}</el-descriptions-item>
                    </el-descriptions>
                  </div>
                  <div class="section-block">
                    <div class="section-title"><span class="section-badge response-badge">响应信息</span></div>
                    <el-descriptions :column="1" border size="small" v-if="hasResponseStatus(selectedRequest)">
                      <el-descriptions-item label="状态码">
                        <span class="status-tag" :class="getStatusCodeClass(selectedRequest.response_status)">{{ selectedRequest.response_status }}</span>
                      </el-descriptions-item>
                      <el-descriptions-item label="耗时">{{ getTimingTotalDuration(selectedRequest) }}</el-descriptions-item>
                      <el-descriptions-item label="响应类型" v-if="getResponseContentType(selectedRequest)">{{ getResponseContentType(selectedRequest) }}</el-descriptions-item>
                      <el-descriptions-item label="响应大小" v-if="hasResponseBodySize(selectedRequest)">{{ formatBytes(selectedRequest.response_body_size) }}</el-descriptions-item>
                    </el-descriptions>
                    <div v-else class="empty-content"><span class="empty-text">暂无响应</span></div>
                    <div v-if="selectedRequest.replay_error" class="empty-content replay-error">
                      <span class="empty-text">{{ selectedRequest.replay_error }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div v-else class="empty-state">
            <el-empty description="请选择请求查看详情" :image-size="64">
              <template #image><span class="capture-empty-icon is-detail"><el-icon :size="28"><Document /></el-icon></span></template>
              <p class="capture-empty-description">请求与响应、耗时和证书信息，都在这里。<br />选中请求后，还可重发、保存为 Mock 或生成用例。</p>
              <div class="capture-empty-shortcuts"><span><kbd>↑</kbd> <kbd>↓</kbd> 浏览请求</span><span><kbd>{{ shortcutModifier }} K</kbd> 搜索流量</span></div>
            </el-empty>
          </div>
        </el-card>
      </div>
    </div>
      <div class="monitor-status-bar" aria-label="抓包工作台状态">
        <div class="monitor-status-bar__cluster">
          <span class="status-pill" :class="getRuntimeStatusClass(captureStatus.isCapturing)">
            抓包 {{ captureStateText }}
          </span>
          <span class="status-pill" :class="getRuntimeStatusClass(captureStatus.isProxyRunning)">
            代理 {{ proxyStateText }}
          </span>
          <span class="status-pill" :class="wsStore.connected ? 'is-on' : 'is-muted'">
            WebSocket {{ wsStore.connected ? '已连接' : '未连接' }}
          </span>
        </div>

        <div class="monitor-status-bar__cluster monitor-status-bar__metrics">
          <span>显示 {{ filteredRequests.length }} / {{ wsStore.requests.length }}</span>
          <span>渲染 {{ renderedRequestCount }} 条</span>
          <span v-if="hiddenRequestCount > 0">隐藏 {{ hiddenRequestCount }} 条</span>
          <span>筛选：{{ activeFilterSummary }}</span>
        </div>

        <div class="monitor-status-bar__selected" :title="selectedRequestSummary">
          {{ selectedRequestSummary }}
        </div>
      </div>
  </div>

  <el-dialog
    v-model="showReplayDialog"
    title="编辑并重发"
    width="720px"
    :close-on-click-modal="false"
    class="replay-dialog"
  >
    <el-form :model="replayForm" label-width="92px">
      <el-form-item label="请求方法">
        <el-select v-model="replayForm.method" style="width: 160px">
          <el-option label="GET" value="GET" />
          <el-option label="POST" value="POST" />
          <el-option label="PUT" value="PUT" />
          <el-option label="PATCH" value="PATCH" />
          <el-option label="DELETE" value="DELETE" />
          <el-option label="HEAD" value="HEAD" />
          <el-option label="OPTIONS" value="OPTIONS" />
        </el-select>
      </el-form-item>
      <el-form-item label="URL">
        <el-input v-model="replayForm.url" placeholder="http://127.0.0.1:8090/health" />
      </el-form-item>
      <el-form-item label="请求头">
        <el-input v-model="replayHeadersText" type="textarea" :rows="7" spellcheck="false" />
      </el-form-item>
      <el-form-item label="请求体">
        <el-input v-model="replayForm.request_body" type="textarea" :rows="8" spellcheck="false" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="showReplayDialog = false">取消</el-button>
      <el-button type="primary" :loading="replayLoading" @click="submitRequestEditor">发送</el-button>
    </template>
  </el-dialog>

  <div
    v-if="requestContextMenu.visible"
    class="request-context-menu"
    :style="{ left: `${requestContextMenu.x}px`, top: `${requestContextMenu.y}px` }"
    role="menu"
    aria-label="请求快捷操作"
    @click.stop
    @contextmenu.prevent.stop
  >
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(copySelectedRequestUrl)">
      <el-icon><Link /></el-icon>
      <span>复制 URL</span>
    </button>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(copySelectedRequestHeaders)">
      <el-icon><Document /></el-icon>
      <span>复制请求头</span>
    </button>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(copySelectedResponseHeaders)">
      <el-icon><Document /></el-icon>
      <span>复制响应头</span>
    </button>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(copySelectedRequestBody)">
      <el-icon><Document /></el-icon>
      <span>复制请求体</span>
    </button>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(copySelectedResponseBody)">
      <el-icon><CopyDocument /></el-icon>
      <span>复制响应体</span>
    </button>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(copySelectedRawRequest)">
      <el-icon><Document /></el-icon>
      <span>复制原始请求</span>
    </button>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(copySelectedRawResponse)">
      <el-icon><Document /></el-icon>
      <span>复制原始响应</span>
    </button>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(copyCurl)">
      <el-icon><CopyDocument /></el-icon>
      <span>复制 cURL</span>
    </button>
    <div class="request-context-menu__separator" role="separator"></div>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(focusSelectedRequestDomain)">
      <el-icon><Filter /></el-icon>
      <span>仅显示此域名</span>
    </button>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(focusSelectedRequestPath)">
      <el-icon><Filter /></el-icon>
      <span>仅显示此路径</span>
    </button>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(clearMonitorFilters)">
      <el-icon><Close /></el-icon>
      <span>清除筛选</span>
    </button>
    <div class="request-context-menu__separator" role="separator"></div>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(() => replaySelectedRequest())">
      <el-icon><Refresh /></el-icon>
      <span>重发</span>
    </button>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(openReplayDialog)">
      <el-icon><Setting /></el-icon>
      <span>编辑重发</span>
    </button>
    <button type="button" class="request-context-menu__item" role="menuitem" @click="runRequestContextAction(saveToMock)">
      <el-icon><Plus /></el-icon>
      <span>转 Mock</span>
    </button>
  </div>

  <el-dialog
    v-model="showManualCopyDialog"
    :title="manualCopyTitle"
    width="760px"
    class="manual-copy-dialog"
    :close-on-click-modal="false"
    @opened="selectManualCopyText"
  >
    <el-input
      ref="manualCopyTextareaRef"
      v-model="manualCopyText"
      type="textarea"
      :rows="10"
      readonly
      spellcheck="false"
      class="manual-copy-textarea"
    />
    <template #footer>
      <el-button @click="showManualCopyDialog = false">关闭</el-button>
      <el-button type="primary" @click="copyManualCopyText">
        <el-icon><CopyDocument /></el-icon>
        复制
      </el-button>
    </template>
  </el-dialog>

  <!-- Mock 创建对话框 -->
  <el-dialog
    v-model="showMockDialog"
    title="保存到 Mock"
    width="600px"
    @close="handleMockDialogClose"
    :close-on-click-modal="false"
    class="mock-dialog"
  >
    <!-- Mock 表单内容 -->
    <el-form :model="mockForm" label-width="100px">
      <el-form-item label="规则名称">
        <el-input v-model="mockForm.name" placeholder="请输入规则名称" />
      </el-form-item>

      <el-form-item label="规则描述">
        <el-input v-model="mockForm.description" type="textarea" :rows="2" placeholder="可选描述" />
      </el-form-item>

      <el-form-item label="请求方法">
        <el-input v-model="mockForm.method" readonly />
      </el-form-item>

      <el-form-item label="URL 模式">
        <el-input v-model="mockForm.url_pattern" placeholder="支持通配符 *" />
      </el-form-item>

      <el-form-item label="请求头">
        <el-input v-model="mockRequestHeadersText" type="textarea" :rows="3" placeholder="JSON 格式" />
      </el-form-item>

      <el-form-item label="请求体">
        <el-input v-model="mockForm.request_body" type="textarea" :rows="4" placeholder="请求体内容" />
      </el-form-item>

      <el-form-item label="响应状态">
        <el-input-number
          v-model="mockForm.response_status"
          :min="100"
          :max="599"
          :step="1"
          controls-position="right"
          style="width: 160px"
        />
      </el-form-item>

      <el-form-item label="响应头">
        <el-input v-model="mockResponseHeadersText" type="textarea" :rows="3" placeholder="JSON 格式" spellcheck="false" />
      </el-form-item>

      <el-form-item label="响应体">
        <el-input v-model="mockForm.response_body" type="textarea" :rows="6" placeholder="响应内容" />
      </el-form-item>

       <el-form-item label="启用状态">
        <el-switch v-model="mockForm.is_enabled" />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="handleMockDialogClose">取消</el-button>
      <el-button type="primary" @click="saveMockRule" :loading="mockLoading">保存</el-button>
    </template>
  </el-dialog>

</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { registerWorkbenchAction } from '@/utils/workbenchActions'
import { useWebSocketStore, type RequestData } from '@/stores/websocket'
import { formatTimestamp } from '@/utils/timeUtils'
import { mockApi } from '@/utils/mockApi'
import { useAIWorkbenchStore } from '@/stores/aiWorkbench'
import { apiFetch, resolveBackendUrl } from '@/utils/request'
import { copyToClipboard as copyTextToClipboard } from '@/utils/requestUtils'
import { buildHarArchive, getHttpStatusText } from '@/utils/har'
import { buildQueryParamsJson, buildQueryParamsPayload } from '@/utils/queryParams'
import { buildCurlCommand } from '@/utils/curl'
import { hydrateRequestsForExport } from '@/utils/exportRequests'
import { buildTrafficExportFileName, sanitizeDownloadFilePart } from '@/utils/fileNames'
import { decodeHtmlEntities } from '@/utils/jsonDisplay'
import { getDisplayRequestBody, getRequestBody, getRequestContentType } from '@/utils/requestBodyDisplay'
import {
  TIMING_FIELD_GROUPS,
  formatResponseTime,
  getRawRequestField,
  getTimingConnectDuration,
  getTimingDnsDuration,
  getTimingDurationField,
  getTimingTlsDuration,
  getTimingTotalDuration,
  getTimingTotalDurationMs,
  getTimingWaitDuration,
  normalizeTimestampSeconds,
} from '@/utils/requestTiming'
import {
  normalizeRequestEditorMethod,
  parseRequestEditorHeaders,
  validateRequestEditorUrl
} from '@/utils/requestEditor'
import JsonViewer from '@/components/JsonViewer.vue'
import RegionSwitcher from '@/components/RegionSwitcher.vue'
import DomainFilter from '@/components/DomainFilter.vue'
import {
  Close, Refresh, Delete, Download,
  Document, CopyDocument, Plus, VideoPlay, VideoPause,
  Setting, SwitchButton, Location, Filter,
  ArrowRight, ArrowDown, Folder, Timer, Picture, MagicStick, Warning, Search, Link
} from '@element-plus/icons-vue'

const wsStore = useWebSocketStore()
const router = useRouter()
const route = useRoute()
const shortcutModifier = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'
const openConnectionGuide = () => window.dispatchEvent(new CustomEvent('netproxy:open-connection-guide'))

// 引用子组件
const regionSwitcherRef = ref<any>(null)
const domainFilterRef = ref<any>(null)
const layoutRef = ref<HTMLElement | null>(null)

// 状态
const searchKeyword = ref('')
const filterMethod = ref('')
const filterContentType = ref('')
const selectedRequestId = ref<string | null>(null)
const selectedRequest = computed<RequestData | null>(() => {
  if (!selectedRequestId.value) return null
  return wsStore.getRequestById(selectedRequestId.value)
})
type DetailViewMode = 'overview' | 'body' | 'headers' | 'ssl' | 'summary' | 'timing' | 'notes' | 'info'
type RequestListViewMode = 'domain' | 'table'

const detailTabs: Array<{ value: DetailViewMode; label: string }> = [
  { value: 'overview', label: '概览' },
  { value: 'body', label: '内容' },
  { value: 'headers', label: '请求头' },
  { value: 'ssl', label: 'SSL' },
  { value: 'summary', label: '概要' },
  { value: 'timing', label: '耗时' },
  { value: 'notes', label: '备注' },
  { value: 'info', label: '详情' }
]

const DETAIL_VIEW_MODE_STORAGE_KEY = 'netproxy.monitor.detailViewMode'
const REQUEST_LIST_VIEW_MODE_STORAGE_KEY = 'netproxy.monitor.requestListViewMode'
const isDetailViewMode = (value: unknown): value is DetailViewMode => (
  typeof value === 'string' && detailTabs.some((tab) => tab.value === value)
)
const isRequestListViewMode = (value: unknown): value is RequestListViewMode => value === 'domain' || value === 'table'
const getStoredDetailViewMode = (): DetailViewMode => {
  try {
    const storedMode = window.localStorage.getItem(DETAIL_VIEW_MODE_STORAGE_KEY)
    return isDetailViewMode(storedMode) ? storedMode : 'overview'
  } catch {
    return 'overview'
  }
}
const getStoredRequestListViewMode = (): RequestListViewMode => {
  try {
    const storedMode = window.localStorage.getItem(REQUEST_LIST_VIEW_MODE_STORAGE_KEY)
    return isRequestListViewMode(storedMode) ? storedMode : 'table'
  } catch {
    return 'table'
  }
}

const detailViewMode = ref<DetailViewMode>(getStoredDetailViewMode())
const requestListViewMode = ref<RequestListViewMode>(getStoredRequestListViewMode())
const expandedDomains = ref(new Set<string>())
const flashingDomains = ref(new Set<string>())
const imagePreviewErrors = ref<Set<string>>(new Set())
const flashTimeouts = new Map<string, number>()
let requestClickTimeout: number | null = null
const domainRenderLimit = 200
const requestTableRenderLimit = 1000
const PANEL_WIDTH_STORAGE_KEY = 'netproxy.monitor.requestListPanelWidth'
const DEFAULT_REQUEST_LIST_PANEL_WIDTH = 64
const MIN_REQUEST_LIST_PANEL_WIDTH = 38
const MAX_REQUEST_LIST_PANEL_WIDTH = 72
const MIN_REQUEST_LIST_PANEL_PX = 320
const MIN_REQUEST_DETAIL_PANEL_PX = 500
const PANEL_RESIZER_PX = 10
const UNKNOWN_DOMAIN_KEY = 'unknown'
const UNKNOWN_DOMAIN_LABEL = '未知域名'
const requestListPanelWidth = ref(DEFAULT_REQUEST_LIST_PANEL_WIDTH)
const isResizingPanels = ref(false)

const normalizeDomainCandidate = (value: unknown) => {
  let text = decodeHtmlEntities(String(value || '')).trim()
  if (!text || text.toLowerCase() === UNKNOWN_DOMAIN_KEY) return ''
  text = text.split(',')[0].trim()
  if (!text) return ''
  try {
    if (/^[a-z][a-z\d+.-]*:\/\//i.test(text)) {
      text = new URL(text).host
    } else if (text.startsWith('//')) {
      text = new URL(`http:${text}`).host
    }
  } catch {
    // 非 URL 的 Host / :authority 仍可作为域名候选。
  }
  text = text.replace(/\/.*$/, '').trim().replace(/\.$/, '')
  return text || ''
}

const getUrlHostCandidate = (value: unknown) => {
  const text = decodeHtmlEntities(String(value || '')).trim()
  if (!text) return ''
  try {
    if (/^[a-z][a-z\d+.-]*:\/\//i.test(text)) return new URL(text).host
    if (text.startsWith('//')) return new URL(`http:${text}`).host
  } catch {
    return ''
  }
  return ''
}

const getHeaderValueLoose = (headers: Record<string, any> | null | undefined, names: string[]) => {
  if (!headers) return ''
  const loweredNames = new Set(names.map(name => name.toLowerCase()))
  const match = Object.entries(headers).find(([key]) => loweredNames.has(String(key).toLowerCase()))
  return match ? String(match[1] || '') : ''
}

const getDomainDisplayText = (domain: string | null | undefined) => {
  const text = (domain || '').trim()
  return text && text !== UNKNOWN_DOMAIN_KEY ? text : UNKNOWN_DOMAIN_LABEL
}

const getRequestDomainKey = (request: RequestData | null | undefined) => {
  if (!request) return UNKNOWN_DOMAIN_KEY
  const rawRequest = request as unknown as Record<string, unknown>
  const candidates = [
    request.domain,
    getUrlHostCandidate(request.url),
    getUrlHostCandidate(request.path),
    getHeaderValueLoose(request.headers, ['host', ':authority', 'x-forwarded-host']),
    rawRequest.host,
    rawRequest.authority,
    rawRequest.server_name,
  ]
  const domain = candidates.map(normalizeDomainCandidate).find(Boolean)
  return domain || UNKNOWN_DOMAIN_KEY
}

const getRequestDomainDisplayText = (request: RequestData | null | undefined) => {
  return getDomainDisplayText(getRequestDomainKey(request))
}

// 抓包状态
const captureStatus = ref({
  isCapturing: false,
  isProxyRunning: false,
  isKnown: false,
  errorMessage: '抓包状态尚未确认'
})
const captureChanging = ref(false)
let captureTimer: ReturnType<typeof setTimeout> | undefined
let captureController: AbortController | null = null
let captureDisposed = false
const requestRefreshLoading = ref(false)
const requestClearLoading = ref(false)
const exportLoading = ref(false)
const aiLoading = ref(false)
const aiMode = ref<'test-cases' | 'error' | 'traffic' | ''>('')
const aiWorkbench = useAIWorkbenchStore()

// Mock 相关 (简略)
const showMockDialog = ref(false)
const mockLoading = ref(false)
const replayLoading = ref(false)
const showReplayDialog = ref(false)
const showManualCopyDialog = ref(false)
const requestContextMenu = ref({ visible: false, x: 0, y: 0 })
const requestDetailLoading = ref(false)
const requestDetailError = ref('')
const manualCopyTitle = ref('复制内容')
const manualCopyText = ref('')
const manualCopyTextareaRef = ref<any>(null)
const replayForm = ref({
  method: 'GET',
  url: '',
  request_body: ''
})
const replayHeadersText = ref('')
const mockForm = ref({
  name: '', description: '', method: 'GET', url_pattern: '',
  request_headers: {}, request_body: '', response_status: 200,
  response_headers: {}, response_body: '', delay_ms: 0, is_enabled: true
})
const mockRequestHeadersText = ref('')
const mockResponseHeadersText = ref('')
const defaultMockForm = { ...mockForm.value }

const hasActiveQuickFilters = computed(() => {
  return Boolean(filterMethod.value)
    || Boolean(filterContentType.value)
    || Boolean(searchKeyword.value.trim())
})

const monitorEmptyState = computed(() => {
  if (hasActiveQuickFilters.value) return {
    title: '没有匹配的请求',
    description: '当前方法、类型或关键词筛选下没有结果。清除筛选不会删除已捕获的请求。',
  }
  if (!captureStatus.value.isKnown) return {
    title: '尚未确认抓包连接',
    description: '未获取到服务状态。请确认后端已启动，再检查代理地址与端口；连接恢复后列表会自动更新。',
  }
  if (!captureStatus.value.isProxyRunning) return {
    title: '代理尚未运行',
    description: '先检查代理服务与设备连接设置，再从目标设备访问应用。',
  }
  if (!captureStatus.value.isCapturing) return {
    title: '抓包已暂停',
    description: '代理在线，但暂未记录流量。点击恢复抓包后，再从设备发起请求。',
  }
  return {
    title: '等待第一个请求',
    description: '将设备连接到代理后，访问需要调试的应用。如果始终没有流量，请检查 IP / 域名过滤与证书信任。',
  }
})

// 计算属性：按钮文本（响应子组件状态）
const regionEnabled = computed(() => regionSwitcherRef.value?.enableRegionSwitch ?? false)
const delayEnabled = computed(() => regionSwitcherRef.value?.delayEnabled ?? false)
const regionButtonText = computed(() => {
  if (!regionEnabled.value) return '地区: 已禁用'
  const region = regionSwitcherRef.value?.currentRegion
  return region ? `地区: ${region.display_name}` : '地区: 未选择'
})

const filterEnabled = computed(() => domainFilterRef.value?.enableFilter ?? false)
const domainButtonText = computed(() => {
  if (!filterEnabled.value) return '域名: 已禁用'
  const count = domainFilterRef.value?.domainList?.length || 0
  return count > 0 ? `域名: ${count}个` : '域名: 未配置'
})
const networkFilterButtonText = computed(() => domainButtonText.value.replace('域名:', 'IP/域名:'))

const captureStateText = computed(() => {
  if (!captureStatus.value.isKnown) return '状态未知'
  return captureStatus.value.isCapturing ? '运行中' : '已暂停'
})

const proxyStateText = computed(() => {
  if (!captureStatus.value.isKnown) return '状态未知'
  return captureStatus.value.isProxyRunning ? '运行中' : '已停止'
})

const getRuntimeStatusClass = (active: boolean) => {
  if (!captureStatus.value.isKnown) return 'is-unknown'
  return active ? 'is-on' : 'is-muted'
}

const normalizeCaptureStatus = (payload: any) => {
  if (payload?.success === false) {
    throw new Error(payload.message || payload.detail || '获取抓包状态失败')
  }
  const isCapturing = typeof payload?.is_capturing === 'boolean'
    ? payload.is_capturing
    : typeof payload?.is_running === 'boolean'
      ? payload.is_running
      : typeof payload?.enabled === 'boolean'
        ? payload.enabled
        : undefined
  const isProxyRunning = typeof payload?.is_proxy_running === 'boolean'
    ? payload.is_proxy_running
    : typeof payload?.proxy_running === 'boolean'
      ? payload.proxy_running
      : typeof payload?.is_running === 'boolean'
        ? payload.is_running
        : undefined
  if (typeof isCapturing !== 'boolean' || typeof isProxyRunning !== 'boolean') throw new Error('抓包状态响应不完整')
  captureStatus.value = {
    isCapturing,
    isProxyRunning,
    isKnown: true,
    errorMessage: ''
  }
}

const markCaptureStatusUnknown = (message = '抓包状态获取失败') => {
  captureStatus.value = {
    isCapturing: false,
    isProxyRunning: false,
    isKnown: false,
    errorMessage: message
  }
}

const fetchCaptureStatus = async () => {
  if (captureDisposed || captureChanging.value) return
  captureController?.abort()
  const controller = new AbortController()
  captureController = controller
  const timeout = setTimeout(() => controller.abort(), 10000)
  try {
    const response = await apiFetch('/capture/status', { signal: controller.signal })
    const payload = await response.json()
    if (!response.ok) throw new Error(payload.detail || payload.message || '获取抓包状态失败')
    if (!captureDisposed && captureController === controller) normalizeCaptureStatus(payload)
  } catch (error: any) {
    if (!captureDisposed && captureController === controller && !captureChanging.value) {
      console.warn('获取抓包状态失败，显示未知状态:', error)
      markCaptureStatusUnknown(error?.message || '获取抓包状态失败')
    }
  } finally {
    clearTimeout(timeout)
    if (!captureDisposed && !captureChanging.value && captureController === controller) captureTimer = setTimeout(fetchCaptureStatus, 3000)
  }
}
const changeCaptureState = async () => {
  if (captureChanging.value || !captureStatus.value.isKnown || !captureStatus.value.isProxyRunning) return
  captureChanging.value = true
  clearTimeout(captureTimer)
  captureController?.abort()
  const target = captureStatus.value.isCapturing ? 'stop' : 'start'
  try {
    const response = await apiFetch(`/capture/${target}`, { method: 'POST', signal: AbortSignal.timeout(10000) })
    const payload = await response.json()
    if (!response.ok) throw new Error(payload.detail || payload.message || '抓包状态更新失败')
    if (!captureDisposed) normalizeCaptureStatus(payload)
    ElMessage.success(target === 'start' ? '已开始抓包' : '已暂停抓包，现有请求仍保留')
  } catch (error: any) {
    if (!captureDisposed) markCaptureStatusUnknown(error?.message || '抓包状态更新失败')
    ElMessage.error(error?.message || '抓包状态更新失败，请刷新确认，不要连续提交')
  } finally {
    captureChanging.value = false
    if (!captureDisposed) void fetchCaptureStatus()
  }
}

const getSearchSourceLabel = (source?: string) => {
  if (!source || source === 'capture') return '实时抓包'
  if (source === 'replay') return '重发'
  if (source === 'compose') return '手动请求'
  return '其他来源'
}

const getSearchStatusLabel = (status?: string) => {
  if (status === 'completed') return '完成 成功'
  if (status === 'error') return '失败 异常'
  if (status === 'pending') return '进行中'
  return status || ''
}

const buildSearchTokens = (keyword: string) => decodeHtmlEntities(keyword)
  .toLowerCase()
  .split(/\s+/)
  .map(token => token.trim())
  .filter(Boolean)

const getSearchableRawFields = (request: RequestData) => {
  const rawRequest = request as unknown as Record<string, unknown>
  return [
    rawRequest.resolved_ip,
    rawRequest.remote_ip,
    rawRequest.server_ip,
    rawRequest.client_ip,
    rawRequest.client_address,
    rawRequest.client_addr,
    rawRequest.remote_address,
    rawRequest.server_address,
    rawRequest.upstream_address,
    rawRequest.host,
    rawRequest.authority,
    rawRequest.server_name,
    rawRequest.protocol,
    rawRequest.scheme,
  ].filter(value => value !== undefined && value !== null).map(String)
}

const buildSearchText = (request: RequestData) => {
  const requestHeaders = Object.entries(request.headers || {})
    .map(([key, value]) => `${key}: ${value}`)
    .join('\n')
  const responseHeaders = Object.entries(request.response_headers || {})
    .map(([key, value]) => `${key}: ${value}`)
    .join('\n')
  const totalDurationText = getTimingTotalDuration(request)
  return [
    request.id,
    request.method,
    request.url,
    getDecodedUrl(request.url),
    getRequestPathLabel(request.url),
    getRawRequestTarget(request.url),
    request.domain,
    getRequestDomainDisplayText(request),
    getHeaderValueLoose(request.headers, ['host', ':authority', 'x-forwarded-host']),
    request.path,
    request.status,
    getSearchStatusLabel(request.status),
    request.response_status !== undefined && request.response_status !== null ? `http ${request.response_status} ${request.response_status}` : '',
    getRequestTypeLabel(request),
    totalDurationText !== '-' ? totalDurationText : '',
    getSearchSourceLabel(request.source),
    ...getSearchableRawFields(request),
    requestHeaders,
    responseHeaders,
    request.request_body || '',
    decodeHtmlEntities(request.request_body || ''),
    request.response_body || '',
    decodeHtmlEntities(request.response_body || ''),
  ].join('\n').toLowerCase()
}

const getRequestTypeLabel = (request: RequestData | null | undefined) => {
  if (!request) return '-'
  if (isImageResponse(request)) {
    const type = getResponseContentType(request)
    const suffix = type.split('/')[1]
    return suffix ? suffix.toUpperCase() : '图片'
  }
  if (isBinaryResponse(request) || isBinaryRequestBody(request)) return '二进制'

  const contentType = (getResponseContentType(request) || getRequestContentType(request)).toLowerCase()
  const path = getRequestPathLabel(request.url).toLowerCase()
  if (contentType.includes('json') || path.endsWith('.json')) return 'JSON'
  if (contentType.includes('html') || path.endsWith('.html') || path === '/') return 'HTML'
  if (contentType.includes('javascript') || contentType.includes('ecmascript') || path.endsWith('.js')) return 'JS'
  if (contentType.includes('css') || path.endsWith('.css')) return 'CSS'
  if (contentType.includes('xml') || path.endsWith('.xml')) return 'XML'
  if (contentType.includes('text')) return 'TEXT'
  return contentType ? contentType.split('/').pop()?.toUpperCase() || '-' : '-'
}

const matchesContentTypeFilter = (request: RequestData, filter: string) => {
  if (!filter) return true
  const label = getRequestTypeLabel(request).toLowerCase()
  if (filter === 'image') return isImageResponse(request)
  if (filter === 'binary') return isBinaryResponse(request) || isBinaryRequestBody(request)
  return label === filter
}

const getRequestRuleLabel = (request: RequestData | null | undefined) => {
  if (!request) return '-'
  const rawRequest = request as unknown as Record<string, unknown>
  const ruleName = rawRequest.mock_rule_name || rawRequest.rule_name || rawRequest.matched_rule_name
  if (ruleName) return String(ruleName)
  if (request.source === 'replay') return '重发'
  if (request.source === 'compose') return '手动'
  return '-'
}

const filteredRequests = computed(() => {
  let requests = wsStore.requests

  if (searchKeyword.value) {
    const tokens = buildSearchTokens(searchKeyword.value)
    requests = requests.filter(req => {
      const text = buildSearchText(req)
      return tokens.every(token => text.includes(token))
    })
  }

  if (filterMethod.value) requests = requests.filter(req => req.method === filterMethod.value)
  if (filterContentType.value) requests = requests.filter(req => matchesContentTypeFilter(req, filterContentType.value))

  return requests
})

const treeData = computed(() => {
  const domainMap = new Map<string, {
    id: string
    label: string
    count: number
    children: RequestData[]
  }>()

  filteredRequests.value.forEach(req => {
    const domain = getRequestDomainKey(req)
    const id = `domain-${domain}`
    let group = domainMap.get(domain)
    if (!group) {
      group = { id, label: getRequestDomainDisplayText(req), count: 0, children: [] }
      domainMap.set(domain, group)
    }

    group.count += 1
    if (group.children.length >= domainRenderLimit) group.children.shift()
    group.children.push(req)
  })

  return Array.from(domainMap.values()).map(group => ({
    id: group.id,
    label: group.label,
    count: group.count,
    hiddenCount: Math.max(0, group.count - group.children.length),
    children: group.children.map(req => ({
      ...req,
      label: req.path,
      status_code: req.response_status
    }))
  }))
})

const compactTableRequests = computed(() => {
  const start = Math.max(0, filteredRequests.value.length - requestTableRenderLimit)
  return filteredRequests.value.slice(start)
})

const compactTableHiddenCount = computed(() => Math.max(0, filteredRequests.value.length - compactTableRequests.value.length))

const requestKeyboardNavigationList = computed(() => {
  if (requestListViewMode.value === 'table') return compactTableRequests.value
  return treeData.value.flatMap(group => expandedDomains.value.has(group.id) ? group.children : [])
})

const renderedRequestCount = computed(() => {
  if (requestListViewMode.value === 'table') return compactTableRequests.value.length
  return treeData.value.reduce((sum, group) => sum + group.children.length, 0)
})

const hiddenRequestCount = computed(() => {
  if (requestListViewMode.value === 'table') return compactTableHiddenCount.value
  return treeData.value.reduce((sum, group) => sum + group.hiddenCount, 0)
})

const requestListCountText = computed(() => {
  if (requestListViewMode.value === 'domain') {
    return `${treeData.value.length} 个域名 / ${filteredRequests.value.length} 个请求`
  }
  return `${filteredRequests.value.length} 个请求`
})

const activeFilterSummary = computed(() => {
  const filters: string[] = []
  if (filterMethod.value) filters.push(`方法 ${filterMethod.value}`)
  if (filterContentType.value) filters.push(`类型 ${filterContentType.value.toUpperCase()}`)
  if (searchKeyword.value.trim()) filters.push(`关键词「${searchKeyword.value.trim()}」`)
  return filters.length ? filters.join(' / ') : '无'
})

const selectedRequestSummary = computed(() => {
  const request = selectedRequest.value
  if (!request) return '未选中请求'

  const statusText = hasResponseStatus(request)
    ? `HTTP ${request.response_status}`
    : translateStatus(request.status)
  const totalDurationText = getTimingTotalDuration(request)
  const timeText = totalDurationText !== '-' ? ` · ${totalDurationText}` : ''
  return `${request.method} ${getRequestDomainDisplayText(request)}${getRequestPathLabel(request.url)} · ${statusText}${timeText}`
})

const selectedDetailEndpoint = computed(() => {
  const request = selectedRequest.value
  return request ? getDecodedUrl(request.url) : ''
})

const selectedDetailStatusText = computed(() => {
  const request = selectedRequest.value
  if (!request) return '-'
  return hasResponseStatus(request) ? getOverviewStatusText(request) : translateStatus(request.status)
})

const selectedDetailMetaItems = computed<RequestOverviewRow[]>(() => {
  const request = selectedRequest.value
  if (!request) return []

  return [
    { label: '域名', value: getOverviewValue(getRequestDomainDisplayText(request)) },
    { label: '协议', value: getRequestProtocolLabel(request.url) },
    { label: '耗时', value: getTimingTotalDuration(request) },
    { label: '大小', value: getRequestListSizeText(request) },
  ]
})

watch(
  () => filteredRequests.value[filteredRequests.value.length - 1],
  (request) => {
    if (request && expandedDomains.value.size === 0) {
      expandedDomains.value.add(`domain-${getRequestDomainKey(request)}`)
    }
  },
  { immediate: true }
)

const clampRequestListPanelWidth = (width: number) => {
  if (!Number.isFinite(width)) return DEFAULT_REQUEST_LIST_PANEL_WIDTH
  let minWidth = MIN_REQUEST_LIST_PANEL_WIDTH
  let maxWidth = MAX_REQUEST_LIST_PANEL_WIDTH
  const layoutWidth = layoutRef.value?.getBoundingClientRect().width || 0
  if (layoutWidth > 0) {
    minWidth = Math.max(minWidth, (MIN_REQUEST_LIST_PANEL_PX / layoutWidth) * 100)
    maxWidth = Math.min(
      maxWidth,
      ((layoutWidth - MIN_REQUEST_DETAIL_PANEL_PX - PANEL_RESIZER_PX) / layoutWidth) * 100
    )
  }
  if (maxWidth < minWidth) return Math.min(MAX_REQUEST_LIST_PANEL_WIDTH, Math.max(MIN_REQUEST_LIST_PANEL_WIDTH, width))
  return Math.min(maxWidth, Math.max(minWidth, width))
}

const setRequestListPanelWidth = (width: number, persist = true) => {
  const nextWidth = Math.round(clampRequestListPanelWidth(width) * 10) / 10
  requestListPanelWidth.value = nextWidth
  if (persist) {
    try {
      window.localStorage.setItem(PANEL_WIDTH_STORAGE_KEY, String(nextWidth))
    } catch {
      // 存储不可用时仍保持当前会话内的布局宽度。
    }
  }
}

const loadRequestListPanelWidth = () => {
  try {
    const rawWidth = window.localStorage.getItem(PANEL_WIDTH_STORAGE_KEY)
    if (rawWidth === null || rawWidth.trim() === '') return
    const storedWidth = Number(rawWidth)
    if (Number.isFinite(storedWidth)) {
      setRequestListPanelWidth(storedWidth, false)
    }
  } catch {
    // 忽略隐私模式或存储被禁用的场景。
  }
}

const restoreRequestListPanelWidth = async () => {
  await nextTick()
  loadRequestListPanelWidth()
  window.requestAnimationFrame(() => {
    loadRequestListPanelWidth()
  })
}

const focusDetailTab = async (mode: DetailViewMode) => {
  await nextTick()
  document.querySelector<HTMLElement>(`.detail-tab-item[data-detail-tab="${mode}"]`)?.focus()
}

const setDetailViewMode = (mode: DetailViewMode) => {
  if (!isDetailViewMode(mode)) return
  detailViewMode.value = mode
  try {
    window.localStorage.setItem(DETAIL_VIEW_MODE_STORAGE_KEY, mode)
  } catch {
    // 忽略隐私模式或存储被禁用的场景，页签本次仍会保持。
  }
}

const setRequestListViewMode = (mode: RequestListViewMode) => {
  if (!isRequestListViewMode(mode)) return
  requestListViewMode.value = mode
  try {
    window.localStorage.setItem(REQUEST_LIST_VIEW_MODE_STORAGE_KEY, mode)
  } catch {
    // 忽略存储不可用，当前页面内仍会保持用户选择。
  }
}

const handleDetailTabKeydown = (event: KeyboardEvent, mode: DetailViewMode) => {
  const currentIndex = detailTabs.findIndex((tab) => tab.value === mode)
  if (currentIndex < 0) return

  let nextIndex: number | null = null
  if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
    nextIndex = (currentIndex - 1 + detailTabs.length) % detailTabs.length
  } else if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
    nextIndex = (currentIndex + 1) % detailTabs.length
  } else if (event.key === 'Home') {
    nextIndex = 0
  } else if (event.key === 'End') {
    nextIndex = detailTabs.length - 1
  } else if (event.key === 'Enter' || event.key === ' ') {
    nextIndex = currentIndex
  }

  if (nextIndex === null) return
  event.preventDefault()
  const nextMode = detailTabs[nextIndex].value
  setDetailViewMode(nextMode)
  void focusDetailTab(nextMode)
}

const updatePanelWidthFromClientX = (clientX: number) => {
  const rect = layoutRef.value?.getBoundingClientRect()
  if (!rect || rect.width <= 0) return
  const width = ((clientX - rect.left) / rect.width) * 100
  setRequestListPanelWidth(width)
}

const stopPanelResize = () => {
  if (!isResizingPanels.value) return
  isResizingPanels.value = false
  document.body.style.cursor = ''
  document.body.style.userSelect = ''
  window.removeEventListener('pointermove', handlePanelResizeMove)
  window.removeEventListener('pointerup', stopPanelResize)
  window.removeEventListener('pointercancel', stopPanelResize)
}

const handlePanelResizeMove = (event: PointerEvent) => {
  if (!isResizingPanels.value) return
  event.preventDefault()
  updatePanelWidthFromClientX(event.clientX)
}

const startPanelResize = (event: PointerEvent) => {
  if (window.matchMedia('(max-width: 1024px)').matches) return
  event.preventDefault()
  isResizingPanels.value = true
  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
  updatePanelWidthFromClientX(event.clientX)
  window.addEventListener('pointermove', handlePanelResizeMove)
  window.addEventListener('pointerup', stopPanelResize)
  window.addEventListener('pointercancel', stopPanelResize)
}

const handlePanelResizeKeydown = (event: KeyboardEvent) => {
  const step = event.shiftKey ? 5 : 2
  if (event.key === 'ArrowLeft') {
    event.preventDefault()
    setRequestListPanelWidth(requestListPanelWidth.value - step)
  } else if (event.key === 'ArrowRight') {
    event.preventDefault()
    setRequestListPanelWidth(requestListPanelWidth.value + step)
  } else if (event.key === 'Home') {
    event.preventDefault()
    setRequestListPanelWidth(MIN_REQUEST_LIST_PANEL_WIDTH)
  } else if (event.key === 'End') {
    event.preventDefault()
    setRequestListPanelWidth(MAX_REQUEST_LIST_PANEL_WIDTH)
  }
}

// 文本处理
const buildHeadersText = (headers: Record<string, any> | null | undefined) => {
  if (!headers || Object.keys(headers).length === 0) return ''
  const text = Object.entries(headers).map(([key, value]) => `${key}: ${value}`).join('\n')
  return decodeHtmlEntities(text)
}

const requestHeadersText = computed(() => buildHeadersText(selectedRequest.value?.headers))

const responseHeadersText = computed(() => buildHeadersText(selectedRequest.value?.response_headers))

const joinHttpMessageParts = (startLine: string, headersText: string, bodyText = '') => {
  const parts = [startLine]
  if (headersText) parts.push(headersText)
  parts.push('')
  if (bodyText) parts.push(bodyText)
  return parts.join('\n')
}

const buildRawRequestText = (request: RequestData) => {
  return joinHttpMessageParts(
    `${(request.method || 'GET').toUpperCase()} ${getRawRequestTarget(request.url)} HTTP/1.1`,
    buildHeadersText(request.headers),
    getRequestBody(request) || ''
  )
}

const buildRawResponseText = (request: RequestData) => {
  const status = hasResponseStatus(request) ? Number(request.response_status) : 0
  const statusText = getHttpStatusText(status)
  return joinHttpMessageParts(
    `HTTP/1.1 ${status}${statusText ? ` ${statusText}` : ''}`,
    buildHeadersText(request.response_headers),
    decodeHtmlEntities(request.response_body || '')
  )
}

const getDecodedUrl = (url: string) => decodeHtmlEntities(url || '')

const parseJsonObject = (text: string, label: string) => {
  const trimmed = text.trim()
  if (!trimmed) return {}
  const value = JSON.parse(trimmed)
  if (!value || Array.isArray(value) || typeof value !== 'object') {
    throw new Error(`${label}必须是 JSON 对象`)
  }
  return value
}

const getRequestPathLabel = (url: string) => {
  const decodedUrl = getDecodedUrl(url)
  try {
    return new URL(decodedUrl).pathname || decodedUrl || '/'
  } catch {
    return decodedUrl || '/'
  }
}

const getRawRequestTarget = (url: string) => {
  const decodedUrl = getDecodedUrl(url)
  try {
    const parsed = new URL(decodedUrl)
    return `${parsed.pathname || '/'}${parsed.search || ''}`
  } catch {
    return decodedUrl || '/'
  }
}

const getRequestProtocolLabel = (url: string) => {
  const decodedUrl = getDecodedUrl(url)
  try {
    return new URL(decodedUrl).protocol.replace(':', '').toUpperCase() || 'HTTP'
  } catch {
    return 'HTTP'
  }
}

const getRequestQueryParams = (request: RequestData | null | undefined) => {
  if (!request) return null
  return buildQueryParamsJson(getDecodedUrl(request.url))
}

const joinContentMeta = (parts: Array<string | false | null | undefined>) => {
  return parts.filter(Boolean).join(' · ') || '-'
}

const getQueryParamsMetaText = (request: RequestData | null | undefined) => {
  const params = request ? buildQueryParamsPayload(getDecodedUrl(request.url)) : null
  if (!params) return '无参数'
  return `${Object.keys(params).length} 项`
}

const getHeaderValue = (headers: Record<string, any> | undefined, name: string) => {
  if (!headers) return ''
  const target = name.toLowerCase()
  const match = Object.entries(headers).find(([key]) => key.toLowerCase() === target)
  return match ? String(match[1] || '') : ''
}

const getResponseContentType = (request: RequestData | null | undefined) => {
  if (!request) return ''
  return (request.response_content_type || getHeaderValue(request.response_headers, 'content-type')).split(';')[0].trim().toLowerCase()
}

const hasResponseStatus = (request: RequestData | null | undefined) => {
  return request?.response_status !== undefined && request.response_status !== null
}

const hasResponseTime = (request: RequestData | null | undefined) => {
  return request?.response_time !== undefined && request.response_time !== null
}

const hasResponseBodySize = (request: RequestData | null | undefined) => {
  return request?.response_body_size !== undefined && request.response_body_size !== null
}

const hasRequestBodySize = (request: RequestData | null | undefined) => {
  return request?.request_body_size !== undefined && request.request_body_size !== null
}

const isRequestBodyTruncated = (request: RequestData | null | undefined) => {
  return Boolean(request?.request_body_truncated)
}

const isBinaryRequestBody = (request: RequestData | null | undefined) => {
  if (!request) return false
  return request.request_body_kind === 'binary'
}

const hasRequestBodyContent = (request: RequestData | null | undefined) => {
  if (isBinaryRequestBody(request)) {
    return request?.request_body_available === true || !hasRequestBodySize(request) || Number(request?.request_body_size) > 0
  }
  return Boolean(getRequestBody(request))
}

const isResponseBodyTruncated = (request: RequestData | null | undefined) => {
  return Boolean(request?.response_body_truncated)
}

const isRequestPayloadTruncated = (request: RequestData | null | undefined) => {
  return isRequestBodyTruncated(request) || isResponseBodyTruncated(request)
}

const hasResponseHeaders = (request: RequestData | null | undefined) => {
  return Boolean(request?.response_headers && Object.keys(request.response_headers).length > 0)
}

const getHeaderCount = (headers: Record<string, any> | null | undefined) => {
  return headers ? Object.keys(headers).length : 0
}

const hasTextResponseBody = (request: RequestData | null | undefined) => {
  return !isImageResponse(request) && !isBinaryResponse(request) && request?.response_body !== undefined && request.response_body !== null && request.response_body !== ''
}

const getRequestListSizeText = (request: RequestData | null | undefined) => {
  if (hasResponseBodySize(request)) return formatBytes(request?.response_body_size as number)
  if (hasRequestBodySize(request)) return formatBytes(request?.request_body_size as number)
  return '-'
}

const getEmptyResponseText = (request: RequestData | null | undefined) => {
  if (!request) return '无响应体'
  if (!hasResponseStatus(request)) return '暂无响应'
  if (request.response_status === 204) return '无响应体（204 No Content）'
  if (request.response_status === 304) return '无响应体（304 Not Modified）'
  if (hasResponseBodySize(request) && Number(request.response_body_size) === 0) return '响应体为空（0 B）'
  return '响应体为空'
}

const getResponseMetaText = (request: RequestData | null | undefined) => {
  if (!request) return ''
  const parts = []
  if (hasResponseStatus(request)) parts.push(`HTTP ${request.response_status}`)
  if (hasResponseTime(request)) parts.push(formatResponseTime(request.response_time))
  if (getResponseContentType(request)) parts.push(getResponseContentType(request))
  if (hasResponseBodySize(request)) parts.push(formatBytes(request.response_body_size as number))
  return parts.join(' · ')
}

const getRequestBodyMetaText = (request: RequestData | null | undefined) => {
  if (!request) return '-'
  if (isBinaryRequestBody(request)) {
    return joinContentMeta([
      '二进制',
      getRequestContentType(request),
      hasRequestBodySize(request) && formatBytes(request.request_body_size as number),
    ])
  }
  if (!getRequestBody(request)) {
    return joinContentMeta([
      '无正文',
      getRequestContentType(request),
      hasRequestBodySize(request) && formatBytes(request.request_body_size as number),
    ])
  }
  return joinContentMeta([
    getRequestContentType(request) || '文本',
    hasRequestBodySize(request) && formatBytes(request.request_body_size as number),
    isRequestBodyTruncated(request) && '已截断',
  ])
}

const getResponseBodyMetaText = (request: RequestData | null | undefined) => {
  if (!request) return '-'
  if (isImageResponse(request)) {
    return joinContentMeta([
      '图片',
      getResponseContentType(request),
      hasResponseBodySize(request) && formatBytes(request.response_body_size as number),
    ])
  }
  if (isBinaryResponse(request)) {
    return joinContentMeta([
      '二进制',
      getResponseContentType(request),
      hasResponseBodySize(request) && formatBytes(request.response_body_size as number),
    ])
  }
  if (!hasTextResponseBody(request)) return getResponseMetaText(request) || '无正文'
  return joinContentMeta([
    getResponseContentType(request) || '文本',
    hasResponseBodySize(request) && formatBytes(request.response_body_size as number),
    isResponseBodyTruncated(request) && '已截断',
  ])
}

type RequestOverviewRow = {
  label: string
  value: string
}

type RequestOverviewMetric = RequestOverviewRow & {
  tone: 'neutral' | 'success' | 'warning' | 'danger'
}

type RequestOverviewSection = {
  title: string
  rows: RequestOverviewRow[]
}

const getOverviewValue = (value: unknown) => {
  if (value === undefined || value === null || value === '') return '-'
  if (typeof value === 'string') return decodeHtmlEntities(value)
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

const getOverviewRawField = (request: RequestData, fieldNames: string[]) => {
  const value = getRawRequestField(request, fieldNames)
  return value === undefined ? '-' : getOverviewValue(value)
}

const hasTimingTotalDuration = (request: RequestData | null | undefined) => {
  return Boolean(request && getTimingTotalDuration(request) !== '-')
}

const getOverviewTimestampField = (request: RequestData, fieldNames: string[], fallback = '-') => {
  const value = getRawRequestField(request, fieldNames)
  const timestamp = normalizeTimestampSeconds(value)
  if (timestamp !== null) return formatTime(timestamp)
  if (value !== undefined) return getOverviewValue(value)
  return fallback
}

const getOverviewStatusText = (request: RequestData) => {
  if (!hasResponseStatus(request)) return translateStatus(request.status)
  const statusCode = Number(request.response_status)
  const statusText = getHttpStatusText(statusCode)
  return statusText ? `${statusCode} ${statusText}` : String(statusCode)
}

const isHttpsRequest = (request: RequestData | null | undefined) => {
  if (!request) return false
  return getDecodedUrl(request.url).toLowerCase().startsWith('https://')
}

const getOverviewRemoteAddress = (request: RequestData) => {
  const rawRemote = getOverviewRawField(request, ['remote_address', 'server_address', 'upstream_address'])
  if (rawRemote !== '-') return rawRemote

  const domain = getRequestDomainDisplayText(request)
  const resolvedIp = getOverviewRawField(request, ['resolved_ip', 'remote_ip', 'server_ip'])
  let port = ''
  try {
    const parsedUrl = new URL(getDecodedUrl(request.url))
    port = parsedUrl.port || (parsedUrl.protocol === 'https:' ? '443' : '80')
  } catch {
    port = ''
  }

  const hostText = port ? `${domain}:${port}` : domain
  return resolvedIp !== '-' ? `${hostText} / ${resolvedIp}` : hostText
}

const getRequestIpText = (request: RequestData) => getOverviewRawField(request, ['resolved_ip', 'remote_ip', 'server_ip'])

const getOverviewSslText = (request: RequestData) => {
  if (!isHttpsRequest(request)) return '-'
  const rawSslText = getOverviewRawField(request, ['tls_version', 'ssl_version', 'cipher_suite', 'ssl'])
  return rawSslText === '-' ? 'HTTPS' : rawSslText
}

const getOverviewRequestBodyText = (request: RequestData) => {
  if (isBinaryRequestBody(request)) return isRequestBodyTruncated(request) ? '二进制（预览截断）' : '二进制'
  if (getRequestBody(request)) return isRequestBodyTruncated(request) ? '文本（预览截断）' : '文本'
  return '无请求体'
}

const getOverviewResponseBodyText = (request: RequestData) => {
  if (isImageResponse(request)) return isResponseBodyTruncated(request) ? '图片（预览截断）' : '图片'
  if (isBinaryResponse(request)) return isResponseBodyTruncated(request) ? '二进制（预览截断）' : '二进制'
  if (hasTextResponseBody(request)) return isResponseBodyTruncated(request) ? '文本（预览截断）' : '文本'
  return getEmptyResponseText(request)
}

const getOverviewStatusTone = (request: RequestData): RequestOverviewMetric['tone'] => {
  if (!hasResponseStatus(request)) return request.status === 'error' ? 'danger' : 'neutral'
  const status = Number(request.response_status)
  if (status >= 500) return 'danger'
  if (status >= 400) return 'warning'
  if (status >= 200 && status < 400) return 'success'
  return 'neutral'
}

const requestOverviewSummaryMetrics = computed<RequestOverviewMetric[]>(() => {
  const request = selectedRequest.value
  if (!request) return []
  const totalDurationText = getTimingTotalDuration(request)
  const totalDurationMs = getTimingTotalDurationMs(request)

  return [
    {
      label: '响应码',
      value: hasResponseStatus(request) ? getOverviewStatusText(request) : translateStatus(request.status),
      tone: getOverviewStatusTone(request),
    },
    {
      label: '总耗时',
      value: totalDurationText,
      tone: totalDurationMs !== null && totalDurationMs >= 1000 ? 'warning' : 'neutral',
    },
    {
      label: '协议',
      value: getRequestProtocolLabel(request.url),
      tone: 'neutral',
    },
    {
      label: '请求体',
      value: hasRequestBodySize(request) ? formatBytes(request.request_body_size as number) : getOverviewRequestBodyText(request),
      tone: 'neutral',
    },
    {
      label: '响应体',
      value: hasResponseBodySize(request) ? formatBytes(request.response_body_size as number) : getOverviewResponseBodyText(request),
      tone: 'neutral',
    },
  ]
})

const requestSslRows = computed<RequestOverviewRow[]>(() => {
  const request = selectedRequest.value
  if (!request) return []

  return [
    { label: '状态', value: isHttpsRequest(request) ? '已启用' : '未使用 HTTPS' },
    { label: '协议', value: getRequestProtocolLabel(request.url) },
    { label: 'TLS 版本', value: getOverviewRawField(request, ['tls_version', 'ssl_version']) },
    { label: '加密套件', value: getOverviewRawField(request, ['cipher_suite', 'cipher']) },
    { label: 'ALPN', value: getOverviewRawField(request, ['alpn']) },
    { label: '主机', value: getOverviewValue(getRequestDomainDisplayText(request)) },
    { label: '远端地址', value: getOverviewRemoteAddress(request) },
    { label: 'SNI', value: getOverviewRawField(request, ['sni', 'server_name', 'tls_sni']) },
    { label: '证书主题', value: getOverviewRawField(request, ['certificate_subject', 'cert_subject', 'server_cert_subject']) },
    { label: '证书颁发者', value: getOverviewRawField(request, ['certificate_issuer', 'cert_issuer', 'server_cert_issuer']) },
    { label: '证书有效期', value: getOverviewRawField(request, ['certificate_validity', 'cert_validity', 'cert_not_after']) },
  ]
})

const requestSslEmptyText = computed(() => {
  const request = selectedRequest.value
  if (!request || isHttpsRequest(request)) return ''
  return '当前请求不是 HTTPS 请求，因此没有 SSL 握手和证书信息。'
})

const requestSummaryRows = computed<RequestOverviewRow[]>(() => {
  const request = selectedRequest.value
  if (!request) return []

  return [
    { label: 'URL', value: getOverviewValue(getDecodedUrl(request.url)) },
    { label: '方法', value: getOverviewValue(request.method) },
    { label: '状态', value: hasResponseStatus(request) ? getOverviewStatusText(request) : translateStatus(request.status) },
    { label: '协议', value: getRequestProtocolLabel(request.url) },
    { label: '域名', value: getOverviewValue(getRequestDomainDisplayText(request)) },
    { label: '路径', value: getOverviewValue(getRequestPathLabel(request.url)) },
    { label: '请求头', value: `${getHeaderCount(request.headers)} 项` },
    { label: '响应头', value: hasResponseHeaders(request) ? `${getHeaderCount(request.response_headers)} 项` : '无响应头' },
    { label: '请求体', value: hasRequestBodySize(request) ? formatBytes(request.request_body_size as number) : getOverviewRequestBodyText(request) },
    { label: '响应体', value: hasResponseBodySize(request) ? formatBytes(request.response_body_size as number) : getOverviewResponseBodyText(request) },
    { label: '来源', value: request.source ? getRequestSourceLabel(request.source) : '-' },
  ]
})

const requestTimingRows = computed<RequestOverviewRow[]>(() => {
  const request = selectedRequest.value
  if (!request) return []

  return [
    { label: '请求开始时间', value: getOverviewTimestampField(request, [...TIMING_FIELD_GROUPS.requestStart], request.timestamp !== undefined && request.timestamp !== null ? formatTime(request.timestamp) : '-') },
    { label: 'DNS', value: getTimingDnsDuration(request) },
    { label: '连接', value: getTimingConnectDuration(request) },
    { label: 'TLS 握手', value: getTimingTlsDuration(request) },
    { label: '请求发送', value: getTimingDurationField(request, [...TIMING_FIELD_GROUPS.send], [...TIMING_FIELD_GROUPS.requestStart], [...TIMING_FIELD_GROUPS.requestEnd]) },
    { label: '等待响应', value: getTimingWaitDuration(request) },
    { label: '响应接收', value: getTimingDurationField(request, [...TIMING_FIELD_GROUPS.receive], [...TIMING_FIELD_GROUPS.responseStart], [...TIMING_FIELD_GROUPS.responseEnd]) },
    { label: '总耗时', value: getTimingTotalDuration(request) },
  ]
})

const requestNotes = computed(() => {
  const request = selectedRequest.value
  if (!request) return ['暂无备注']

  const notes: string[] = []
  if (request.replay_error) notes.push(`重发失败：${request.replay_error}`)
  if (isRequestPayloadTruncated(request)) notes.push('正文预览已截断，已尝试加载完整详情。')
  if (!hasResponseStatus(request)) notes.push('当前请求暂无响应结果。')
  if (request.replayed_from) notes.push(`该请求重发自：${request.replayed_from}`)
  if (request.source === 'compose') notes.push('该请求由「手动请求」创建。')
  if (request.source === 'replay') notes.push('该请求由「重发」创建。')
  if (notes.length === 0) notes.push('暂无备注')
  return notes
})

const requestOverviewSections = computed<RequestOverviewSection[]>(() => {
  const request = selectedRequest.value
  if (!request) return []

  return [
    {
      title: '基础信息',
      rows: [
        { label: 'URL', value: getOverviewValue(getDecodedUrl(request.url)) },
        { label: '方法', value: getOverviewValue(request.method) },
        { label: '状态', value: getOverviewStatusText(request) },
        { label: '响应码', value: hasResponseStatus(request) ? getOverviewStatusText(request) : '-' },
        { label: '域名', value: getOverviewValue(getRequestDomainDisplayText(request)) },
        { label: '路径', value: getOverviewValue(getRequestPathLabel(request.url)) },
        { label: '来源', value: request.source ? getRequestSourceLabel(request.source) : '-' },
      ],
    },
    {
      title: '连接',
      rows: [
        { label: '协议', value: getRequestProtocolLabel(request.url) },
        { label: '客户端地址', value: getOverviewRawField(request, ['client_address', 'client_addr', 'source_address']) },
        { label: '本地出口', value: getOverviewRawField(request, ['source_address']) },
        { label: '远端地址', value: getOverviewRemoteAddress(request) },
        { label: 'SSL', value: getOverviewSslText(request) },
        { label: '标签', value: request.replayed_from ? `重发自 ${request.replayed_from}` : '-' },
      ],
    },
    {
      title: '时间',
      rows: [
        { label: '请求开始时间', value: getOverviewTimestampField(request, [...TIMING_FIELD_GROUPS.requestStart], request.timestamp !== undefined && request.timestamp !== null ? formatTime(request.timestamp) : '-') },
        { label: '总耗时', value: getTimingTotalDuration(request) },
        { label: 'DNS', value: getTimingDnsDuration(request) },
        { label: '连接', value: getTimingConnectDuration(request) },
        { label: 'TLS 握手', value: getTimingTlsDuration(request) },
        { label: '请求发送', value: getTimingDurationField(request, [...TIMING_FIELD_GROUPS.send], [...TIMING_FIELD_GROUPS.requestStart], [...TIMING_FIELD_GROUPS.requestEnd]) },
        { label: '等待响应', value: getTimingWaitDuration(request) },
        { label: '响应接收', value: getTimingDurationField(request, [...TIMING_FIELD_GROUPS.receive], [...TIMING_FIELD_GROUPS.responseStart], [...TIMING_FIELD_GROUPS.responseEnd]) },
      ],
    },
    {
      title: '大小与内容',
      rows: [
        { label: '请求 Content-Type', value: getRequestContentType(request) || '-' },
        { label: '请求体大小', value: hasRequestBodySize(request) ? formatBytes(request.request_body_size as number) : '-' },
        { label: '请求体类型', value: getOverviewRequestBodyText(request) },
        { label: '响应 Content-Type', value: getResponseContentType(request) || '-' },
        { label: '响应体大小', value: hasResponseBodySize(request) ? formatBytes(request.response_body_size as number) : '-' },
        { label: '响应体类型', value: getOverviewResponseBodyText(request) },
      ],
    },
  ]
})

const getRequestSourceLabel = (source: string) => {
  if (!source || source === 'capture') return '实时抓包'
  if (source === 'replay') return '重发'
  if (source === 'compose') return '手动请求'
  return '其他来源'
}

const isImageResponse = (request: RequestData | null | undefined) => {
  if (!request) return false
  return request.response_body_kind === 'image' || getResponseContentType(request).startsWith('image/')
}

const isBinaryResponse = (request: RequestData | null | undefined) => {
  if (!request) return false
  return request.response_body_kind === 'binary'
}

const getBinaryResponseReason = (request: RequestData | null | undefined) => {
  const meta = getResponseMetaText(request)
  return meta ? `二进制响应未以内联文本展示（${meta}）` : '二进制响应未以内联文本展示'
}

const getBinaryRequestBodyReason = (request: RequestData | null | undefined) => {
  const parts = []
  if (getRequestContentType(request)) parts.push(getRequestContentType(request))
  if (hasRequestBodySize(request)) parts.push(formatBytes(request?.request_body_size as number))
  const meta = parts.join(' · ')
  return meta ? `二进制请求体未以内联文本展示（${meta}）` : '二进制请求体未以内联文本展示'
}

const formatBytes = (bytes: number) => {
  if (!Number.isFinite(bytes) || bytes < 0) return '-'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

const getImagePreviewReason = (request: RequestData | null | undefined) => {
  if (request && imagePreviewErrors.value.has(String(request.id))) return '图片预览已过期或加载失败，请刷新列表后重试'
  return request?.response_image_preview_reason || '图片响应已识别，但没有可用预览'
}

const getImagePreviewSrc = (request: RequestData | null | undefined) => {
  if (!request) return ''
  if (request.response_image_data_url) return request.response_image_data_url
  if (request.response_image_preview_url) return resolveBackendUrl(request.response_image_preview_url)
  return ''
}

const isImagePreviewFailed = (request: RequestData | null | undefined) => {
  return Boolean(request && imagePreviewErrors.value.has(String(request.id)))
}

const markImagePreviewFailed = (request: RequestData | null | undefined) => {
  if (!request) return
  imagePreviewErrors.value = new Set(imagePreviewErrors.value).add(String(request.id))
}

const getManualCopyTextarea = () => {
  return manualCopyTextareaRef.value?.textarea as HTMLTextAreaElement | undefined
}

const selectManualCopyText = () => {
  const textarea = getManualCopyTextarea()
  if (!textarea) return
  textarea.focus()
  textarea.select()
  textarea.setSelectionRange(0, textarea.value.length)
}

const openManualCopyDialog = async (text: string, title: string) => {
  manualCopyText.value = text
  manualCopyTitle.value = title
  showManualCopyDialog.value = true
  await nextTick()
  window.setTimeout(selectManualCopyText, 0)
}

const copyManualCopyText = async () => {
  const result = await copyTextToClipboard(manualCopyText.value, {
    manualCopyTarget: getManualCopyTextarea() || null
  })
  if (result === 'copied') {
    ElMessage.success('已复制')
    showManualCopyDialog.value = false
  } else if (result === 'selected') {
    ElMessage.info('内容已选中，请使用系统复制命令')
  } else {
    ElMessage.error('复制失败，请手动复制')
  }
}

// 操作方法
const openRegionDialog = () => regionSwitcherRef.value?.openRegionDialog()
const openDelayDialog = () => regionSwitcherRef.value?.openDelayDialog()
const toggleRegionSwitch = () => regionSwitcherRef.value?.handleSwitchToggle(!regionEnabled.value)
const handleRegionCommand = (command: string) => {
  if (command === 'toggle') {
    toggleRegionSwitch()
    return
  }
  if (command === 'delay') {
    openDelayDialog()
    return
  }
  openRegionDialog()
}

const openFilterDialog = () => domainFilterRef.value?.openFilterDialog()
const toggleFilterSwitch = () => domainFilterRef.value?.handleFilterToggle(!filterEnabled.value)
const handleNetworkFilterCommand = (command: string) => {
  if (command === 'toggle') {
    toggleFilterSwitch()
    return
  }
  openFilterDialog()
}

const refreshRequests = async () => {
  if (requestRefreshLoading.value) return
  requestRefreshLoading.value = true
  imagePreviewErrors.value = new Set()
  try {
    await wsStore.forceRefreshRequests()
    ElMessage.success('刷新成功')
  } catch (error: any) {
    console.error('刷新请求列表失败:', error)
    ElMessage.error(error?.message || '刷新失败')
  } finally {
    requestRefreshLoading.value = false
  }
}

const confirmClearRequests = async () => {
  if (requestClearLoading.value) return
  requestClearLoading.value = true
  try {
    await ElMessageBox.confirm('将删除全部抓包记录（包括持久化历史），不是仅删除筛选结果。Mock 规则和用例不会被删除。此操作无法撤销。', '清空全部抓包记录', {
      confirmButtonText: '确认清空', cancelButtonText: '取消', type: 'warning', distinguishCancelAndClose: true,
    })
    await wsStore.clearRequests()
    if (requestClickTimeout) { clearTimeout(requestClickTimeout); requestClickTimeout = null }
    requestDetailLoadSeq++
    selectedRequestId.value = null
    requestDetailError.value = ''
    requestDetailLoading.value = false
    imagePreviewErrors.value = new Set()
    ElMessage.success('已清空请求')
  } catch (error: any) {
    if (error === 'cancel' || error === 'close') return
    console.error('清空请求列表失败:', error)
    ElMessage.error(error?.message || '清空失败')
  } finally {
    requestClearLoading.value = false
  }
}

let requestDetailLoadSeq = 0

const fetchFullRequestDetail = async (requestId: string | number, force = false) => {
  const current = wsStore.getRequestById(requestId)
  if (!force && current && !isRequestPayloadTruncated(current)) return current

  const loadSeq = ++requestDetailLoadSeq
  requestDetailLoading.value = true
  requestDetailError.value = ''
  try {
    const detail = await wsStore.fetchRequestDetail(requestId)
    if (String(selectedRequestId.value) === String(requestId)) {
      requestDetailError.value = ''
    }
    return detail || wsStore.getRequestById(requestId)
  } catch (error: any) {
    const message = error?.message || '完整详情加载失败'
    if (String(selectedRequestId.value) === String(requestId)) {
      requestDetailError.value = message
    }
    throw error
  } finally {
    if (loadSeq === requestDetailLoadSeq) {
      requestDetailLoading.value = false
    }
  }
}

const ensureFullSelectedRequest = async (reason: string) => {
  const current = selectedRequest.value
  if (!current) return null
  if (!isRequestPayloadTruncated(current)) return current

  try {
    const detail = await fetchFullRequestDetail(current.id, true)
    return detail || selectedRequest.value
  } catch (error) {
    console.error(`${reason}前加载完整详情失败:`, error)
    return selectedRequest.value
  }
}

const copySelectedRequestUrl = async () => {
  const request = selectedRequest.value
  if (!request) return
  const url = getDecodedUrl(request.url)
  const result = await copyTextToClipboard(url)
  if (result === 'copied') {
    ElMessage.success('已复制 URL')
  } else if (result === 'selected') {
    ElMessage.info('URL 已选中，请使用系统复制命令')
  } else {
    await openManualCopyDialog(url, '复制 URL')
    ElMessage.info('复制受限，已选中 URL')
  }
}

const copyHeaderText = async (text: string, title: string, emptyMessage: string, successMessage: string, selectedMessage: string) => {
  if (!text) {
    ElMessage.warning(emptyMessage)
    return
  }

  const result = await copyTextToClipboard(text)
  if (result === 'copied') {
    ElMessage.success(successMessage)
  } else if (result === 'selected') {
    ElMessage.info(selectedMessage)
  } else {
    await openManualCopyDialog(text, title)
    ElMessage.info('复制受限，已选中内容')
  }
}

const copyTextWithFallback = async (text: string, title: string, successMessage: string, selectedMessage: string) => {
  const result = await copyTextToClipboard(text)
  if (result === 'copied') {
    ElMessage.success(successMessage)
  } else if (result === 'selected') {
    ElMessage.info(selectedMessage)
  } else {
    await openManualCopyDialog(text, title)
    ElMessage.info('复制受限，已选中内容')
  }
}

const copySelectedRequestHeaders = async () => {
  const request = await ensureFullSelectedRequest('复制请求头')
  if (!request) return
  await copyHeaderText(
    buildHeadersText(request.headers),
    '复制请求头',
    '当前请求头为空，无法复制',
    '已复制请求头',
    '请求头已选中，请使用系统复制命令'
  )
}

const copySelectedResponseHeaders = async () => {
  const request = await ensureFullSelectedRequest('复制响应头')
  if (!request) return
  await copyHeaderText(
    buildHeadersText(request.response_headers),
    '复制响应头',
    '当前响应头为空，无法复制',
    '已复制响应头',
    '响应头已选中，请使用系统复制命令'
  )
}

const copySelectedRawRequest = async () => {
  const request = await ensureFullSelectedRequest('复制原始请求')
  if (!request) return
  if (isBinaryRequestBody(request)) {
    ElMessage.error('二进制请求体无法复制为原始请求')
    return
  }
  if (isRequestBodyTruncated(request)) {
    ElMessage.error('请求体仍是截断内容，无法复制原始请求')
    return
  }
  await copyTextWithFallback(
    buildRawRequestText(request),
    '复制原始请求',
    '已复制原始请求',
    '原始请求已选中，请使用系统复制命令'
  )
}

const copySelectedRawResponse = async () => {
  const request = await ensureFullSelectedRequest('复制原始响应')
  if (!request) return
  if (!hasResponseStatus(request)) {
    ElMessage.warning('当前请求暂无响应，无法复制原始响应')
    return
  }
  if (isImageResponse(request)) {
    ElMessage.error('图片响应体无法复制为原始响应')
    return
  }
  if (isBinaryResponse(request)) {
    ElMessage.error('二进制响应体无法复制为原始响应')
    return
  }
  if (isResponseBodyTruncated(request)) {
    ElMessage.error('响应体仍是截断内容，无法复制原始响应')
    return
  }
  await copyTextWithFallback(
    buildRawResponseText(request),
    '复制原始响应',
    '已复制原始响应',
    '原始响应已选中，请使用系统复制命令'
  )
}

const savingBody = ref({ request: false, response: false })

const saveSelectedBody = async (bodyType: 'request' | 'response') => {
  const request = selectedRequest.value
  if (!request || savingBody.value[bodyType]) return
  const label = bodyType === 'request' ? '请求体' : '响应体'
  savingBody.value[bodyType] = true
  try {
    const response = await apiFetch(`/requests/${encodeURIComponent(request.id)}/body/${bodyType}`)
    if (!response.ok) {
      const error = await response.json().catch(() => null)
      throw new Error(error?.detail || `保存${label}失败（HTTP ${response.status}）`)
    }
    const disposition = response.headers.get('Content-Disposition') || ''
    const encodedName = /filename\*=UTF-8''([^;]+)/i.exec(disposition)?.[1]
    let filename = /filename="([^"]+)"/i.exec(disposition)?.[1] || `${label}-${request.id}.bin`
    if (encodedName) {
      try { filename = decodeURIComponent(encodedName) } catch { /* 保留备用文件名 */ }
    }
    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = sanitizeDownloadFilePart(filename)
    document.body.appendChild(link)
    try {
      link.click()
    } finally {
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    }
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : `保存${label}失败`)
  } finally {
    savingBody.value[bodyType] = false
  }
}

const copySelectedRequestBody = async () => {
  const request = await ensureFullSelectedRequest('复制请求体')
  if (!request) return
  if (isBinaryRequestBody(request)) {
    ElMessage.error('二进制请求体无法复制为文本')
    return
  }
  if (isRequestBodyTruncated(request)) {
    ElMessage.error('请求体仍是截断内容，无法复制')
    return
  }

  const text = getRequestBody(request)
  if (!text) {
    ElMessage.warning('当前请求体为空，无法复制')
    return
  }

  const result = await copyTextToClipboard(text)
  if (result === 'copied') {
    ElMessage.success('已复制请求体')
  } else if (result === 'selected') {
    ElMessage.info('请求体已选中，请使用系统复制命令')
  } else {
    await openManualCopyDialog(text, '复制请求体')
    ElMessage.info('复制受限，已选中请求体')
  }
}

const copySelectedResponseBody = async () => {
  const request = await ensureFullSelectedRequest('复制响应体')
  if (!request) return
  if (isImageResponse(request)) {
    ElMessage.error('图片响应体无法复制为文本')
    return
  }
  if (isBinaryResponse(request)) {
    ElMessage.error('二进制响应体无法复制为文本')
    return
  }
  if (isResponseBodyTruncated(request)) {
    ElMessage.error('响应体仍是截断内容，无法复制')
    return
  }
  if (!hasTextResponseBody(request)) {
    ElMessage.warning('当前响应体为空，无法复制')
    return
  }

  const text = decodeHtmlEntities(request.response_body || '')
  if (!text) {
    ElMessage.warning('当前响应体为空，无法复制')
    return
  }

  const result = await copyTextToClipboard(text)
  if (result === 'copied') {
    ElMessage.success('已复制响应体')
  } else if (result === 'selected') {
    ElMessage.info('响应体已选中，请使用系统复制命令')
  } else {
    await openManualCopyDialog(text, '复制响应体')
    ElMessage.info('复制受限，已选中响应体')
  }
}

const resetMonitorFilters = () => {
  searchKeyword.value = ''
  filterMethod.value = ''
  filterContentType.value = ''
}

const getRequestDomainFilterText = (request: RequestData | null | undefined) => {
  if (!request) return ''
  const domain = (request.domain || '').trim()
  if (domain && domain !== UNKNOWN_DOMAIN_KEY) return domain

  const decodedUrl = getDecodedUrl(request.url || '')
  try {
    return new URL(decodedUrl).host
  } catch {
    return ''
  }
}

const focusRequestsByKeyword = (keyword: string, label: '域名' | '路径') => {
  const trimmed = keyword.trim()
  if (!trimmed) {
    ElMessage.warning(`当前请求没有可用的${label}`)
    return
  }

  resetMonitorFilters()
  searchKeyword.value = trimmed
  ElMessage.success(`已按${label}筛选：${trimmed}`)
}

const focusSelectedRequestDomain = () => {
  focusRequestsByKeyword(getRequestDomainFilterText(selectedRequest.value), '域名')
}

const focusSelectedRequestPath = () => {
  focusRequestsByKeyword(getRequestPathLabel(selectedRequest.value?.url || ''), '路径')
}

const clearMonitorFilters = async () => {
  resetMonitorFilters()
  if (route.query.q != null) {
    const nextQuery = { ...route.query }
    delete nextQuery.q
    await router.replace({ path: route.path, query: nextQuery })
  }
  ElMessage.success('已清除筛选')
}

const normalizeMonitorSearchKeyword = (value: unknown) => {
  if (Array.isArray(value)) return String(value[0] || '').trim()
  return String(value || '').trim()
}

const applyMonitorSearchKeyword = (keyword: string, announce = false) => {
  const trimmed = keyword.trim()
  resetMonitorFilters()
  searchKeyword.value = trimmed
  if (trimmed && requestListViewMode.value !== 'table') {
    setRequestListViewMode('table')
  }
  if (announce) {
    ElMessage.success(trimmed ? `已搜索请求：${trimmed}` : '已清除请求搜索')
  }
}

watch(
  () => route.query.q,
  (value) => {
    applyMonitorSearchKeyword(normalizeMonitorSearchKeyword(value))
  }
)

const closeRequestContextMenu = () => {
  requestContextMenu.value = { ...requestContextMenu.value, visible: false }
}

const openRequestContextMenu = (event: MouseEvent, request: RequestData) => {
  const liveRequest = wsStore.getRequestById(request.id) || request
  handleRequestClick(liveRequest)
  wsStore.selectRequest(liveRequest)

  const menuWidth = 220
  const menuHeight = 486
  const x = Math.max(8, Math.min(event.clientX, window.innerWidth - menuWidth - 8))
  const y = Math.max(8, Math.min(event.clientY, window.innerHeight - menuHeight - 8))
  requestContextMenu.value = { visible: true, x, y }
}

const runRequestContextAction = async (action: () => unknown | Promise<unknown>) => {
  closeRequestContextMenu()
  await nextTick()
  await action()
}

const handleRequestContextKeydown = (event: KeyboardEvent) => {
  if (event.key === 'Escape') closeRequestContextMenu()
}

const ensureRequestListSelection = () => {
  if (selectedRequest.value) return true
  const firstRequest = requestKeyboardNavigationList.value[0]
  if (!firstRequest) return false
  const liveRequest = wsStore.getRequestById(firstRequest.id) || firstRequest
  handleRequestClick(liveRequest)
  wsStore.selectRequest(liveRequest)
  return true
}

const runRequestListShortcut = (event: KeyboardEvent, action: () => unknown | Promise<unknown>) => {
  if (!ensureRequestListSelection()) return false
  event.preventDefault()
  event.stopPropagation()
  closeRequestContextMenu()
  void action()
  return true
}

const handleRequestListCopyShortcut = (event: KeyboardEvent) => {
  if (!(event.metaKey || event.ctrlKey) || event.altKey) return false
  const key = event.key.toLowerCase()
  if (key === 'c' && event.shiftKey) return runRequestListShortcut(event, copyCurl)
  if (key === 'c') return runRequestListShortcut(event, copySelectedRequestUrl)
  if (key === 'b' && event.shiftKey) return runRequestListShortcut(event, copySelectedResponseBody)
  if (key === 'b') return runRequestListShortcut(event, copySelectedRequestBody)
  if (key === '>' || (key === '.' && event.shiftKey)) return runRequestListShortcut(event, copySelectedResponseHeaders)
  if (key === '.') return runRequestListShortcut(event, copySelectedRequestHeaders)
  return false
}

const copyCurl = async () => {
  const request = await ensureFullSelectedRequest('复制 cURL')
  if (!request) return
  if (isBinaryRequestBody(request)) {
    ElMessage.error('二进制请求体无法生成完整 cURL')
    return
  }
  if (isRequestBodyTruncated(request)) {
    ElMessage.error('请求体仍是截断内容，无法生成完整 cURL')
    return
  }
  try {
    const command = buildCurlCommand(request)
    const result = await copyTextToClipboard(command)
    if (result === 'copied') {
      ElMessage.success('已复制 cURL')
    } else {
      await openManualCopyDialog(command, '复制 cURL')
      ElMessage.info('复制受限，已选中 cURL')
    }
  } catch (error) {
    console.error('复制 cURL 失败:', error)
    ElMessage.error('复制 cURL 失败')
  }
}

const getReplayErrorMessage = (payload: any, fallback = '重发失败') => {
  const detail = payload?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) return detail.message
  return payload?.message || fallback
}

const applySyntheticRequestResult = (replayedRequest: any) => {
  if (!replayedRequest?.id) {
    wsStore.forceRefreshRequests()
    return null
  }
  wsStore.upsertRequest(replayedRequest)
  selectedRequestId.value = String(replayedRequest.id)
  wsStore.selectRequest(wsStore.getRequestById(replayedRequest.id) || replayedRequest)
  return replayedRequest
}

const replaySelectedRequest = async (overrides: Record<string, any> = {}) => {
  if (!selectedRequest.value || replayLoading.value) return false
  const selected = await ensureFullSelectedRequest('重发')
  if (!selected) return false
  if (isBinaryRequestBody(selected)) {
    ElMessage.error('二进制请求体无法重发')
    return false
  }
  if (isRequestBodyTruncated(selected)) {
    ElMessage.error('请求体仍是截断内容，无法重发')
    return false
  }

  replayLoading.value = true
  try {
    const originalId = String(selected.id)
    const response = await apiFetch(`/requests/${encodeURIComponent(originalId)}/replay`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ timeout_seconds: 30, ...overrides })
    })
    const result = await response.json().catch(() => ({}))
    const replayedRequest = result.request || result.detail?.request

    applySyntheticRequestResult(replayedRequest)

    if (!response.ok || result.success === false) {
      throw new Error(getReplayErrorMessage(result))
    }

    const statusText = replayedRequest?.response_status ? `HTTP ${replayedRequest.response_status}` : '已发送'
    const timeText = replayedRequest?.response_time !== undefined ? `，${replayedRequest.response_time}ms` : ''
    ElMessage.success(`重发完成：${statusText}${timeText}`)
    return true
  } catch (error: any) {
    console.error('重发请求失败:', error)
    ElMessage.error(error?.message || '重发失败')
    return false
  } finally {
    replayLoading.value = false
  }
}

const openReplayDialog = () => {
  if (!selectedRequest.value) return ElMessage.warning('请选择请求')
  ensureFullSelectedRequest('编辑重发').then((request) => {
    if (!request) return
    if (isBinaryRequestBody(request)) {
      ElMessage.error('二进制请求体无法编辑重发')
      return
    }
    if (isRequestBodyTruncated(request)) {
      ElMessage.error('请求体仍是截断内容，无法编辑重发')
      return
    }
    fillReplayFormFromRequest(request)
    showReplayDialog.value = true
  })
}

const fillReplayFormFromRequest = (req: RequestData) => {
  replayForm.value = {
    method: req.method || 'GET',
    url: getDecodedUrl(req.url),
    request_body: decodeHtmlEntities(req.request_body || '')
  }
  replayHeadersText.value = JSON.stringify(req.headers || {}, null, 2)
}

const submitRequestEditor = async () => {
  let headers: Record<string, any> = {}
  let url = ''
  let method = 'GET'
  try {
    method = normalizeRequestEditorMethod(replayForm.value.method)
    url = validateRequestEditorUrl(replayForm.value.url)
    headers = parseRequestEditorHeaders(replayHeadersText.value)
  } catch (error: any) {
    ElMessage.error(error?.message || '请求配置不合法')
    return
  }

  const payload = {
    method,
    url,
    headers,
    request_body: replayForm.value.request_body
  }
  const ok = await replaySelectedRequest(payload)
  if (ok) showReplayDialog.value = false
}

const prefillMockFormFromRequest = (req: RequestData) => {
  mockForm.value.name = `Mock ${req.method} ${getRequestPathLabel(req.url)}`
  mockForm.value.method = req.method
  mockForm.value.url_pattern = getDecodedUrl(req.url)
  mockForm.value.response_status = req.response_status || 200
  mockForm.value.request_body = isBinaryRequestBody(req) ? '' : decodeHtmlEntities(req.request_body || '')
  mockForm.value.response_body = isImageResponse(req) || isBinaryResponse(req) ? '' : decodeHtmlEntities(req.response_body || '')
  mockRequestHeadersText.value = JSON.stringify(req.headers || {}, null, 2)
  mockResponseHeadersText.value = JSON.stringify(req.response_headers || {}, null, 2)
}

const saveToMock = async () => {
  if (!selectedRequest.value) return ElMessage.warning('请选择请求')
  try {
    const request = await ensureFullSelectedRequest('转 Mock')
    if (!request) return
    if (isBinaryRequestBody(request)) {
      ElMessage.error('二进制请求体无法转 Mock')
      return
    }
    if (isResponseBodyTruncated(request)) {
      ElMessage.error('响应体仍是截断内容，无法转 Mock')
      return
    }
    if (isBinaryResponse(request)) {
      ElMessage.error('二进制响应无法直接转 Mock')
      return
    }
    resetMockForm()
    prefillMockFormFromRequest(request)
    showMockDialog.value = true
  } catch (e) {
    ElMessage.error((e as any)?.message || '解析失败')
  }
}

const buildAIRequestPayload = (req: RequestData) => {
  return {
    id: req.id,
    method: req.method,
    url: getDecodedUrl(req.url),
    domain: getRequestDomainDisplayText(req),
    path: req.path,
    headers: req.headers || {},
    request_body: isBinaryRequestBody(req) ? '' : (req.request_body || ''),
    request_body_kind: req.request_body_kind || (isBinaryRequestBody(req) ? 'binary' : 'text'),
    request_content_type: req.request_content_type || getRequestContentType(req),
    request_body_size: req.request_body_size,
    request_body_truncated: req.request_body_truncated,
    response_status: req.response_status,
    response_headers: req.response_headers || {},
    response_body: isImageResponse(req) || isBinaryResponse(req) ? '' : (req.response_body || ''),
    response_body_truncated: req.response_body_truncated,
    response_body_kind: req.response_body_kind || (isImageResponse(req) ? 'image' : (isBinaryResponse(req) ? 'binary' : 'text')),
    response_content_type: req.response_content_type || getResponseContentType(req),
    response_body_size: req.response_body_size,
    response_image_preview_skipped: req.response_image_preview_skipped,
    response_image_preview_reason: req.response_image_preview_reason,
    response_time: req.response_time,
    timestamp: req.timestamp,
    status: req.status,
    source: req.source,
    replayed_from: req.replayed_from,
    replay_original_url: req.replay_original_url,
    replay_error: req.replay_error
  }
}

const prepareRequestAITask = async (task: 'test-cases' | 'error') => {
  if (!selectedRequest.value || aiLoading.value || aiWorkbench.busy) return
  const selectedId = selectedRequest.value.id
  aiLoading.value = true
  aiMode.value = task
  try {
    const request = await ensureFullSelectedRequest(task === 'test-cases' ? 'AI 生成用例' : 'AI 错误分析')
    if (!request || selectedRequest.value?.id !== selectedId) return
    aiWorkbench.open(task, { requests: [buildAIRequestPayload(request)], label: `请求 ${request.method} · ${getRequestPathLabel(request.url)}`, source: { type: 'request', id: String(request.id) } })
  } catch (error: any) { ElMessage.error(error?.message || '无法读取请求，请重试') }
  finally { aiLoading.value = false; aiMode.value = '' }
}
const generateAITestCases = () => prepareRequestAITask('test-cases')
const analyzeSelectedRequestError = () => prepareRequestAITask('error')

const analyzeTrafficWithAI = async (scope: string) => {
  if (aiLoading.value) return
  let sourceRequests = filteredRequests.value
  if (scope === 'monitor_errors') {
    sourceRequests = wsStore.requests.filter(req => req.status === 'error' || (req.response_status && req.response_status >= 400))
  } else if (scope === 'monitor_all') {
    sourceRequests = wsStore.requests
  }

  if (sourceRequests.length === 0) {
    ElMessage.warning('当前没有可分析的请求')
    return
  }

  const label = scope === 'monitor_errors' ? '全部已加载的错误请求' : scope === 'monitor_all' ? '全部已加载的请求' : '当前筛选结果'
  aiWorkbench.open('traffic', { requests: sourceRequests.slice(-80).map(buildAIRequestPayload), scope, label, source: { type: 'traffic', id: scope } })
}

const saveMockRule = async () => {
  mockLoading.value = true
  try {
    if (!mockForm.value.name.trim()) throw new Error('请输入规则名称')
    if (!mockForm.value.url_pattern.trim()) throw new Error('请输入 URL 模式')

    const requestHeaders = parseJsonObject(mockRequestHeadersText.value, '请求头')
    const responseHeaders = parseJsonObject(mockResponseHeadersText.value, '响应头')

    await mockApi.createRule({
      name: mockForm.value.name.trim(),
      description: mockForm.value.description,
      method: mockForm.value.method,
      url_pattern: mockForm.value.url_pattern.trim(),
      mock_type: 'response',
      mock_request_headers: requestHeaders,
      mock_request_body: mockForm.value.request_body,
      mock_response_status: mockForm.value.response_status,
      mock_response_headers: responseHeaders,
      mock_response_body: mockForm.value.response_body,
      delay_ms: mockForm.value.delay_ms,
      is_enabled: mockForm.value.is_enabled,
      original_request_headers: requestHeaders,
      original_request_body: mockForm.value.request_body,
      original_response_headers: responseHeaders,
      original_response_body: mockForm.value.response_body,
      source: 'monitor'
    } as any)
    ElMessage.success('保存成功')
    showMockDialog.value = false
  } catch(e) {
    ElMessage.error((e as any)?.message || '保存失败')
  } finally {
    mockLoading.value = false
  }
}

const resetMockForm = () => {
  Object.assign(mockForm.value, defaultMockForm)
  mockRequestHeadersText.value = ''
  mockResponseHeadersText.value = ''
}

const handleMockDialogClose = () => {
  showMockDialog.value = false
  resetMockForm()
}

// 辅助方法
const toggleDomain = (id: string) => expandedDomains.value.has(id) ? expandedDomains.value.delete(id) : expandedDomains.value.add(id)

const triggerDomainFlash = (request: RequestData | null | undefined) => {
  const id = `domain-${getRequestDomainKey(request)}`
  if (expandedDomains.value.size === 0) {
    expandedDomains.value.add(id)
    return
  }
  if (expandedDomains.value.has(id)) return
  flashingDomains.value.add(id)
  if (flashTimeouts.has(id)) clearTimeout(flashTimeouts.get(id))
  flashTimeouts.set(id, window.setTimeout(() => flashingDomains.value.delete(id), 3000))
}

const handleRequestClick = (req: any) => {
  if (requestClickTimeout) clearTimeout(requestClickTimeout)
  selectedRequestId.value = String(req.id)
  requestDetailError.value = ''
  const liveRequest = wsStore.getRequestById(req.id) || req
  requestClickTimeout = window.setTimeout(() => wsStore.selectRequest(liveRequest), 100)
  if (isRequestPayloadTruncated(liveRequest)) {
    fetchFullRequestDetail(liveRequest.id).catch((error) => {
      console.error('加载完整请求详情失败:', error)
    })
  }
}

const handleRequestListKeydown = (event: KeyboardEvent) => {
  const requests = requestKeyboardNavigationList.value
  if (requests.length === 0) return
  if (handleRequestListCopyShortcut(event)) return
  if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return

  event.preventDefault()
  const currentIndex = requests.findIndex(req => String(req.id) === String(selectedRequestId.value))
  let nextIndex = currentIndex
  if (event.key === 'Home') {
    nextIndex = 0
  } else if (event.key === 'End') {
    nextIndex = requests.length - 1
  } else if (event.key === 'ArrowDown') {
    nextIndex = currentIndex < 0 ? 0 : Math.min(currentIndex + 1, requests.length - 1)
  } else if (event.key === 'ArrowUp') {
    nextIndex = currentIndex < 0 ? requests.length - 1 : Math.max(currentIndex - 1, 0)
  }

  const nextRequest = requests[nextIndex]
  if (nextRequest) handleRequestClick(nextRequest)
}

const prepareRequestsForExport = async () => {
  return hydrateRequestsForExport<RequestData>({
    requests: filteredRequests.value,
    getCachedRequest: (id) => wsStore.getRequestById(id),
    fetchRequestDetail: (id) => wsStore.fetchRequestDetail(id),
    onError: (request, error) => {
      console.error(`导出前加载完整请求详情失败: ${request.id}`, error)
    }
  })
}

const exportRequests = async (format: 'json' | 'har' = 'json') => {
  if (exportLoading.value) return
  if (filteredRequests.value.length === 0) {
    ElMessage.warning('当前没有可导出的请求')
    return
  }

  exportLoading.value = true
  try {
    const exportResult = await prepareRequestsForExport()
    const data = exportResult.requests.map(r => ({ ...r, url: getDecodedUrl(r.url) }))
    const payload = format === 'har' ? buildHarArchive(data) : data
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = buildTrafficExportFileName(format)
    document.body.appendChild(a)
    a.click()
    setTimeout(() => {
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
    }, 100)

    if (exportResult.remainingTruncatedCount > 0 || exportResult.failedCount > 0) {
      ElMessage.warning(`已导出，${exportResult.remainingTruncatedCount} 条请求仍为截断预览`)
    } else {
      const hydrateText = exportResult.hydratedCount > 0 ? `，已补全 ${exportResult.hydratedCount} 条完整详情` : ''
      ElMessage.success(`已导出 ${data.length} 条请求${hydrateText}`)
    }
  } catch (error: any) {
    console.error('导出请求失败:', error)
    ElMessage.error(error?.message || '导出失败')
  } finally {
    exportLoading.value = false
  }
}

const handleGlobalAnalyzeTraffic = (event: Event) => {
  const scope = (event as CustomEvent<{ scope?: string }>).detail?.scope || 'monitor_filtered'
  analyzeTrafficWithAI(scope)
}

const handleGlobalExportRequests = (event: Event) => {
  const format = (event as CustomEvent<{ format?: 'json' | 'har' }>).detail?.format || 'json'
  exportRequests(format)
}

const formatTime = (ts: number) => formatTimestamp(ts)
const getStatusClass = (status: string) => ({ completed: 'success', error: 'danger', pending: 'warning' }[status] || 'info')
const getStatusCodeType = (code: number) => code >= 400 ? 'danger' : code >= 300 ? 'warning' : 'success'
const getStatusCodeClass = getStatusCodeType
const translateStatus = (s: string) => ({ completed: '完成', error: '失败', pending: '进行中' }[s] || s)

// Init: register handlers synchronously, before asynchronous layout restoration.
const unregisterActions: Array<() => void> = []
onMounted(() => {
  unregisterActions.push(registerWorkbenchAction('analyze-traffic', analyzeTrafficWithAI), registerWorkbenchAction('export-requests', exportRequests))
  void restoreRequestListPanelWidth()
  if (!wsStore.isInitialized) void wsStore.forceRefreshRequests().catch(() => { /* manual refresh exposes errors */ })
  wsStore.addMessageHandler('monitor-flash', (msg: any) => {
    if (msg.type === 'request' && msg.data) triggerDomainFlash(msg.data)
  })
  if (!wsStore.connected) wsStore.connect()
  window.addEventListener('netproxy:analyze-traffic', handleGlobalAnalyzeTraffic)
  window.addEventListener('netproxy:export-requests', handleGlobalExportRequests)
  window.addEventListener('click', closeRequestContextMenu)
  window.addEventListener('resize', closeRequestContextMenu)
  window.addEventListener('scroll', closeRequestContextMenu, true)
  window.addEventListener('keydown', handleRequestContextKeydown)
  applyMonitorSearchKeyword(normalizeMonitorSearchKeyword(route.query.q))
  void fetchCaptureStatus()
})

onUnmounted(() => {
  captureDisposed = true
  clearTimeout(captureTimer)
  captureController?.abort()
  unregisterActions.forEach(unregister => unregister())
  wsStore.removeMessageHandler('monitor-flash')
  window.removeEventListener('netproxy:analyze-traffic', handleGlobalAnalyzeTraffic)
  window.removeEventListener('netproxy:export-requests', handleGlobalExportRequests)
  window.removeEventListener('click', closeRequestContextMenu)
  window.removeEventListener('resize', closeRequestContextMenu)
  window.removeEventListener('scroll', closeRequestContextMenu, true)
  window.removeEventListener('keydown', handleRequestContextKeydown)
  stopPanelResize()
  // 清理所有闪烁定时器
  flashTimeouts.forEach((timeout) => clearTimeout(timeout))
  flashTimeouts.clear()
  // 清理请求点击定时器
  if (requestClickTimeout) {
    clearTimeout(requestClickTimeout)
    requestClickTimeout = null
  }
})
</script>

<style scoped>
.monitor-page {
  height: calc(100vh - 96px);
  min-height: 560px;
  display: flex;
  flex-direction: column;
  background: var(--np-bg);
  padding: 0;
  gap: 0;
  color: #1f2937;
  overflow: hidden;
}

.monitor-focus-page {
  height: 100vh;
  min-height: 0;
  padding: 4px;
  gap: 0;
  box-sizing: border-box;
  position: relative;
  background: #f8fafc;
}

.monitor-focus-page .vh-layout {
  flex: 1 1 auto;
  min-height: 0;
}

.monitor-search-slot { width: 100%; min-width: 0; }
.monitor-capture-action { flex: 0 0 auto; margin: 0; height: 32px; font-size: 12px; }
.monitor-capture-action .el-icon { margin-right: 5px; }

.monitor-top-filters {
  width: 100%;
  box-sizing: border-box;
  border-bottom: 1px solid var(--np-border);
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  overflow-x: auto;
  overflow-y: hidden;
  padding: 6px 12px;
  scrollbar-width: thin;
}

.monitor-top-filters::-webkit-scrollbar {
  display: none;
}

.monitor-top-filters:hover,
.monitor-top-filters:focus-within {
  scrollbar-width: thin;
  scrollbar-color: rgba(100, 116, 139, 0.34) transparent;
}

.monitor-top-filters:hover::-webkit-scrollbar,
.monitor-top-filters:focus-within::-webkit-scrollbar {
  display: block;
  height: 4px;
}

.monitor-top-filters:hover::-webkit-scrollbar-thumb,
.monitor-top-filters:focus-within::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: rgba(100, 116, 139, 0.34);
}

.monitor-top-search { width: 100%; min-width: 0; }

.monitor-top-select {
  flex: 0 0 90px;
  width: 90px;
}

.monitor-top-select--stat {
  flex-basis: 84px;
  width: 84px;
}

.monitor-top-dropdown {
  flex: 0 0 auto;
}

.monitor-top-dropdown :deep(.el-button-group),
.monitor-top-dropdown :deep(.el-button) {
  height: 32px;
}

.monitor-top-dropdown :deep(.el-button) {
  padding: 0 9px;
  border-color: #dbe3ea;
  background: #fbfdff;
  color: #334155;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.82);
}

.monitor-top-filters :deep(.el-input__wrapper),
.monitor-top-filters :deep(.el-select__wrapper) {
  min-height: 32px;
  height: 32px;
  border-radius: 8px;
  box-shadow: 0 0 0 1px #d8e1ea inset, inset 0 1px 0 rgba(255, 255, 255, 0.88);
  background: #fbfdff;
  transition: box-shadow 0.15s ease, background-color 0.15s ease;
}

.monitor-top-filters :deep(.el-input__wrapper:hover),
.monitor-top-filters :deep(.el-select__wrapper:hover),
.monitor-top-dropdown :deep(.el-button:hover) {
  background: #ffffff;
  box-shadow: 0 0 0 1px #b8c9d8 inset, 0 2px 8px rgba(15, 23, 42, 0.04);
}

.monitor-top-filters :deep(.el-input__inner),
.monitor-top-filters :deep(.el-select__placeholder),
.monitor-top-filters :deep(.el-select__selected-item) {
  font-size: 12px;
}

.monitor-top-shortcut {
  min-width: 28px;
  height: 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid #e2e8f0;
  border-radius: 5px;
  background: #f8fafc;
  color: #64748b;
  font-family: 'SFMono-Regular', 'Menlo', monospace;
  font-size: 10px;
  line-height: 1;
}

.monitor-top-clear {
  flex: 0 0 auto;
  min-height: 32px !important;
  height: 32px !important;
  color: #0f6b7e;
  background: #eaf8fb;
}

.monitor-top-tools {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: max-content;
  padding-left: 10px;
  margin-left: 2px;
  border-left: 1px solid #e2e8f0;
}

.monitor-top-tools :deep(.el-button),
.monitor-top-tools :deep(.el-dropdown) {
  flex: 0 0 auto;
  margin-left: 0;
}

.monitor-top-tool-button,
.monitor-top-action-dropdown :deep(.el-button) {
  height: 32px !important;
  min-height: 32px !important;
  border-radius: 8px;
}

.monitor-top-action-dropdown :deep(.el-button-group),
.monitor-top-action-dropdown :deep(.el-button) {
  height: 32px;
}

.glass-panel {
  background: rgba(255, 255, 255, 0.96);
  border: 1px solid #dbe3ea;
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.06);
  border-radius: 8px;
}

/* Header */
.monitor-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 16px;
  height: 56px;
  flex-shrink: 0;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.app-logo {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: #e0f2fe;
}

.page-title {
  font-size: 18px;
  font-weight: 700;
  margin: 0;
  color: #111827;
  letter-spacing: 0;
}

.header-divider {
  height: 20px;
  border-color: #e5e7eb;
}

.stats-badges {
  display: flex;
  gap: 8px;
}

.stat-badge {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 8px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  cursor: pointer;
  transition: all 0.2s ease;
  user-select: none;
}

.stat-badge:hover {
  background: white;
  border-color: #cbd5e1;
}

.stat-badge.active {
  background: white;
  box-shadow: 0 4px 12px rgba(15, 23, 42, 0.06);
  border-color: currentColor;
}

.stat-badge.total { color: #4b5563; }
.stat-badge.success { color: #047857; }
.stat-badge.error { color: #dc2626; }
.stat-badge.pending { color: #d97706; }
.stat-badge.near-limit {
  background: #fef3c7 !important;
  border-color: #f59e0b !important;
}
.stat-warning {
  font-size: 12px;
  margin-left: 4px;
  animation: pulse-warning 2s infinite;
}
@keyframes pulse-warning {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.stat-label { font-size: 11px; font-weight: 600; text-transform: uppercase; opacity: 0.8; }
.stat-value { font-size: 14px; font-weight: 700; }
.stat-icon { font-size: 14px; }

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.dropdown-label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 500;
}

/* 统一配置按钮样式 - 灰色系 */
.config-dropdown-btn {
  background: #f3f4f6;
  border-color: #d1d5db;
  color: #374151;
}

.config-dropdown-btn:hover {
  background: #e5e7eb;
  border-color: #9ca3af;
  color: #1f2937;
}

.config-dropdown-btn :deep(.el-button) {
  background: #f3f4f6;
  border-color: #d1d5db;
  color: #374151;
}

.config-dropdown-btn :deep(.el-button:hover) {
  background: #e5e7eb;
  border-color: #9ca3af;
  color: #1f2937;
}

.export-dropdown-btn :deep(.el-button) {
  background: #f8fafc;
  border-color: #d1d5db;
  color: #6b7280;
}

.export-dropdown-btn :deep(.el-button:hover) {
  background: #f3f4f6;
  border-color: #9ca3af;
  color: #374151;
}

.ai-dropdown-btn :deep(.el-button) {
  background: #eef8fb;
  border-color: #b8dce5;
  color: #0f6b7e;
}

.ai-dropdown-btn :deep(.el-button:hover) {
  background: #dff2f7;
  border-color: #87c9d8;
  color: #0d5d70;
}

/* 请求列表header中的操作按钮 */
.action-btn {
  color: #6b7280;
  transition: all 0.2s ease;
}

.action-btn:hover {
  color: #374151;
  background: #f3f4f6;
}

.clear-btn:hover {
  color: #dc2626;
  background: #fee2e2;
}

/* VH Layout */
.vh-layout {
  --request-list-panel-width: 50%;
  flex: 1;
  display: flex;
  gap: 0;
  min-height: 0;
}

.vh-layout.horizontal {
  align-items: stretch;
}

.vh-layout.is-resizing,
.vh-layout.is-resizing * {
  cursor: col-resize;
  user-select: none;
}

.monitor-status-bar {
  position: absolute;
  left: 6px;
  right: 6px;
  bottom: 6px;
  z-index: 18;
  display: grid;
  grid-template-columns: minmax(220px, auto) minmax(260px, 1fr) minmax(220px, 0.9fr);
  align-items: center;
  gap: 8px;
  height: 26px;
  min-height: 26px;
  padding: 3px 8px;
  border: 1px solid rgba(203, 213, 225, 0.86);
  border-radius: 7px;
  background: rgba(248, 250, 252, 0.92);
  color: #475569;
  font-size: 11px;
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.09), inset 0 1px 0 rgba(255, 255, 255, 0.76);
  backdrop-filter: blur(12px);
  pointer-events: none;
}

.monitor-status-bar__cluster {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  flex-wrap: nowrap;
  overflow: hidden;
}

.monitor-status-bar__metrics span {
  white-space: nowrap;
}

.monitor-status-bar__selected {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-align: right;
  color: #334155;
  font-family: 'Menlo', 'Monaco', monospace;
}

.monitor-page .monitor-hero {
  height: 42px;
  min-height: 42px;
  padding: 5px 10px;
  gap: 10px;
  align-items: center;
  box-sizing: border-box;
}

.monitor-page .tool-hero__icon {
  width: 28px;
  height: 28px;
}

.monitor-page .tool-hero__text {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.monitor-page .tool-hero__eyebrow {
  margin-bottom: 0;
  font-size: 11px;
  white-space: nowrap;
}

.monitor-page .tool-hero__title {
  font-size: 16px;
  line-height: 1.15;
  white-space: nowrap;
}

.monitor-page .tool-hero__subtitle {
  display: none;
}

.monitor-page .monitor-metrics {
  grid-template-columns: repeat(4, minmax(104px, 1fr));
  gap: 6px;
}

.monitor-page .metric-tile {
  height: 42px;
  min-height: 42px;
  padding: 5px 10px;
  gap: 7px;
  box-sizing: border-box;
}

.monitor-page .metric-tile__icon {
  width: 26px;
  height: 26px;
  border-radius: 7px;
}

.monitor-page .metric-tile__value {
  font-size: 17px;
}

.monitor-page .metric-tile__label {
  margin-top: 2px;
  font-size: 11px;
}

.detail-action-bar {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 4px;
  flex-wrap: wrap;
  min-width: 0;
}

.detail-state-tag {
  margin-right: 2px;
}

.detail-icon-action {
  width: 30px;
  height: 30px;
  padding: 0;
  margin-left: 0 !important;
  border-radius: 6px;
}

.detail-icon-action :deep(.el-icon) {
  margin: 0;
}

.detail-icon-action :deep(span) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.detail-icon-action--ai {
  color: #0f6b7e;
  border-color: #b6d7df;
  background: #eff9fb;
}

.detail-icon-action--ai:hover {
  color: #075466;
  border-color: #76b7c3;
  background: #e4f4f7;
}

.detail-icon-action--risk {
  color: #a16207;
  border-color: #f5d58a;
  background: #fffbeb;
}

.detail-icon-action--risk:hover {
  color: #854d0e;
  border-color: #e0ad3d;
  background: #fef3c7;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  min-height: 18px;
  padding: 0 6px;
  border: 1px solid #cbd5e1;
  border-radius: 999px;
  background: #ffffff;
  color: #475569;
  font-weight: 650;
  white-space: nowrap;
}

.status-pill.is-on {
  color: #047857;
  border-color: #a7f3d0;
  background: #ecfdf5;
}

.status-pill.is-muted {
  color: #64748b;
  border-color: #dbe3ea;
  background: #f1f5f9;
}

.status-pill.is-unknown {
  color: #a16207;
  border-color: #fde68a;
  background: #fffbeb;
}

.vh-container {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.request-list-panel {
  flex: 0 0 clamp(320px, var(--request-list-panel-width), calc(100% - 508px));
  min-width: 320px;
}

.request-detail-panel {
  flex: 1 1 0;
  min-width: 500px;
}

.panel-resizer {
  flex: 0 0 12px;
  align-self: stretch;
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0 -6px;
  border-radius: 8px;
  cursor: col-resize;
  touch-action: none;
  outline: none;
  z-index: 2;
}

.panel-resizer__handle {
  width: 7px;
  height: min(132px, 34%);
  min-height: 68px;
  border-radius: 999px;
  background: #7aa9b8;
  opacity: 0.72;
  box-shadow: 0 0 0 1px rgba(15, 107, 126, 0.14), 0 0 0 5px rgba(15, 107, 126, 0.045);
  transition: background 0.15s ease, box-shadow 0.15s ease, width 0.15s ease;
}

.panel-resizer:hover .panel-resizer__handle,
.panel-resizer:focus-visible .panel-resizer__handle,
.vh-layout.is-resizing .panel-resizer__handle {
  width: 8px;
  background: #0f6b7e;
  opacity: 1;
  box-shadow: 0 0 0 6px rgba(15, 107, 126, 0.11);
}

.vh-card {
  height: 100%;
  display: flex;
  flex-direction: column;
  border-radius: 7px;
  border: 1px solid #dbe3ea;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.045);
  background: #ffffff;
}

.vh-card :deep(.el-card__header) {
  padding: 7px 12px;
  border-bottom: 1px solid #e2e8f0;
  background: rgba(248, 250, 252, 0.94);
}

.vh-card :deep(.el-card__body) {
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  padding: 0;
  min-height: 0;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.header-title-group {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.header-title {
  font-weight: 600;
  font-size: 14px;
  color: #374151;
  white-space: nowrap;
}

.list-view-toggle {
  flex-shrink: 0;
}

.list-view-toggle :deep(.el-button) {
  min-height: 26px;
  padding: 3px 9px;
  font-size: 12px;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.vh-content {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 0;
  position: relative;
  background: white;
  /* 优化滚动性能 */
  -webkit-overflow-scrolling: touch;
  /* 优化渲染 */
  contain: layout style paint;
}

.request-list-content.table-mode {
  overflow-x: auto;
}

/* Domain Group */
.domain-group {
  /* 优化渲染性能 */
  contain: layout style;
}

.domain-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 12px;
  background: #f8fafc;
  border-bottom: 1px solid #e5e7eb;
  cursor: pointer;
  user-select: none;
  transition: background-color 0.15s ease;
  /* 防止重排 */
  contain: layout style;
}

.domain-header:hover {
  background: #eef6f8;
}

.domain-header-left {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #4b5563;
  font-weight: 500;
  font-size: 13px;
  /* 防止文本选择时的重排 */
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
  min-width: 0;
}

.domain-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.domain-count {
  background: white;
  padding: 1px 6px;
  border-radius: 8px;
  font-size: 11px;
  color: #6b7280;
  border: 1px solid #d1d5db;
  flex-shrink: 0;
}

.domain-header.flashing {
  background: #eef6ff;
  box-shadow: inset 3px 0 0 var(--np-primary, #1677ff);
}

/* Request Items */
.request-items-container {
  background: #ffffff;
  border-top: none;
  border-radius: 0 0 8px 8px;
  /* 移除内层滚动，使用外层 .vh-content 统一滚动 */
  overflow: visible;
  /* 优化渲染 */
  contain: layout style;
}

.request-items {
  border-bottom: 1px solid #e5e7eb;
  /* 优化渲染性能 */
  contain: layout style;
}

.request-item {
  padding: 8px 12px;
  border-bottom: 1px solid #f3f4f6;
  cursor: pointer;
  border-left: 3px solid transparent;
  /* 防止重排 */
  contain: layout style;
}

.request-item:hover {
  background: #f9fafb;
}

.request-item.active {
  background: #eef6f8;
  border-left-color: #0f6b7e;
}

.request-limit-hint {
  padding: 8px 12px;
  color: #64748b;
  font-size: 12px;
  background: #f8fafc;
  border-bottom: 1px solid #e5e7eb;
}

.request-content {
  display: flex;
  align-items: center;
  gap: 10px;
  /* 防止重排 */
  min-width: 0;
}

.request-path {
  flex: 1;
  font-size: 13px;
  color: #1f2937;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-family: 'Menlo', monospace;
  min-width: 0;
}

.request-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.method-tag {
  font-size: 10px;
  font-weight: 700;
  padding: 1px 4px;
  border-radius: 4px;
  min-width: 40px;
  text-align: center;
}
.method-tag.get { color: #0369a1; background: #e0f2fe; }
.method-tag.post { color: #b45309; background: #fef3c7; }
.method-tag.put { color: #7e22ce; background: #f3e8ff; }
.method-tag.patch { color: #0f766e; background: #ccfbf1; }
.method-tag.delete { color: #b91c1c; background: #fee2e2; }
.method-tag.head { color: #334155; background: #e2e8f0; }
.method-tag.options { color: #4b5563; background: #f3f4f6; }

.status-tag {
  font-size: 10px;
  padding: 1px 4px;
  border-radius: 4px;
  font-weight: 600;
}
.status-tag.success { color: #059669; background: #d1fae5; }
.status-tag.warning { color: #d97706; background: #fef3c7; }
.status-tag.danger { color: #dc2626; background: #fee2e2; }

.time-tag { font-size: 11px; color: #9ca3af; }

.replay-tag,
.compose-tag {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 10px;
  font-weight: 600;
  color: #475569;
  background: #f1f5f9;
  border: 1px solid #cbd5e1;
  border-radius: 4px;
  padding: 1px 5px;
  flex-shrink: 0;
}

.compose-tag {
  color: #075985;
  background: #e0f2fe;
  border-color: #bae6fd;
}

.image-tag {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 10px;
  font-weight: 600;
  color: #0f6b7e;
  background: #e6f6f8;
  border: 1px solid #b7e4eb;
  border-radius: 4px;
  padding: 1px 5px;
  flex-shrink: 0;
  user-select: none;
}

.binary-tag {
  color: #475569;
  background: #f1f5f9;
  border-color: #cbd5e1;
}

.compact-request-table {
  min-width: 880px;
  color: #334155;
  font-size: 12px;
}

.compact-table-head,
.compact-table-row {
  display: grid;
  grid-template-columns: 148px 64px 58px minmax(260px, 1fr) 72px 72px 82px 86px;
  align-items: center;
  gap: 8px;
}

.compact-table-head {
  position: sticky;
  top: 0;
  z-index: 2;
  padding: 7px 12px;
  border-bottom: 1px solid #dbe3ea;
  background: #f8fafc;
  color: #64748b;
  font-size: 11px;
  font-weight: 750;
}

.compact-table-row {
  min-height: 34px;
  padding: 5px 12px;
  border-bottom: 1px solid #edf2f7;
  cursor: pointer;
}

.compact-table-row:hover {
  background: #f8fafc;
}

.compact-table-row.active {
  background: #eef6f8;
  box-shadow: inset 3px 0 0 #0f6b7e;
}

.compact-cell {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.time-cell,
.protocol-cell,
.duration-cell,
.size-cell,
.source-cell {
  color: #64748b;
}

.protocol-cell {
  font-weight: 700;
  letter-spacing: 0;
}

.url-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-family: 'SFMono-Regular', 'Menlo', 'Consolas', monospace;
}

.url-domain {
  max-width: 180px;
  color: #0f6b7e;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex-shrink: 0;
}

.url-path {
  min-width: 0;
  color: #1f2937;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.replay-error {
  margin-top: 8px;
  border-color: #fecaca;
  background: #fef2f2;
}

.manual-copy-textarea :deep(.el-textarea__inner) {
  font-family: 'SFMono-Regular', 'Menlo', 'Monaco', 'Consolas', monospace;
  font-size: 12px;
  line-height: 1.55;
  background: #f8fafc;
}

.request-context-menu {
  position: fixed;
  z-index: 3200;
  width: 220px;
  padding: 6px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #ffffff;
  box-shadow: 0 18px 42px rgba(15, 23, 42, 0.18);
  max-height: calc(100vh - 16px);
  overflow-y: auto;
}

.request-context-menu__item {
  width: 100%;
  min-height: 30px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 9px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: #334155;
  font-size: 12px;
  font-weight: 600;
  text-align: left;
  cursor: pointer;
}

.request-context-menu__item:hover,
.request-context-menu__item:focus-visible {
  background: #eef6f8;
  color: #0f6b7e;
  outline: none;
}

.request-context-menu__separator {
  height: 1px;
  margin: 5px 4px;
  background: #e2e8f0;
}

/* Details */
.detail-tabs-container {
  height: 100%;
  display: flex;
  flex-direction: column;
  min-height: 0;
  background: #ffffff;
}

.detail-request-banner {
  display: grid;
  gap: 6px;
  padding: 8px 12px;
  border-bottom: 1px solid #192333;
  background: linear-gradient(180deg, #263141 0%, #1d2632 100%);
  color: #f8fafc;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08);
}

.detail-request-banner__main {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.detail-request-banner__method {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 52px;
  height: 24px;
  padding: 0 8px;
  border: 1px solid rgba(167, 220, 228, 0.86);
  border-radius: 6px;
  background: rgba(230, 246, 248, 0.12);
  color: #9ce3ed;
  font-size: 12px;
  font-weight: 850;
  letter-spacing: 0;
}

.detail-request-banner__url {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #f8fafc;
  font-family: 'SFMono-Regular', 'Menlo', 'Consolas', monospace;
  font-size: 12px;
  font-weight: 700;
}

.detail-request-banner__arrow {
  color: #94a3b8;
  font-size: 14px;
  font-weight: 800;
}

.detail-request-banner__status {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 22px;
  max-width: 190px;
  padding: 1px 8px;
  border-radius: 999px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  border: 1px solid rgba(148, 163, 184, 0.38);
  background: rgba(148, 163, 184, 0.16);
  color: #e2e8f0;
  font-size: 12px;
  font-weight: 800;
}

.detail-request-banner__status.success {
  border-color: rgba(110, 231, 183, 0.62);
  background: rgba(16, 185, 129, 0.18);
  color: #a7f3d0;
}

.detail-request-banner__status.warning {
  border-color: rgba(252, 211, 77, 0.64);
  background: rgba(245, 158, 11, 0.18);
  color: #fde68a;
}

.detail-request-banner__status.danger {
  border-color: rgba(252, 165, 165, 0.64);
  background: rgba(239, 68, 68, 0.18);
  color: #fecaca;
}

.detail-request-banner__meta {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 6px;
}

.detail-request-banner__meta-item {
  min-width: 0;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 5px;
  padding: 4px 7px;
  border: 1px solid rgba(148, 163, 184, 0.26);
  border-radius: 6px;
  background: rgba(15, 23, 42, 0.22);
}

.detail-request-banner__meta-label {
  color: #94a3b8;
  font-size: 10px;
  font-weight: 750;
  white-space: nowrap;
}

.detail-request-banner__meta-value {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #e2e8f0;
  font-family: 'SFMono-Regular', 'Menlo', 'Consolas', monospace;
  font-size: 11px;
  font-weight: 700;
}

.detail-tabs-header {
  display: flex;
  align-items: flex-end;
  gap: 4px;
  min-height: 34px;
  padding: 0 10px;
  background: #f5f7fa;
  border-bottom: 1px solid #dbe3ea;
  overflow-x: auto;
  overflow-y: hidden;
}

.detail-tab-item {
  flex: 0 0 auto;
  min-height: 28px;
  padding: 6px 10px 7px;
  border: 1px solid transparent;
  border-bottom: 0;
  border-radius: 6px 6px 0 0;
  font-size: 12px;
  font-weight: 750;
  color: #64748b;
  cursor: pointer;
  white-space: nowrap;
}

.detail-tab-item.active {
  color: #0f6b7e;
  border-color: #dbe3ea;
  background: #ffffff;
  box-shadow: inset 0 2px 0 #0f6b7e;
}

.detail-tab-item:focus-visible {
  outline: 2px solid rgba(15, 107, 126, 0.36);
  outline-offset: -2px;
}

.detail-tabs-content {
  flex: 1;
  min-height: 0;
  overflow: hidden;
  background: #ffffff;
}

.overview-scroll-container {
  padding: 0;
  background: #ffffff;
}

.charles-detail-scroll {
  background: #ffffff;
}

.charles-detail-section {
  padding: 6px 6px 20px;
  border-bottom: 1px solid #edf2f7;
}

.charles-detail-section:last-child {
  border-bottom: 0;
}

.charles-detail-title {
  margin-bottom: 12px;
  color: #0f6b7e;
  font-size: 13px;
  font-weight: 800;
}

.charles-detail-grid {
  grid-template-columns: minmax(132px, 210px) minmax(0, 1fr);
}

.charles-empty-note {
  margin-top: 16px;
}

.charles-note-list {
  display: grid;
  gap: 8px;
}

.charles-note-item {
  min-height: 34px;
  padding: 8px 10px;
  border-left: 3px solid #a7dce4;
  background: #f1f8fa;
  color: #334155;
  font-size: 13px;
  line-height: 1.45;
}

.request-overview-shell {
  min-height: 100%;
  padding: 0 22px 24px;
  color: #172033;
}

.request-overview-title {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  min-height: 58px;
  margin: 0 -22px;
  padding: 14px 22px 15px;
  border-bottom: 1px solid #dbe3ea;
  background: #f8fafc;
}

.request-overview-method {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 58px;
  height: 28px;
  padding: 0 10px;
  border-radius: 6px;
  border: 1px solid #a7dce4;
  background: #e6f6f8;
  color: #0f6b7e;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0;
}

.request-overview-url {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #111827;
  font-family: 'SFMono-Regular', 'Menlo', 'Consolas', monospace;
  font-size: 13px;
  font-weight: 650;
}

.request-overview-summary {
  display: grid;
  grid-template-columns: repeat(5, minmax(104px, 1fr));
  gap: 0;
  margin: 0 -22px;
  padding: 16px 22px;
  border-bottom: 1px solid #dbe3ea;
  background: #ffffff;
}

.request-overview-summary__item {
  min-width: 0;
  padding: 0 16px;
  border-left: 1px solid #e2e8f0;
}

.request-overview-summary__item:first-child {
  padding-left: 0;
  border-left: 0;
}

.request-overview-summary__label {
  margin-bottom: 6px;
  color: #64748b;
  font-size: 12px;
  font-weight: 700;
}

.request-overview-summary__value {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #172033;
  font-family: 'SFMono-Regular', 'Menlo', 'Consolas', monospace;
  font-size: 16px;
  font-weight: 800;
  line-height: 1.35;
}

.request-overview-summary__item.is-success .request-overview-summary__value {
  color: #047857;
}

.request-overview-summary__item.is-warning .request-overview-summary__value {
  color: #b45309;
}

.request-overview-summary__item.is-danger .request-overview-summary__value {
  color: #dc2626;
}

.request-overview-section {
  padding: 18px 0 2px;
  border-bottom: 1px solid #edf2f7;
}

.request-overview-section:last-child {
  border-bottom: 0;
}

.request-overview-section__title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  color: #0f6b7e;
  font-size: 12px;
  font-weight: 800;
}

.request-overview-section__title::before {
  content: '';
  width: 3px;
  height: 13px;
  border-radius: 999px;
  background: #0f6b7e;
}

.request-overview-grid {
  display: grid;
  grid-template-columns: minmax(128px, 220px) minmax(0, 1fr);
  column-gap: 26px;
  row-gap: 0;
  border-top: 1px solid #eef2f7;
}

.request-overview-label {
  min-width: 0;
  padding: 7px 0;
  border-bottom: 1px solid #eef2f7;
  color: #64748b;
  font-size: 13px;
  font-weight: 650;
  line-height: 1.5;
}

.request-overview-value {
  min-width: 0;
  padding: 7px 0;
  border-bottom: 1px solid #eef2f7;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #172033;
  font-family: 'SFMono-Regular', 'Menlo', 'Consolas', monospace;
  font-size: 13px;
  line-height: 1.5;
}

.section-block { margin-bottom: 24px; }
.section-title { margin-bottom: 8px; display: flex; align-items: center; }
.section-badge { font-size: 12px; padding: 2px 8px; border-radius: 4px; font-weight: 600; }
.request-badge { background: #e0f2fe; color: #075985; }
.response-badge { background: #ecfdf5; color: #10b981; }

.detail-scroll-container.body-detail-scroll {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px;
  background: #f8fafc;
  overflow: auto;
  container-type: inline-size;
  container-name: body-detail;
}

.body-detail-scroll .detail-alert {
  flex: 0 0 auto;
}

.content-body-grid {
  flex: 1 1 auto;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: minmax(0, 1fr);
  gap: 10px;
}

.content-body-grid.has-request-context {
  grid-template-rows: minmax(190px, 0.75fr) minmax(280px, 1.25fr);
}

.content-body-grid.has-query-and-body {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.content-payload-panel--query {
  --payload-min-height: 120px;
  grid-column: 1 / -1;
  grid-row: 1;
}

.content-payload-panel--request {
  --payload-min-height: 160px;
  grid-column: 1 / -1;
  grid-row: 1;
}

.content-body-grid.has-query-and-body .content-payload-panel--query {
  grid-column: 1;
}

.content-body-grid.has-query-and-body .content-payload-panel--request {
  grid-column: 2;
}

.content-payload-panel--response {
  --payload-min-height: 260px;
  grid-column: 1 / -1;
  grid-row: 2;
}

.content-body-grid:not(.has-request-context) .content-payload-panel--response {
  grid-row: 1;
}

@container body-detail (max-width: 720px) {
  .content-body-grid.has-query-and-body {
    flex: 1 0 600px;
    min-height: 600px;
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: minmax(200px, 0.5fr) minmax(120px, 0.3fr) minmax(260px, 0.7fr);
  }

  .content-body-grid.has-query-and-body .content-payload-panel--query {
    grid-column: 1;
    grid-row: 2;
  }

  .content-body-grid.has-query-and-body .content-payload-panel--request {
    grid-column: 1;
    grid-row: 1;
  }

  .content-body-grid.has-query-and-body .content-payload-panel--response {
    grid-column: 1;
    grid-row: 3;
  }
}

.content-payload-panel {
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid #d9e3ee;
  border-radius: 8px;
  background: #ffffff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}

.content-payload-panel .detail-section {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.content-payload-panel :deep(.json-viewer) {
  flex: 1 1 auto;
  min-height: var(--payload-min-height, 180px);
  display: flex;
  flex-direction: column;
  border: 0;
  border-radius: 0;
  box-shadow: none;
}

.content-payload-panel :deep(.json-viewer-header) {
  flex: 0 0 auto;
  min-height: 40px;
  padding: 6px 8px 6px 10px;
  background: #fbfdff;
  border-bottom-color: #e5edf4;
}

.content-payload-panel :deep(.json-viewer-title) {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
}

.content-payload-panel :deep(.json-viewer-actions) {
  flex: 0 0 auto;
  gap: 5px;
}

.content-payload-panel :deep(.json-viewer-actions .el-button) {
  min-height: 28px;
  height: 28px;
  padding: 0 8px !important;
}

.content-payload-panel :deep(.json-viewer-content) {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.content-payload-panel :deep(.json-formatted),
.content-payload-panel :deep(.json-raw) {
  flex: 1 1 auto;
  min-height: 0;
  max-height: none;
  overflow: auto;
  background-color: #ffffff;
}

.content-payload-panel :deep(.json-formatted) {
  padding: 10px 12px;
}

.content-payload-panel :deep(.json-raw) {
  display: flex;
}

.content-payload-panel :deep(.json-textarea),
.content-payload-panel :deep(.json-raw .el-textarea),
.content-payload-panel :deep(.json-raw .el-textarea__inner) {
  flex: 1 1 auto;
  min-height: 0;
  height: 100%;
}

.content-payload-panel :deep(.json-raw .el-textarea__inner) {
  overflow: auto;
}

.content-viewer-title {
  min-width: 0;
  display: inline-flex;
  align-items: baseline;
  gap: 8px;
  width: 100%;
  max-width: 100%;
}

.content-viewer-title > span:first-child {
  flex: 0 0 auto;
  white-space: nowrap;
}

.content-viewer-meta,
.section-meta,
.empty-meta {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #64748b;
  font-family: 'SFMono-Regular', 'Menlo', 'Consolas', monospace;
  font-size: 11px;
  font-weight: 650;
}

.content-viewer-meta {
  flex: 1 1 auto;
}

.section-title .section-meta {
  margin-left: 8px;
}

.content-payload-empty {
  flex: 1 1 auto;
  min-height: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 20px;
  background:
    linear-gradient(180deg, rgba(248, 250, 252, 0.72), #ffffff);
  text-align: center;
}

.content-payload-panel .image-preview-panel,
.content-payload-panel .binary-preview-panel {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
  border: 0;
  border-radius: 0;
}

.content-payload-panel .image-preview-stage,
.content-payload-panel .image-preview-empty {
  flex: 1 1 auto;
  min-height: 0;
}

.image-preview-panel,
.binary-preview-panel {
  border: 1px solid #dbe3ea;
  border-radius: 8px;
  background: #f8fafc;
  overflow: hidden;
}

.image-preview-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-bottom: 1px solid #e2e8f0;
  background: #ffffff;
  color: #475569;
  font-size: 12px;
}

.image-preview-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-weight: 600;
  color: #0f6b7e;
}

.image-preview-title span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.image-preview-size {
  flex-shrink: 0;
  font-family: 'Menlo', monospace;
  color: #64748b;
}

.image-preview-stage {
  min-height: 260px;
  max-height: 560px;
  padding: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  background:
    linear-gradient(45deg, #eef2f7 25%, transparent 25%),
    linear-gradient(-45deg, #eef2f7 25%, transparent 25%),
    linear-gradient(45deg, transparent 75%, #eef2f7 75%),
    linear-gradient(-45deg, transparent 75%, #eef2f7 75%);
  background-size: 20px 20px;
  background-position: 0 0, 0 10px, 10px -10px, -10px 0;
}

.image-preview-img {
  max-width: 100%;
  max-height: 528px;
  object-fit: contain;
  border-radius: 6px;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.12);
  background: white;
}

.image-preview-empty {
  min-height: 180px;
  padding: 24px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  text-align: center;
  color: #64748b;
  font-size: 13px;
}

.empty-state, .empty-requests {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
}

.empty-state :deep(.el-empty),
.empty-requests :deep(.el-empty) {
  --el-empty-padding: 18px 0;
}

.empty-state :deep(.el-empty__description),
.empty-requests :deep(.el-empty__description) {
  margin-top: 8px;
  color: #64748b;
  font-size: 13px;
}

.capture-empty-icon { display: grid; place-items: center; width: 64px; height: 64px; border: 1px solid #c8dbff; border-radius: 18px; background: #eef5ff; color: #4381ce; }
.capture-empty-icon :deep(svg), .capture-empty-icon :deep(svg *) { fill: currentColor; }
.capture-empty-icon.is-detail { border-color: var(--np-border); background: var(--np-surface-soft); color: #71839a; }
.capture-empty-description { max-width: 340px; margin: 0 auto 18px; padding: 0 16px; color: var(--np-text-muted); font-size: 12px; line-height: 1.8; text-align: center; }
.capture-empty-shortcuts { display: flex; justify-content: center; flex-wrap: wrap; gap: 16px; color: var(--np-text-muted); font-size: 11px; }
.capture-empty-shortcuts kbd { padding: 3px 5px; border: 1px solid var(--np-border); border-radius: 4px; background: var(--np-surface-soft); font-size: 10px; }
.empty-requests :deep(.el-empty__description p), .empty-state :deep(.el-empty__description p) { color: var(--np-text); font-weight: 600; font-size: 15px; }
.empty-requests :deep(.el-empty__bottom), .empty-state :deep(.el-empty__bottom) { margin-top: 12px; }

.empty-text { color: #9ca3af; font-size: 13px; margin-top: 8px; }

/* 自定义滚动条样式 - 优化滚动体验 */
.vh-content::-webkit-scrollbar,
.detail-scroll-container::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

.vh-content::-webkit-scrollbar-track,
.detail-scroll-container::-webkit-scrollbar-track {
  background: transparent;
  border-radius: 3px;
}

.vh-content::-webkit-scrollbar-thumb,
.detail-scroll-container::-webkit-scrollbar-thumb {
  background: rgba(0, 0, 0, 0.15);
  border-radius: 3px;
  transition: background 0.2s ease;
}

.vh-content::-webkit-scrollbar-thumb:hover,
.detail-scroll-container::-webkit-scrollbar-thumb:hover {
  background: rgba(0, 0, 0, 0.25);
}

/* Firefox 滚动条 */
.vh-content,
.detail-scroll-container {
  scrollbar-width: thin;
  scrollbar-color: rgba(0, 0, 0, 0.15) transparent;
}

/* 优化详情区域滚动 */
.detail-scroll-container {
  padding: 16px;
  height: 100%;
  overflow-y: auto;
  overflow-x: hidden;
  /* 优化滚动性能 */
  -webkit-overflow-scrolling: touch;
  will-change: scroll-position;
  scroll-behavior: smooth;
  contain: layout style paint;
}

.detail-scroll-container.overview-scroll-container {
  padding: 0;
}

/* 优化方法标签和状态标签的渲染 */
.method-tag,
.status-tag {
  flex-shrink: 0;
  /* 优化渲染 */
  contain: layout style;
  /* 防止文字选择时的重排 */
  user-select: none;
}

.time-tag {
  flex-shrink: 0;
  user-select: none;
}

.monitor-desktop-workbench.monitor-page {
  position: relative;
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 0;
  padding: 0;
  overflow: hidden;
  background: #f8fafc;
  color: #111827;
}

.monitor-desktop-workbench .vh-layout {
  flex: 1 1 auto;
  min-height: 0;
  gap: 0;
  padding: 0 0 34px;
  background: #f8fafc;
}

.monitor-desktop-workbench .vh-card {
  border-radius: 0 !important;
  border: 0 !important;
  box-shadow: none !important;
  background: #ffffff;
}

.monitor-desktop-workbench .request-list-panel .vh-card {
  border-right: 1px solid #e1e8f0 !important;
}

.monitor-desktop-workbench .request-detail-panel .vh-card {
  border-left: 1px solid #edf2f7 !important;
}

.monitor-desktop-workbench .vh-card :deep(.el-card__header) {
  min-height: 38px;
  padding: 5px 14px !important;
  background: #fbfdff;
  border-bottom-color: #e5edf4;
}

.monitor-desktop-workbench .vh-card :deep(.el-card__body) {
  padding: 0 !important;
}

.monitor-desktop-workbench .header-title {
  font-size: 13px;
}

.monitor-desktop-workbench .list-view-toggle :deep(.el-button) {
  min-height: 24px;
  height: 24px;
  padding: 0 8px;
}

.monitor-desktop-workbench .panel-resizer {
  flex-basis: 12px;
  margin: 0 -6px;
}

.monitor-desktop-workbench .panel-resizer__handle {
  width: 7px;
  min-height: 108px;
  background: #7aa9b8;
  opacity: 0.74;
  box-shadow: 0 0 0 1px rgba(15, 107, 126, 0.14), 0 0 0 5px rgba(15, 107, 126, 0.045);
}

.monitor-desktop-workbench .panel-resizer:hover .panel-resizer__handle,
.monitor-desktop-workbench .panel-resizer:focus-visible .panel-resizer__handle,
.monitor-desktop-workbench .vh-layout.is-resizing .panel-resizer__handle {
  width: 8px;
  background: #0f6b7e;
  opacity: 1;
  box-shadow: 0 0 0 6px rgba(15, 107, 126, 0.11);
}

.monitor-desktop-workbench .compact-request-table {
  min-width: 820px;
  font-size: 12px;
}

.monitor-desktop-workbench .compact-table-head,
.monitor-desktop-workbench .compact-table-row {
  grid-template-columns: 102px 70px minmax(130px, 1.05fr) minmax(220px, 1.55fr) 64px 66px 76px 70px 88px;
  gap: 8px;
}

.monitor-desktop-workbench .compact-table-head {
  height: 36px;
  padding: 0 14px;
  background: #f7fafc;
  color: #475569;
  border-bottom: 1px solid #e2e8f0;
}

.monitor-desktop-workbench .compact-table-row {
  min-height: 38px;
  padding: 0 14px;
  border-bottom: 1px solid #edf2f7;
}

.monitor-desktop-workbench .compact-table-row.active {
  background: #eaf6ff;
  box-shadow: inset 3px 0 0 #1677ff;
}

.domain-cell {
  color: #1f2937;
  font-weight: 650;
}

.path-cell {
  color: #0f172a;
  font-family: 'SFMono-Regular', 'Menlo', 'Consolas', monospace;
}

.type-cell,
.source-cell {
  color: #475569;
}

.monitor-desktop-workbench .method-tag {
  min-width: 52px;
  padding: 2px 7px;
  border-radius: 5px;
  background: transparent;
  box-shadow: inset 0 0 0 1px currentColor;
}

.monitor-desktop-workbench .method-tag.get { color: #16a34a; }
.monitor-desktop-workbench .method-tag.post { color: #2563eb; }
.monitor-desktop-workbench .method-tag.put { color: #ea580c; }
.monitor-desktop-workbench .method-tag.patch { color: #0f766e; }
.monitor-desktop-workbench .method-tag.delete { color: #dc2626; }
.monitor-desktop-workbench .method-tag.head,
.monitor-desktop-workbench .method-tag.options { color: #64748b; }

.monitor-desktop-workbench .status-tag {
  min-width: 44px;
  justify-content: center;
  padding: 2px 7px;
  border-radius: 5px;
  box-shadow: none;
}

.monitor-desktop-workbench .status-tag.success {
  color: #16a34a;
  background: #dcfce7;
  border-color: #bbf7d0;
}

.monitor-desktop-workbench .status-tag.warning {
  color: #c2410c;
  background: #ffedd5;
  border-color: #fed7aa;
}

.monitor-desktop-workbench .status-tag.danger {
  color: #dc2626;
  background: #fee2e2;
  border-color: #fecaca;
}

.monitor-desktop-workbench .detail-tabs-header {
  min-height: 46px;
  padding: 0 14px;
  background: #fbfdff;
  border-bottom-color: #e5edf4;
}

.monitor-desktop-workbench .detail-tab-item {
  min-height: 40px;
  padding: 12px 12px 10px;
  border-radius: 0;
  color: #475569;
  font-size: 13px;
}

.monitor-desktop-workbench .detail-tab-item.active {
  color: #1677ff;
  border-color: transparent;
  box-shadow: inset 0 -3px 0 #1677ff;
}

.monitor-desktop-workbench .detail-request-banner {
  padding: 12px 14px;
  border-bottom-color: #e5e7eb;
  background: #172033;
}

.monitor-desktop-workbench .request-overview-title {
  min-height: 58px;
  background: #ffffff;
}

.monitor-desktop-workbench .monitor-status-bar {
  left: 0;
  right: 0;
  bottom: 0;
  height: 30px;
  min-height: 30px;
  border-width: 1px 0 0;
  border-radius: 0;
  box-shadow: none;
  background: rgba(248, 250, 252, 0.98);
}

/* Responsive */
@media (max-width: 1024px) {
  .monitor-top-search { min-width: 0; }
  /* 窄屏仍保留地区和弱网入口，通过顶部工具栏横向滚动访问。 */
  .vh-layout { flex-direction: column; }
  .vh-layout.horizontal { align-items: stretch; }
  .request-list-panel,
  .request-detail-panel {
    flex: 1 1 auto;
    width: 100%;
    min-width: 0;
  }
  .panel-resizer { display: none; }
  .vh-container { height: 50%; }
  .detail-request-banner {
    padding: 12px 14px;
  }
  .detail-request-banner__meta {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .request-overview-shell { padding: 0 16px 18px; }
  .request-overview-title {
    margin: 0 -16px;
    padding-left: 16px;
    padding-right: 16px;
  }
  .request-overview-summary {
    margin: 0 -16px;
    padding-left: 16px;
    padding-right: 16px;
  }
  .request-overview-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .request-overview-summary__item {
    padding: 10px 14px;
    border-left: 0;
    border-top: 1px solid #e2e8f0;
  }
  .request-overview-summary__item:nth-child(-n + 2) { border-top: 0; }
  .request-overview-summary__item:nth-child(odd) { padding-left: 0; }
  .request-overview-grid { grid-template-columns: minmax(112px, 160px) minmax(0, 1fr); }
  .charles-detail-grid { grid-template-columns: minmax(112px, 160px) minmax(0, 1fr); }
}

@media (max-width: 768px) {
  .monitor-desktop-workbench.monitor-page {
    height: 100vh;
    min-height: 100vh;
    overflow: hidden;
  }

  .monitor-header {
    height: auto;
    min-height: 56px;
    align-items: flex-start;
    gap: 8px;
  }

  .header-left {
    min-width: 0;
    flex-wrap: wrap;
  }

  .stats-badges {
    width: 100%;
    overflow-x: auto;
    padding-bottom: 2px;
  }

  .vh-layout {
    min-height: 720px;
  }

  .vh-container {
    min-height: 356px;
  }

  .request-detail-panel .card-header {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .request-detail-panel .header-title {
    width: 100%;
  }

  .detail-action-bar {
    width: 100%;
    flex-wrap: nowrap;
    justify-content: flex-start;
    overflow-x: auto;
    overflow-y: hidden;
    gap: 6px;
    padding-bottom: 2px;
    scrollbar-width: none;
  }

  .detail-action-bar::-webkit-scrollbar {
    display: none;
  }

  .detail-state-tag,
  .detail-icon-action {
    flex: 0 0 auto;
  }

  .detail-icon-action {
    width: 32px;
    height: 32px;
  }

  .detail-request-banner__main {
    grid-template-columns: auto minmax(0, 1fr);
  }

  .detail-request-banner__arrow {
    display: none;
  }

  .detail-request-banner__status {
    justify-self: start;
    max-width: 100%;
  }

  .detail-request-banner__meta {
    grid-template-columns: 1fr;
  }

  .request-overview-title {
    grid-template-columns: 1fr auto;
    gap: 8px;
  }

  .request-overview-method {
    grid-column: 1 / -1;
    justify-self: start;
  }

  .request-overview-grid {
    grid-template-columns: 1fr;
    row-gap: 4px;
  }

  .charles-detail-grid {
    grid-template-columns: 1fr;
  }

  .request-overview-summary {
    grid-template-columns: 1fr;
  }

  .request-overview-summary__item,
  .request-overview-summary__item:nth-child(odd) {
    padding: 10px 0;
  }

  .request-overview-summary__item:nth-child(2) {
    border-top: 1px solid #e2e8f0;
  }

  .request-overview-label {
    margin-top: 6px;
  }

  .content-body-grid.has-request-context {
    flex: 0 0 auto;
    min-height: 480px;
  }

  .content-body-grid.has-query-and-body {
    min-height: 600px;
  }

  .monitor-status-bar {
    grid-template-columns: 1fr;
    align-items: start;
    height: auto;
    min-height: 30px;
    padding-top: 5px;
    padding-bottom: 5px;
  }

  .monitor-status-bar__selected {
    text-align: left;
  }

}
</style>
