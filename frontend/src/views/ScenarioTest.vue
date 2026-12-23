<template>
  <div class="scenario-test-container tool-page stack">
    <div class="tool-hero">
      <div class="tool-hero__main">
        <div class="tool-hero__icon">
          <el-icon :size="24"><VideoCamera /></el-icon>
        </div>
        <div class="tool-hero__text">
          <span class="tool-hero__eyebrow">场景回放</span>
          <h1 class="tool-hero__title">场景录制与回放</h1>
          <p class="tool-hero__subtitle">把真实请求录制成可复用场景，用回放结果验证接口稳定性。</p>
        </div>
      </div>
      <div class="tool-hero__actions">
          <el-button type="primary" @click="createNewScenario">
            <el-icon><Plus /></el-icon>
            新建场景
          </el-button>
          <el-button @click="refreshScenarios">
            <el-icon><Refresh /></el-icon>
            刷新
          </el-button>
      </div>
    </div>

    <div class="metric-strip">
      <div class="metric-tile">
        <div class="metric-tile__icon">
          <el-icon><VideoCamera /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ scenarioSummary.total }}</div>
          <div class="metric-tile__label">场景总数</div>
        </div>
      </div>
      <div class="metric-tile">
        <div class="metric-tile__icon warning">
          <el-icon><VideoCameraFilled /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ scenarioSummary.recording }}</div>
          <div class="metric-tile__label">录制中</div>
        </div>
      </div>
      <div class="metric-tile">
        <div class="metric-tile__icon success">
          <el-icon><VideoPlay /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ scenarioSummary.executing }}</div>
          <div class="metric-tile__label">执行中</div>
        </div>
      </div>
      <div class="metric-tile">
        <div class="metric-tile__icon info">
          <el-icon><TrendCharts /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ scenarioSummary.recordings }}</div>
          <div class="metric-tile__label">累计录制</div>
        </div>
      </div>
    </div>

    <!-- 操作栏 -->
    <div class="toolbar-panel scenario-toolbar">
      <div class="toolbar-panel__group toolbar-left">
        <el-tag type="info" effect="plain">{{ filteredScenarios.length }} 个匹配场景</el-tag>
      </div>
        
      <div class="toolbar-panel__group toolbar-right">
          <el-input
            v-model="searchKeyword"
            placeholder="搜索场景..."
            style="width: 200px"
            clearable
          >
            <template #prefix>
              <el-icon><Search /></el-icon>
            </template>
          </el-input>
      </div>
    </div>

    <!-- 场景列表 -->
    <el-alert
      v-if="scenarioLoadError"
      title="后端服务不可用，无法获取场景列表"
      type="error"
      show-icon
      :closable="false"
      class="page-error-alert"
    >
      <template #default>
        <div class="page-error-alert__content">
          <span>{{ scenarioLoadError }}</span>
          <div class="page-error-alert__actions">
            <el-button size="small" type="primary" @click="refreshScenarios">
              <el-icon><Refresh /></el-icon>
              重试
            </el-button>
            <el-button size="small" @click="openSettings">
              打开系统设置
            </el-button>
          </div>
        </div>
      </template>
    </el-alert>

    <div class="surface-panel scenario-list-panel" v-loading="scenariosLoading">
      <div class="surface-panel__header">
        <h2 class="surface-panel__title">场景列表</h2>
        <span class="surface-panel__meta">录制、回放、查看执行详情</span>
      </div>
      <div class="scenario-grid">
        <el-card
          v-for="scenario in filteredScenarios"
          :key="scenario.id"
          class="scenario-card"
          :class="{ 'recording': isRecording(scenario.id), 'executing': isExecuting(scenario.id) }"
        >
          <template #header>
            <div class="card-header">
              <div class="scenario-info">
                <h3>{{ scenario.name }}</h3>
                <p class="scenario-desc">{{ scenario.description || '暂无描述' }}</p>
              </div>
              <div class="scenario-actions">
                <el-dropdown @command="(command) => handleScenarioAction(command, scenario)">
                  <el-button size="small" text>
                    <el-icon><MoreFilled /></el-icon>
                  </el-button>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item command="edit">编辑</el-dropdown-item>
                      <el-dropdown-item command="delete" divided>删除</el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
              </div>
            </div>
          </template>

          <!-- 场景状态 -->
          <div class="scenario-status">
            <div class="status-item">
              <el-icon><VideoCamera /></el-icon>
              <span>录制: {{ getRecordingCount(scenario.id) }} 个</span>
            </div>
            <div class="status-item">
              <el-icon><VideoPlay /></el-icon>
              <span>执行: {{ getExecutionCount(scenario.id) }} 次</span>
            </div>
            <div class="status-item" v-if="getSuccessRate(scenario.id) !== null">
              <el-icon><TrendCharts /></el-icon>
              <span>成功率: {{ getSuccessRate(scenario.id) }}%</span>
            </div>
          </div>

          <!-- 录制状态指示器 -->
          <div v-if="isRecording(scenario.id)" class="recording-indicator">
            <el-icon class="recording-icon"><VideoCamera /></el-icon>
            <span>正在录制... ({{ getRecordingStatus(scenario.id)?.request_count || 0 }} 个请求)</span>
          </div>

          <!-- 执行状态指示器 -->
          <div v-if="isExecuting(scenario.id)" class="executing-indicator">
            <el-icon class="executing-icon"><VideoPlay /></el-icon>
            <span>正在执行... ({{ getExecutionProgress(scenario.id) }})</span>
          </div>

          <!-- 操作按钮 -->
          <div class="scenario-actions-bottom">
            <el-button-group>
              <el-button 
                size="small" 
                type="primary" 
                @click="showRecordingDialog(scenario)"
                :disabled="isRecording(scenario.id) || isExecuting(scenario.id)"
              >
                <el-icon><VideoCamera /></el-icon>
                开始录制
              </el-button>
              
              <el-button 
                size="small" 
                type="danger" 
                @click="stopRecording(scenario.id)"
                v-if="isRecording(scenario.id)"
              >
                <el-icon><VideoCameraFilled /></el-icon>
                停止录制
              </el-button>
              
              <el-button 
                size="small" 
                type="success" 
                @click="showExecutionDialog(scenario)"
                :disabled="isRecording(scenario.id) || isExecuting(scenario.id) || getRecordingCount(scenario.id) === 0"
              >
                <el-icon><VideoPlay /></el-icon>
                执行回放
              </el-button>
            </el-button-group>
            
            <el-button size="small" @click="viewScenarioDetails(scenario)">
              <el-icon><View /></el-icon>
              查看详情
            </el-button>
            <el-button
              size="small"
              plain
              :disabled="aiWorkbench.busy"
              @click="analyzeScenarioWithAI(scenario)"
            >
              <el-icon><MagicStick /></el-icon>
              AI 分析
            </el-button>
          </div>
        </el-card>
      </div>
      <el-empty v-if="!scenarioLoadError && filteredScenarios.length === 0" description="暂无场景">
        <div class="empty-state-actions">
          <el-button type="primary" @click="createNewScenario">
            <el-icon><Plus /></el-icon>
            新建场景
          </el-button>
        </div>
      </el-empty>
    </div>

    <!-- 创建场景对话框 -->
    <el-dialog 
      v-model="showCreateDialog" 
      title="新建场景" 
      width="min(600px, calc(100vw - 32px))"
      @close="handleCreateDialogClose"
      :close-on-click-modal="false"
      :close-on-press-escape="true"
      class="scenario-dialog"
    >
      <el-form :model="createForm" :rules="createRules" ref="createFormRef" label-width="100px">
        <el-form-item label="场景名称" prop="name">
          <el-input v-model="createForm.name" placeholder="请输入场景名称" />
        </el-form-item>
        
        <el-form-item label="场景描述" prop="description">
          <el-input 
            v-model="createForm.description" 
            type="textarea" 
            :rows="3" 
            placeholder="请输入场景描述（可选）" 
          />
        </el-form-item>

        <el-form-item label="回放配置">
          <el-card>
            <template #header>
              <span>请求头替换配置</span>
            </template>
            <div class="header-replacements">
              <div v-for="(replacement, index) in createForm.headerReplacements" :key="index" class="replacement-item">
                <el-input 
                  v-model="replacement.name" 
                  placeholder="请求头名称（如: X-Test-Token）" 
                  class="replacement-input replacement-input--name"
                />
                <el-input 
                  v-model="replacement.value" 
                  placeholder="替换值" 
                  class="replacement-input replacement-input--value"
                />
                <el-tooltip content="删除请求头替换" placement="top">
                  <el-button
                    class="replacement-remove"
                    size="small"
                    type="danger"
                    plain
                    circle
                    aria-label="删除请求头替换"
                    @click="removeHeaderReplacement(index)"
                  >
                    <el-icon><Delete /></el-icon>
                  </el-button>
                </el-tooltip>
              </div>
              <el-button @click="addHeaderReplacement" size="small" type="primary">
                <el-icon><Plus /></el-icon>
                添加请求头替换
              </el-button>
            </div>
          </el-card>
        </el-form-item>
      </el-form>
      
      <template #footer>
        <el-button @click="handleCreateDialogClose">取消</el-button>
        <el-button type="primary" @click="createScenario" :loading="creating">创建</el-button>
      </template>
    </el-dialog>

    <!-- 录制配置对话框 -->
    <el-dialog 
      v-model="showRecordDialog" 
      title="开始录制" 
      width="min(600px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="true"
      class="scenario-dialog"
    >
      <el-form :model="recordForm" :rules="recordRules" ref="recordFormRef" label-width="100px">
        <el-form-item label="录制名称" prop="name">
          <el-input v-model="recordForm.name" placeholder="请输入录制名称" />
        </el-form-item>
        
        <el-form-item label="录制描述">
          <el-input 
            v-model="recordForm.description" 
            type="textarea" 
            :rows="2" 
            placeholder="请输入录制描述（可选）" 
          />
        </el-form-item>

        <el-form-item label="过滤配置">
          <el-card>
            <el-form-item label="域名过滤">
              <el-input 
                v-model="recordForm.domainFilter" 
                placeholder="只录制包含这些域名的请求，多个用逗号分隔" 
              />
            </el-form-item>
            
            <el-form-item label="请求方法">
              <el-checkbox-group v-model="recordForm.methods">
                <el-checkbox label="GET">GET</el-checkbox>
                <el-checkbox label="POST">POST</el-checkbox>
                <el-checkbox label="PUT">PUT</el-checkbox>
                <el-checkbox label="DELETE">DELETE</el-checkbox>
              </el-checkbox-group>
            </el-form-item>
            
            <el-form-item label="URL 模式">
              <el-input 
                v-model="recordForm.urlPatterns" 
                placeholder="只录制包含这些 URL 模式的请求，多个用逗号分隔"
              />
            </el-form-item>
          </el-card>
        </el-form-item>
      </el-form>
      
      <template #footer>
        <el-button @click="showRecordDialog = false">取消</el-button>
        <el-button type="primary" @click="startRecording" :loading="recording">开始录制</el-button>
      </template>
    </el-dialog>

    <!-- 编辑场景对话框 -->
    <el-dialog 
      v-model="showEditDialog" 
      title="编辑场景" 
      width="min(600px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="true"
      class="scenario-dialog"
    >
      <el-form :model="editForm" :rules="editRules" ref="editFormRef" label-width="100px">
        <el-form-item label="场景名称" prop="name">
          <el-input v-model="editForm.name" placeholder="请输入场景名称" />
        </el-form-item>
        
        <el-form-item label="场景描述" prop="description">
          <el-input 
            v-model="editForm.description" 
            type="textarea" 
            :rows="3" 
            placeholder="请输入场景描述（可选）" 
          />
        </el-form-item>

        <el-form-item label="回放配置">
          <el-card>
            <template #header>
              <span>请求头替换配置</span>
            </template>
            <div class="header-replacements">
              <div v-for="(replacement, index) in editForm.headerReplacements" :key="index" class="replacement-item">
                <el-input 
                  v-model="replacement.name" 
                  placeholder="请求头名称（如: X-Test-Token）" 
                  class="replacement-input replacement-input--name"
                />
                <el-input 
                  v-model="replacement.value" 
                  placeholder="替换值" 
                  class="replacement-input replacement-input--value"
                />
                <el-tooltip content="删除请求头替换" placement="top">
                  <el-button
                    class="replacement-remove"
                    size="small"
                    type="danger"
                    plain
                    circle
                    aria-label="删除请求头替换"
                    @click="removeEditHeaderReplacement(index)"
                  >
                    <el-icon><Delete /></el-icon>
                  </el-button>
                </el-tooltip>
              </div>
              <el-button @click="addEditHeaderReplacement" size="small" type="primary">
                <el-icon><Plus /></el-icon>
                添加请求头替换
              </el-button>
            </div>
          </el-card>
        </el-form-item>
      </el-form>
      
      <template #footer>
        <el-button @click="showEditDialog = false">取消</el-button>
        <el-button type="primary" @click="updateScenario" :loading="updating">保存</el-button>
      </template>
    </el-dialog>

    <!-- 场景详情对话框 -->
    <el-dialog 
      v-model="showDetailDialog" 
      title="场景详情" 
      width="min(800px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="true"
      class="scenario-dialog scenario-detail-dialog"
    >
      <div v-if="currentScenarioDetail">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="场景名称">{{ currentScenarioDetail.name }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatDateTime(currentScenarioDetail.created_at) }}</el-descriptions-item>
          <el-descriptions-item label="场景描述" :span="2">
            {{ currentScenarioDetail.description || '暂无描述' }}
          </el-descriptions-item>
          <el-descriptions-item label="录制数量">{{ getRecordingCount(currentScenarioDetail.id) }}</el-descriptions-item>
          <el-descriptions-item label="执行次数">{{ getExecutionCount(currentScenarioDetail.id) }}</el-descriptions-item>
          <el-descriptions-item label="成功率" v-if="getSuccessRate(currentScenarioDetail.id) !== null">
            {{ getSuccessRate(currentScenarioDetail.id) }}%
          </el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag v-if="currentScenarioDetail.is_active" type="success">启用</el-tag>
            <el-tag v-else type="danger">禁用</el-tag>
          </el-descriptions-item>
        </el-descriptions>

        <!-- 请求头替换配置 -->
        <el-divider content-position="left">请求头替换配置</el-divider>
        <div v-if="currentScenarioDetail.replay_config?.header_replacements">
          <el-table
            :data="getHeaderReplacementsArray(currentScenarioDetail.replay_config.header_replacements)"
            style="width: 100%"
            empty-text="暂无请求头替换配置"
          >
            <el-table-column prop="name" label="请求头名称" />
            <el-table-column prop="value" label="替换值" />
          </el-table>
        </div>
        <el-empty v-else description="暂无请求头替换配置" />

        <!-- 录制列表 -->
        <el-divider content-position="left">录制列表</el-divider>
        <el-table
          :data="scenarioRecordings"
          style="width: 100%"
          v-loading="loadingRecordings"
          empty-text="暂无录制"
        >
          <el-table-column prop="name" label="录制名称" />
          <el-table-column prop="status" label="状态">
            <template #default="scope">
              <el-tag :type="getRecordingStatusType(scope.row.status)">
                {{ getRecordingStatusText(scope.row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="total_requests" label="请求数量" />
          <el-table-column prop="created_at" label="创建时间">
            <template #default="scope">
              {{ formatDateTime(scope.row.created_at) }}
            </template>
          </el-table-column>
          <el-table-column label="操作" width="150">
            <template #default="scope">
              <el-button size="small" @click="viewRecordingDetail(scope.row)">查看</el-button>
              <el-button size="small" type="danger" @click="deleteRecording(scope.row)" 
                         :disabled="scope.row.status === 'recording'">删除</el-button>
            </template>
          </el-table-column>
        </el-table>

        <!-- 执行历史 -->
        <el-divider content-position="left">执行历史</el-divider>
        <el-table
          :data="scenarioExecutions"
          style="width: 100%"
          v-loading="loadingExecutions"
          empty-text="暂无执行记录"
        >
          <el-table-column prop="name" label="执行名称" />
          <el-table-column prop="status" label="状态">
            <template #default="scope">
              <el-tag :type="getExecutionStatusType(scope.row.status)">
                {{ getExecutionStatusText(scope.row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="success_requests" label="成功/总数">
            <template #default="scope">
              {{ scope.row.success_requests }}/{{ scope.row.total_requests }}
            </template>
          </el-table-column>
          <el-table-column prop="duration" label="耗时(秒)" />
          <el-table-column prop="created_at" label="执行时间">
            <template #default="scope">
              {{ formatDateTime(scope.row.created_at) }}
            </template>
          </el-table-column>
          <el-table-column label="操作" width="150">
            <template #default="scope">
              <el-button size="small" @click="viewExecutionDetail(scope.row)">查看</el-button>
              <el-button size="small" type="danger" @click="deleteExecution(scope.row)"
                         :disabled="scope.row.status === 'running' || scope.row.status === 'executing'">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </el-dialog>

    <!-- 录制详情对话框 -->
    <el-dialog 
      v-model="showRecordingDetailDialog" 
      title="录制详情" 
      width="min(1000px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="true"
      class="scenario-dialog scenario-detail-dialog"
    >
      <div v-if="currentRecordingDetail">
        <!-- 录制基本信息 -->
        <el-card class="mb-4">
          <template #header>
            <span>录制信息</span>
          </template>
          <el-descriptions :column="2" border>
            <el-descriptions-item label="录制名称">{{ currentRecordingDetail.recording.name }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag :type="getRecordingStatusType(currentRecordingDetail.recording.status)">
                {{ getRecordingStatusText(currentRecordingDetail.recording.status) }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="开始时间">{{ formatDateTime(currentRecordingDetail.recording.started_at) }}</el-descriptions-item>
            <el-descriptions-item label="完成时间">{{ formatDateTime(currentRecordingDetail.recording.completed_at) || '未完成' }}</el-descriptions-item>
            <el-descriptions-item label="录制描述" :span="2">
              {{ currentRecordingDetail.recording.description || '暂无描述' }}
            </el-descriptions-item>
          </el-descriptions>
        </el-card>

        <!-- 统计信息 -->
        <el-card class="mb-4">
          <template #header>
            <span>统计信息</span>
          </template>
          <el-row :gutter="20">
            <el-col :span="6">
              <el-statistic title="总请求数" :value="currentRecordingDetail.statistics.total_requests" />
            </el-col>
            <el-col :span="6">
              <el-statistic title="平均响应时间" :value="currentRecordingDetail.statistics.avg_response_time" suffix="毫秒" />
            </el-col>
            <el-col :span="6">
              <div class="statistic-item">
                <div class="statistic-title">请求方法分布</div>
                <div class="statistic-content">
                  <el-tag v-for="(count, method) in currentRecordingDetail.statistics.methods" :key="method" class="mr-2">
                    {{ method }}: {{ count }}
                  </el-tag>
                </div>
              </div>
            </el-col>
            <el-col :span="6">
              <div class="statistic-item">
                <div class="statistic-title">状态码分布</div>
                <div class="statistic-content">
                  <el-tag v-for="(count, code) in currentRecordingDetail.statistics.status_codes" :key="code" class="mr-2">
                    {{ code }}: {{ count }}
                  </el-tag>
                </div>
              </div>
            </el-col>
          </el-row>
        </el-card>

        <!-- 请求列表 -->
        <el-card>
          <template #header>
            <span>请求列表 ({{ currentRecordingDetail.requests.length }})</span>
          </template>
          <el-table
            :data="currentRecordingDetail.requests"
            style="width: 100%"
            max-height="400"
            empty-text="暂无录制请求"
          >
            <el-table-column prop="sequence" label="序号" width="80" />
            <el-table-column prop="method" label="方法" width="80">
              <template #default="scope">
                <el-tag :type="getMethodTagType(scope.row.method)" size="small">{{ scope.row.method }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="url" label="URL" min-width="300" show-overflow-tooltip />
            <el-table-column prop="original_status_code" label="状态码" width="100">
              <template #default="scope">
                <el-tag :type="getStatusCodeTagType(scope.row.original_status_code)" size="small">
                  {{ formatScenarioStatusCode(scope.row.original_status_code) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="original_response_time" label="响应时间" width="120">
              <template #default="scope">
                {{ formatScenarioResponseTime(scope.row.original_response_time) }}
              </template>
            </el-table-column>
            <el-table-column label="操作" width="100">
              <template #default="scope">
                <el-button size="small" @click="viewRequestDetail(scope.row, 'recording')">查看</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </div>
    </el-dialog>

    <!-- 执行详情对话框 -->
    <el-dialog 
      v-model="showExecutionDetailDialog" 
      title="执行详情" 
      width="min(1200px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="true"
      class="scenario-dialog scenario-detail-dialog"
    >
      <div v-if="currentExecutionDetail">
        <!-- 执行基本信息 -->
        <el-card class="mb-4">
          <template #header>
            <span>执行信息</span>
          </template>
          <el-descriptions :column="3" border>
            <el-descriptions-item label="执行名称">{{ currentExecutionDetail.execution.name }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag :type="getExecutionStatusType(currentExecutionDetail.execution.status)">
                {{ getExecutionStatusText(currentExecutionDetail.execution.status) }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="成功率">
              {{ currentExecutionDetail.statistics.success_rate }}%
            </el-descriptions-item>
            <el-descriptions-item label="开始时间">{{ formatDateTime(currentExecutionDetail.execution.started_at) }}</el-descriptions-item>
            <el-descriptions-item label="完成时间">{{ formatDateTime(currentExecutionDetail.execution.completed_at) || '未完成' }}</el-descriptions-item>
            <el-descriptions-item label="执行时长">
              {{ getExecutionDuration(currentExecutionDetail.execution) }}
            </el-descriptions-item>
          </el-descriptions>
        </el-card>

        <!-- 执行统计 -->
        <el-card class="mb-4">
          <template #header>
            <span>执行统计</span>
          </template>
          <el-row :gutter="20">
            <el-col :span="4">
              <el-statistic title="总请求数" :value="currentExecutionDetail.statistics.total_requests" />
            </el-col>
            <el-col :span="4">
              <el-statistic title="成功请求" :value="currentExecutionDetail.statistics.success_requests" />
            </el-col>
            <el-col :span="4">
              <el-statistic title="失败请求" :value="currentExecutionDetail.statistics.failed_requests" />
            </el-col>
            <el-col :span="4">
              <el-statistic title="平均响应时间" :value="currentExecutionDetail.statistics.avg_response_time" suffix="毫秒" />
            </el-col>
            <el-col :span="4">
              <el-statistic title="最大响应时间" :value="currentExecutionDetail.statistics.max_response_time" suffix="毫秒" />
            </el-col>
            <el-col :span="4">
              <el-statistic title="最小响应时间" :value="currentExecutionDetail.statistics.min_response_time" suffix="毫秒" />
            </el-col>
          </el-row>
        </el-card>

        <!-- 请求执行结果 -->
        <el-card>
          <template #header>
            <span>请求执行结果 ({{ currentExecutionDetail.requests.length }})</span>
          </template>
          <el-table
            :data="currentExecutionDetail.requests"
            style="width: 100%"
            max-height="400"
            empty-text="暂无回放请求"
          >
            <el-table-column prop="sequence" label="序号" width="80" />
            <el-table-column prop="method" label="方法" width="80">
              <template #default="scope">
                <el-tag :type="getMethodTagType(scope.row.method)" size="small">{{ scope.row.method }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="url" label="URL" min-width="250" show-overflow-tooltip />
            <el-table-column label="原始/回放状态码" width="140">
              <template #default="scope">
                <div>
                  <el-tag :type="getStatusCodeTagType(scope.row.original.status_code)" size="small">
                    {{ formatScenarioStatusCode(scope.row.original.status_code) }}
                  </el-tag>
                  /
                  <el-tag :type="getStatusCodeTagType(scope.row.replay.status_code)" size="small">
                    {{ formatScenarioStatusCode(scope.row.replay.status_code) }}
                  </el-tag>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="响应时间对比" width="140">
              <template #default="scope">
                <div>
                  {{ formatScenarioResponseTime(scope.row.original.response_time) }}
                  /
                  {{ formatScenarioResponseTime(scope.row.replay.response_time) }}
                </div>
              </template>
            </el-table-column>
            <el-table-column label="匹配结果" width="100">
              <template #default="scope">
                <el-tag :type="scope.row.success ? 'success' : 'danger'" size="small">
                  {{ scope.row.success ? '匹配' : '不匹配' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="100">
              <template #default="scope">
                <el-button size="small" @click="viewRequestDetail(scope.row, 'execution')">查看</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </div>
    </el-dialog>

    <!-- 请求详情对话框 -->
    <el-dialog 
      v-model="showRequestDetailDialog" 
      title="请求详情" 
      width="min(1000px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="true"
      class="scenario-dialog scenario-detail-dialog"
    >
      <div v-if="currentRequestDetail">
        <el-tabs>
          <el-tab-pane label="请求信息">
            <el-descriptions :column="2" border>
              <el-descriptions-item label="请求方法">
                <el-tag :type="getMethodTagType(currentRequestDetail.method)">{{ currentRequestDetail.method }}</el-tag>
              </el-descriptions-item>
              <el-descriptions-item label="请求URL">{{ currentRequestDetail.url }}</el-descriptions-item>
            </el-descriptions>
            
            <el-divider content-position="left">请求头</el-divider>
            <el-table
              :data="getHeadersArray(currentRequestDetail.headers)"
              style="width: 100%"
              empty-text="暂无请求头"
            >
              <el-table-column prop="name" label="名称" width="200" />
              <el-table-column prop="value" label="值" />
            </el-table>
            
            <el-divider content-position="left">请求体</el-divider>
            <JsonViewer 
              :data="currentRequestDetail.body"
              title="请求体"
              :rows="6"
              :show-header="false"
            />
          </el-tab-pane>
          
          <el-tab-pane label="原始响应" v-if="currentRequestDetail.original">
            <el-descriptions :column="2" border>
              <el-descriptions-item label="状态码">
                <el-tag :type="getStatusCodeTagType(currentRequestDetail.original.status_code)">
                  {{ formatScenarioStatusCode(currentRequestDetail.original.status_code) }}
                </el-tag>
              </el-descriptions-item>
              <el-descriptions-item label="响应时间">{{ formatScenarioResponseTime(currentRequestDetail.original.response_time) }}</el-descriptions-item>
            </el-descriptions>
            
            <el-divider content-position="left">响应头</el-divider>
            <el-table
              :data="getHeadersArray(currentRequestDetail.original.headers)"
              style="width: 100%"
              empty-text="暂无原始响应头"
            >
              <el-table-column prop="name" label="名称" width="200" />
              <el-table-column prop="value" label="值" />
            </el-table>
            
            <el-divider content-position="left">响应体</el-divider>
            <JsonViewer 
              :data="currentRequestDetail.original.body || ''"
              title="原始响应体"
              :rows="8"
              :show-header="false"
            />
          </el-tab-pane>
          
          <el-tab-pane label="回放响应" v-if="currentRequestDetail.replay">
            <el-descriptions :column="2" border>
              <el-descriptions-item label="状态码">
                <el-tag :type="getStatusCodeTagType(currentRequestDetail.replay.status_code)">
                  {{ formatScenarioStatusCode(currentRequestDetail.replay.status_code) }}
                </el-tag>
              </el-descriptions-item>
              <el-descriptions-item label="响应时间">{{ formatScenarioResponseTime(currentRequestDetail.replay.response_time) }}</el-descriptions-item>
            </el-descriptions>
            
            <el-divider content-position="left">响应头</el-divider>
            <el-table
              :data="getHeadersArray(currentRequestDetail.replay.headers)"
              style="width: 100%"
              empty-text="暂无回放响应头"
            >
              <el-table-column prop="name" label="名称" width="200" />
              <el-table-column prop="value" label="值" />
            </el-table>
            
            <el-divider content-position="left">响应体</el-divider>
            <JsonViewer 
              :data="currentRequestDetail.replay.body || ''"
              title="回放响应体"
              :rows="8"
              :show-header="false"
            />
          </el-tab-pane>
          
          <el-tab-pane label="对比结果" v-if="currentRequestDetail.comparison">
            <el-alert
              :title="currentRequestDetail.comparison.is_match ? '响应匹配' : '响应不匹配'"
              :type="currentRequestDetail.comparison.is_match ? 'success' : 'warning'"
              show-icon
              class="mb-4"
            />
            
            <div v-if="currentRequestDetail.comparison.diff_details && currentRequestDetail.comparison.diff_details.length > 0">
              <h4 style="margin-bottom: 16px; font-size: 16px; font-weight: 600;">差异详情:</h4>
              
              <div v-for="(diff, index) in currentRequestDetail.comparison.diff_details" :key="index" class="diff-item">
                <div class="diff-header">
                  <span class="diff-field">{{ diff.field }}</span>
                  <div class="diff-tags">
                    <el-tag v-if="diff.similarity" size="small" type="info">
                      相似度: {{ (diff.similarity * 100).toFixed(1) }}%
                    </el-tag>
                    <el-tag v-if="diff.original_length" size="small" type="warning">
                      原始: {{ formatBytes(diff.original_length) }}
                    </el-tag>
                    <el-tag v-if="diff.replay_length" size="small" type="success">
                      回放: {{ formatBytes(diff.replay_length) }}
                    </el-tag>
                    <el-tag v-if="diff.truncated" size="small" type="danger">
                      内容已截断（仅显示前10KB）
                    </el-tag>
                  </div>
                </div>
                
                <el-row :gutter="16">
                  <el-col :span="12">
                    <div class="diff-section">
                      <div class="diff-label">原始值</div>
                      <div class="diff-content original-content">
                        <pre>{{ formatJsonValue(diff.original) }}</pre>
                      </div>
                    </div>
                  </el-col>
                  
                  <el-col :span="12">
                    <div class="diff-section">
                      <div class="diff-label">回放值</div>
                      <div class="diff-content replay-content">
                        <pre>{{ formatJsonValue(diff.replay) }}</pre>
                      </div>
                    </div>
                  </el-col>
                </el-row>
              </div>
            </div>
          </el-tab-pane>
        </el-tabs>
      </div>

      <template #footer>
        <el-button @click="showRequestDetailDialog = false">关闭</el-button>
        <el-button type="primary" @click="saveToMock">保存到 Mock</el-button>
      </template>
    </el-dialog>

    <!-- Mock 创建对话框 -->
    <el-dialog 
      v-model="showMockDialog" 
      title="保存到 Mock" 
      width="min(600px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="true"
      class="scenario-dialog"
    >
      <el-form :model="mockForm" :rules="mockRules" ref="mockFormRef" label-width="100px">
        <el-form-item label="规则名称" prop="name">
          <el-input v-model="mockForm.name" placeholder="请输入规则名称" />
        </el-form-item>
        
        <el-form-item label="请求方法" prop="method">
          <el-input v-model="mockForm.method" readonly />
        </el-form-item>
        
        <el-form-item label="URL 模式" prop="url_pattern">
          <el-input v-model="mockForm.url_pattern" placeholder="支持通配符 *" />
        </el-form-item>
        
        <el-form-item label="响应状态码" prop="response_status">
          <el-input-number
            v-model="mockForm.response_status"
            :min="100"
            :max="599"
            :step="1"
            controls-position="right"
            style="width: 160px"
          />
        </el-form-item>
        
        <el-form-item label="错误模板">
          <el-select v-model="selectedErrorTemplate" placeholder="选择错误模板（可选）" @change="applyErrorTemplate">
            <el-option label="网络超时" value="timeout" />
            <el-option label="服务器错误" value="server_error" />
            <el-option label="权限不足" value="unauthorized" />
            <el-option label="资源不存在" value="not_found" />
            <el-option label="参数错误" value="bad_request" />
            <el-option label="服务不可用" value="service_unavailable" />
          </el-select>
        </el-form-item>
        
        <el-form-item label="响应头">
          <el-input
            v-model="mockResponseHeadersText"
            type="textarea"
            :rows="4"
            placeholder="JSON 格式，如: {&quot;Content-Type&quot;: &quot;application/json&quot;}"
          />
        </el-form-item>
        
        <el-form-item label="响应体">
          <el-input
            v-model="mockForm.response_body"
            type="textarea"
            :rows="8"
            placeholder="响应内容"
          />
        </el-form-item>
        
        <el-form-item label="延迟时间（毫秒）">
          <el-input-number v-model="mockForm.delay_ms" :min="0" :max="10000" />
        </el-form-item>
        
        <el-form-item label="启用状态">
          <el-switch v-model="mockForm.is_enabled" />
        </el-form-item>
      </el-form>
      
      <template #footer>
        <el-button @click="showMockDialog = false">取消</el-button>
        <el-button type="primary" @click="saveMockRule">保存</el-button>
      </template>
    </el-dialog>

    <!-- 执行配置对话框 -->
    <el-dialog 
      v-model="showExecuteDialog" 
      title="执行回放" 
      width="min(600px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="true"
      class="scenario-dialog"
    >
      <el-form :model="executeForm" :rules="executeRules" ref="executeFormRef" label-width="100px">
        <el-form-item label="执行名称" prop="name">
          <el-input v-model="executeForm.name" placeholder="请输入执行名称" />
        </el-form-item>
        
        <el-form-item label="选择录制" prop="recordingId">
          <el-select v-model="executeForm.recordingId" placeholder="请选择要回放的录制" style="width: 100%">
            <el-option 
              v-for="recording in currentScenarioRecordings" 
              :key="recording.id" 
              :label="`${recording.name} (${recording.total_requests} 个请求)`"
              :value="recording.id"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="请求头替换">
          <el-card>
            <template #header>
              <span>临时请求头替换（会覆盖场景配置）</span>
            </template>
            <div class="header-replacements">
              <div v-for="(replacement, index) in executeForm.headerReplacements" :key="index" class="replacement-item">
                <el-input 
                  v-model="replacement.name" 
                  placeholder="请求头名称（如: X-Test-Token）" 
                  class="replacement-input replacement-input--name"
                />
                <el-input 
                  v-model="replacement.value" 
                  placeholder="替换值" 
                  class="replacement-input replacement-input--value"
                />
                <el-tooltip content="删除请求头替换" placement="top">
                  <el-button
                    class="replacement-remove"
                    size="small"
                    type="danger"
                    plain
                    circle
                    aria-label="删除请求头替换"
                    @click="removeExecuteHeaderReplacement(index)"
                  >
                    <el-icon><Delete /></el-icon>
                  </el-button>
                </el-tooltip>
              </div>
              <el-button @click="addExecuteHeaderReplacement" size="small" type="primary">
                <el-icon><Plus /></el-icon>
                添加请求头替换
              </el-button>
            </div>
          </el-card>
        </el-form-item>
      </el-form>
      
      <template #footer>
        <el-button @click="showExecuteDialog = false">取消</el-button>
        <el-button type="primary" @click="startExecution" :loading="executing">开始执行</el-button>
      </template>
    </el-dialog>

  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { onDialogOpen, onDialogClose } from '@/utils/dialogManager'
import { useWebSocketStore } from '@/stores/websocket'
import { formatDateTime as formatDateTimeUtil } from '@/utils/timeUtils'
import { mockApi } from '@/utils/mockApi'
import { useAIWorkbenchStore } from '@/stores/aiWorkbench'
import type { FormInstance, FormRules } from 'element-plus'
import JsonViewer from '@/components/JsonViewer.vue'
import {
  VideoCamera,
  Plus,
  Refresh,
  VideoCameraFilled,
  VideoPlay,
  TrendCharts,
  Search,
  MoreFilled,
  View,
  MagicStick,
  Delete,
  Document,
  CopyDocument
} from '@element-plus/icons-vue'

// 响应式数据
const searchKeyword = ref('')
const scenarios = ref([])
const scenariosLoading = ref(false)
const scenarioLoadError = ref('')
const scenarioStats = ref({})
const recordingStatuses = ref({})
const executionStatuses = ref({})

// 对话框状态
const showCreateDialog = ref(false)
const showEditDialog = ref(false)
const showDetailDialog = ref(false)
const showRecordDialog = ref(false)
const showExecuteDialog = ref(false)
const showRecordingDetailDialog = ref(false) // 录制详情对话框
const showExecutionDetailDialog = ref(false) // 执行详情对话框
const showRequestDetailDialog = ref(false) // 请求详情对话框
const showMockDialog = ref(false) // Mock 创建对话框
const aiWorkbench = useAIWorkbenchStore()

// 加载状态
const creating = ref(false)
const updating = ref(false)
const recording = ref(false)
const executing = ref(false)
const loadingRecordings = ref(false)
const loadingExecutions = ref(false)

// 当前操作的场景
const currentScenario = ref(null)
const currentScenarioDetail = ref(null)
const currentScenarioRecordings = ref([])
const scenarioRecordings = ref([])
const scenarioExecutions = ref([])
const currentRecordingDetail = ref(null) // 录制详情
const currentExecutionDetail = ref(null) // 执行详情
const currentRequestDetail = ref<RequestDetail | null>(null) // 当前查看的请求详情

// WebSocket store
const wsStore = useWebSocketStore()
const router = useRouter()

// 表单引用
const createFormRef = ref<FormInstance>()
const editFormRef = ref<FormInstance>()
const recordFormRef = ref<FormInstance>()
const executeFormRef = ref<FormInstance>()
const mockFormRef = ref<FormInstance>()

// 创建场景表单
const createForm = reactive<{
  name: string
  description: string
  headerReplacements: HeaderReplacement[]
}>({
  name: '',
  description: '',
  headerReplacements: []
})

const createRules: FormRules = {
  name: [
    { required: true, message: '请输入场景名称', trigger: 'blur' },
    { min: 2, max: 50, message: '场景名称长度在 2 到 50 个字符', trigger: 'blur' }
  ]
}

// 编辑场景表单
const editForm = reactive<{
  id: number | null
  name: string
  description: string
  headerReplacements: HeaderReplacement[]
}>({
  id: null,
  name: '',
  description: '',
  headerReplacements: []
})

const editRules: FormRules = {
  name: [
    { required: true, message: '请输入场景名称', trigger: 'blur' },
    { min: 2, max: 50, message: '场景名称长度在 2 到 50 个字符', trigger: 'blur' }
  ]
}

// 录制表单
const recordForm = reactive({
  name: '',
  description: '',
  domainFilter: '',
  methods: ['GET', 'POST'],
  urlPatterns: ''
})

const recordRules: FormRules = {
  name: [
    { required: true, message: '请输入录制名称', trigger: 'blur' }
  ]
}

// 执行表单
const executeForm = reactive<{
  name: string
  recordingId: number | null
  headerReplacements: HeaderReplacement[]
}>({
  name: '',
  recordingId: null,
  headerReplacements: []
})

const executeRules: FormRules = {
  name: [
    { required: true, message: '请输入执行名称', trigger: 'blur' }
  ],
  recordingId: [
    { required: true, message: '请选择要回放的录制', trigger: 'change' }
  ]
}

// Mock 表单
const mockForm = reactive({
  name: '',
  method: 'GET',
  url_pattern: '',
  response_status: 200,
  response_headers: {},
  response_body: '',
  delay_ms: 0,
  is_enabled: true
})

const mockRules: FormRules = {
  name: [
    { required: true, message: '请输入规则名称', trigger: 'blur' }
  ],
  method: [
    { required: true, message: '请选择请求方法', trigger: 'change' }
  ],
  url_pattern: [
    { required: true, message: '请输入 URL 模式', trigger: 'blur' }
  ],
  response_status: [
    { required: true, message: '请输入响应状态码', trigger: 'blur' }
  ]
}

const mockResponseHeadersText = ref('')
const selectedErrorTemplate = ref('')

// 计算属性
const filteredScenarios = computed(() => {
  if (!searchKeyword.value) return scenarios.value
  
  return scenarios.value.filter(scenario => 
    scenario.name.toLowerCase().includes(searchKeyword.value.toLowerCase()) ||
    (scenario.description && scenario.description.toLowerCase().includes(searchKeyword.value.toLowerCase()))
  )
})

const scenarioSummary = computed(() => {
  const list = scenarios.value as any[]
  return {
    total: list.length,
    recording: list.filter((scenario) => isRecording(scenario.id)).length,
    executing: list.filter((scenario) => isExecuting(scenario.id)).length,
    recordings: list.reduce((total, scenario) => total + getRecordingCount(scenario.id), 0)
  }
})


// 方法
const openSettings = () => {
  router.push('/settings')
}

const refreshScenarios = async () => {
  scenariosLoading.value = true
  try {
    const response = await fetch('/api/scenarios/')
    if (!response.ok) throw new Error('获取场景列表失败')
    const data = await response.json()
    scenarios.value = data
    scenarioLoadError.value = ''
    
    // 并行获取每个场景的统计信息、录制状态和执行状态
    const promises = data.map(async (scenario) => {
      await Promise.all([
        getScenarioStats(scenario.id),
        refreshRecordingStatus(scenario.id),   // 获取录制状态
        refreshExecutionStatus(scenario.id)    // 获取执行状态
      ])
    })
    
    await Promise.all(promises)
  } catch (error) {
    console.error('获取场景列表失败:', error)
    scenarioLoadError.value = '请确认应用后端已启动，或到系统设置检查后端端口与代理配置。'
    ElMessage.error('获取场景列表失败')
  } finally {
    scenariosLoading.value = false
  }
}

const getScenarioStats = async (scenarioId: number) => {
  try {
    const response = await fetch(`/api/scenarios/${scenarioId}/stats`)
    const data = await response.json()
    scenarioStats.value[scenarioId] = data
  } catch (error) {
    console.error(`获取场景 ${scenarioId} 统计信息失败:`, error)
  }
}

const createScenario = async () => {
  if (!createFormRef.value) return
  
  await createFormRef.value.validate(async (valid) => {
    if (!valid) return
    
    creating.value = true
    try {
      // 构建回放配置
      const replayConfig = {
        header_replacements: {}
      }
      
      createForm.headerReplacements.forEach(replacement => {
        if (replacement.name && replacement.value) {
          replayConfig.header_replacements[replacement.name] = replacement.value
        }
      })
      
      const response = await fetch('/api/scenarios/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          name: createForm.name,
          description: createForm.description,
          replay_config: replayConfig
        })
      })
      
      if (response.ok) {
        ElMessage.success('场景创建成功')
        showCreateDialog.value = false
        resetCreateForm()
        await refreshScenarios()
      } else {
        const error = await response.json()
        ElMessage.error(error.detail || '创建场景失败')
      }
    } catch (error) {
      console.error('创建场景失败:', error)
      ElMessage.error('创建场景失败')
    } finally {
      creating.value = false
    }
  })
}

const resetCreateForm = () => {
  createForm.name = ''
  createForm.description = ''
  createForm.headerReplacements = []
}

// 创建新场景
const createNewScenario = () => {
  resetCreateForm()
  showCreateDialog.value = true
}

// 处理创建对话框关闭
const handleCreateDialogClose = () => {
  showCreateDialog.value = false
  resetCreateForm()
}

const addHeaderReplacement = () => {
  createForm.headerReplacements.push({ name: '', value: '' })
}

const removeHeaderReplacement = (index: number) => {
  createForm.headerReplacements.splice(index, 1)
}

const addExecuteHeaderReplacement = () => {
  executeForm.headerReplacements.push({ name: '', value: '' })
}

const removeExecuteHeaderReplacement = (index: number) => {
  executeForm.headerReplacements.splice(index, 1)
}

const showRecordingDialog = async (scenario) => {
  currentScenario.value = scenario
  recordForm.name = `${scenario.name}_录制_${new Date().toLocaleString()}`
  showRecordDialog.value = true
}

const startRecording = async () => {
  if (!recordFormRef.value) return
  
  await recordFormRef.value.validate(async (valid) => {
    if (!valid) return
    
    recording.value = true
    try {
      // 构建过滤器配置
      const filters = {
        domains: recordForm.domainFilter ? recordForm.domainFilter.split(',').map(d => d.trim()) : [],
        methods: recordForm.methods,
        url_patterns: recordForm.urlPatterns ? recordForm.urlPatterns.split(',').map(p => p.trim()) : []
      }
      
      const response = await fetch(`/api/scenarios/${currentScenario.value.id}/recordings`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          name: recordForm.name,
          description: recordForm.description,
          filters: filters
        })
      })
      
      if (response.ok) {
        ElMessage.success('录制已开始')
        showRecordDialog.value = false
        resetRecordForm()
        await refreshRecordingStatus(currentScenario.value.id)
      } else {
        const error = await response.json()
        ElMessage.error(error.detail || '开始录制失败')
      }
    } catch (error) {
      console.error('开始录制失败:', error)
      ElMessage.error('开始录制失败')
    } finally {
      recording.value = false
    }
  })
}

const resetRecordForm = () => {
  recordForm.name = ''
  recordForm.description = ''
  recordForm.domainFilter = ''
  recordForm.methods = ['GET', 'POST']
  recordForm.urlPatterns = ''
}

const stopRecording = async (scenarioId: number) => {
  try {
    const response = await fetch(`/api/scenarios/${scenarioId}/recordings/stop`, {
      method: 'POST'
    })
    
    if (response.ok) {
      ElMessage.success('录制已停止')
      await refreshRecordingStatus(scenarioId)
      await getScenarioStats(scenarioId)
    } else {
      const error = await response.json()
      ElMessage.error(error.detail || '停止录制失败')
    }
  } catch (error) {
    console.error('停止录制失败:', error)
    ElMessage.error('停止录制失败')
  }
}

const showExecutionDialog = async (scenario) => {
  currentScenario.value = scenario
  executeForm.name = `${scenario.name}_执行_${new Date().toLocaleString()}`
  
  // 获取录制列表
  try {
    const response = await fetch(`/api/scenarios/${scenario.id}/recordings`)
    const recordings = await response.json()
    currentScenarioRecordings.value = recordings.filter(
      r => r.status === 'completed' && Number(r.total_requests || 0) > 0
    )

    if (currentScenarioRecordings.value.length === 0) {
      ElMessage.warning('暂无可执行录制，请先完成一次包含请求的录制')
      return
    }

    executeForm.recordingId = currentScenarioRecordings.value[0].id
  } catch (error) {
    console.error('获取录制列表失败:', error)
    ElMessage.error('获取录制列表失败')
    return
  }
  
  showExecuteDialog.value = true
}

const startExecution = async () => {
  if (!executeFormRef.value) return
  
  await executeFormRef.value.validate(async (valid) => {
    if (!valid) return
    
    executing.value = true
    try {
      // 构建请求头替换配置
      const headerReplacements = {}
      executeForm.headerReplacements.forEach(replacement => {
        if (replacement.name && replacement.value) {
          headerReplacements[replacement.name] = replacement.value
        }
      })
      
      const response = await fetch(`/api/scenarios/${currentScenario.value.id}/executions`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          name: executeForm.name,
          recording_id: executeForm.recordingId,
          header_replacements: Object.keys(headerReplacements).length > 0 ? headerReplacements : null
        })
      })
      
      if (response.ok) {
        ElMessage.success('回放执行已开始')
        showExecuteDialog.value = false
        resetExecuteForm()
        await refreshExecutionStatus(currentScenario.value.id)
      } else {
        const error = await response.json()
        ElMessage.error(error.detail || '开始执行失败')
      }
    } catch (error) {
      console.error('开始执行失败:', error)
      ElMessage.error('开始执行失败')
    } finally {
      executing.value = false
    }
  })
}

const resetExecuteForm = () => {
  executeForm.name = ''
  executeForm.recordingId = null
  executeForm.headerReplacements = []
}

const refreshRecordingStatus = async (scenarioId: number) => {
  try {
    const response = await fetch(`/api/scenarios/${scenarioId}/recording-status`)
    const data = await response.json()
    recordingStatuses.value[scenarioId] = data.data
  } catch (error) {
    console.error('获取录制状态失败:', error)
  }
}

const refreshExecutionStatus = async (scenarioId: number) => {
  try {
    const response = await fetch(`/api/scenarios/${scenarioId}/execution-status`)
    const data = await response.json()
    executionStatuses.value[scenarioId] = data.data
  } catch (error) {
    console.error('获取执行状态失败:', error)
  }
}

// 编辑场景相关方法
const showEditScenarioDialog = (scenario: any) => {
  editForm.id = scenario.id
  editForm.name = scenario.name
  editForm.description = scenario.description || ''
  
  // 填充请求头替换配置
  editForm.headerReplacements = []
  if (scenario.replay_config?.header_replacements) {
    Object.entries(scenario.replay_config.header_replacements).forEach(([name, value]) => {
      editForm.headerReplacements.push({ name, value: String(value) })
    })
  }
  
  showEditDialog.value = true
}

const updateScenario = async () => {
  if (!editFormRef.value) return
  
  await editFormRef.value.validate(async (valid) => {
    if (!valid) return
    
    updating.value = true
    try {
      // 构建回放配置
      const replayConfig = {
        header_replacements: {}
      }
      
      editForm.headerReplacements.forEach(replacement => {
        if (replacement.name && replacement.value) {
          replayConfig.header_replacements[replacement.name] = replacement.value
        }
      })
      
      const response = await fetch(`/api/scenarios/${editForm.id}`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          name: editForm.name,
          description: editForm.description,
          replay_config: replayConfig
        })
      })
      
      if (response.ok) {
        ElMessage.success('场景更新成功')
        showEditDialog.value = false
        resetEditForm()
        await refreshScenarios()
      } else {
        const error = await response.json()
        ElMessage.error(error.detail || '更新场景失败')
      }
    } catch (error) {
      console.error('更新场景失败:', error)
      ElMessage.error('更新场景失败')
    } finally {
      updating.value = false
    }
  })
}

const resetEditForm = () => {
  editForm.id = null
  editForm.name = ''
  editForm.description = ''
  editForm.headerReplacements = []
}

const addEditHeaderReplacement = () => {
  editForm.headerReplacements.push({ name: '', value: '' })
}

const removeEditHeaderReplacement = (index: number) => {
  editForm.headerReplacements.splice(index, 1)
}

// 场景详情相关方法
const viewScenarioDetails = async (scenario: any) => {
  currentScenarioDetail.value = scenario
  showDetailDialog.value = true
  
  // 加载录制列表
  await loadScenarioRecordings(scenario.id)
  
  // 加载执行历史
  await loadScenarioExecutions(scenario.id)
}

const analyzeScenarioWithAI = (scenario: any) => {
  aiWorkbench.open('scenario', { scenarioId: scenario.id, label: `场景「${scenario.name}」· 最近录制与执行记录`, source: { type: 'scenario', id: String(scenario.id) } })
}

const loadScenarioRecordings = async (scenarioId: number) => {
  loadingRecordings.value = true
  try {
    const response = await fetch(`/api/scenarios/${scenarioId}/recordings`)
    if (response.ok) {
      scenarioRecordings.value = await response.json()
    }
  } catch (error) {
    console.error('加载录制列表失败:', error)
  } finally {
    loadingRecordings.value = false
  }
}

const loadScenarioExecutions = async (scenarioId: number) => {
  loadingExecutions.value = true
  try {
    const response = await fetch(`/api/scenarios/${scenarioId}/executions`)
    if (response.ok) {
      scenarioExecutions.value = await response.json()
    }
  } catch (error) {
    console.error('加载执行历史失败:', error)
  } finally {
    loadingExecutions.value = false
  }
}

// 工具方法
const formatDateTime = (dateString: string) => {
  if (!dateString) return '-'
  // 使用统一的时间工具函数
  return formatDateTimeUtil(dateString)
}

const formatScenarioStatusCode = (statusCode?: number | null) => {
  return statusCode === undefined || statusCode === null ? '-' : String(statusCode)
}

const formatScenarioResponseTime = (responseTime?: number | null) => {
  return responseTime === undefined || responseTime === null ? '-' : `${responseTime} 毫秒`
}

const getScenarioRequestPathLabel = (url?: string | null) => {
  const trimmed = url?.trim()
  if (!trimmed) return '/'

  try {
    if (/^[a-z][a-z\d+.-]*:\/\//i.test(trimmed)) {
      return new URL(trimmed).pathname || trimmed
    }
    if (trimmed.startsWith('//')) {
      return new URL(`http:${trimmed}`).pathname || trimmed
    }
    if (trimmed.startsWith('/')) {
      return new URL(trimmed, 'http://netproxy.local').pathname || trimmed
    }
  } catch {
    // URL 不完整或格式异常时保留原始展示文本，避免保存 Mock 流程中断。
  }

  return trimmed
}

const getHeaderReplacementsArray = (headerReplacements: any) => {
  if (!headerReplacements) return []
  return Object.entries(headerReplacements).map(([name, value]) => ({ name, value }))
}

const getRecordingStatusType = (status: string) => {
  switch (status) {
    case 'recording': return 'warning'
    case 'completed': return 'success'
    case 'failed': return 'danger'
    default: return 'info'
  }
}

const getRecordingStatusText = (status: string) => {
  switch (status) {
    case 'recording': return '录制中'
    case 'completed': return '已完成'
    case 'failed': return '失败'
    default: return '未知'
  }
}

const getExecutionStatusType = (status: string) => {
  switch (status) {
    case 'running':
    case 'executing': return 'warning'
    case 'completed': return 'success'
    case 'failed': return 'danger'
    default: return 'info'
  }
}

const getExecutionStatusText = (status: string) => {
  switch (status) {
    case 'running':
    case 'executing': return '执行中'
    case 'completed': return '已完成'
    case 'failed': return '失败'
    default: return '未知'
  }
}

// 请求详情相关方法
const viewRequestDetail = (request: any, type: 'recording' | 'execution') => {
  // 转换数据结构以匹配模板期望的格式
  const transformedRequest = {
    ...request,
    // 为录制详情转换原始响应数据结构
    original: type === 'recording' ? {
      status_code: request.original_status_code,
      headers: request.original_headers || {},
      body: request.original_body,
      response_time: request.original_response_time
    } : request.original,
    // 为执行详情保持现有的嵌套结构
    replay: request.replay,
    comparison: request.comparison
  }
  
  currentRequestDetail.value = transformedRequest
  showRequestDetailDialog.value = true
}

// Mock 相关方法
const saveToMock = () => {
  if (!currentRequestDetail.value) return
  
  // 填充 Mock 表单
  const requestPath = getScenarioRequestPathLabel(currentRequestDetail.value.url)
  mockForm.name = `Mock - ${currentRequestDetail.value.method} ${requestPath}`
  mockForm.method = currentRequestDetail.value.method
  mockForm.url_pattern = currentRequestDetail.value.url
  
  // 如果有原始响应，使用原始响应数据
  if (currentRequestDetail.value.original) {
    mockForm.response_status = currentRequestDetail.value.original.status_code || 200
    mockForm.response_body = currentRequestDetail.value.original.body || ''
    mockResponseHeadersText.value = currentRequestDetail.value.original.headers 
      ? JSON.stringify(currentRequestDetail.value.original.headers, null, 2)
      : '{"Content-Type": "application/json"}'
  } else {
    mockForm.response_status = 200
    mockForm.response_body = '{"message": "模拟响应"}'
    mockResponseHeadersText.value = '{"Content-Type": "application/json"}'
  }
  
  mockForm.delay_ms = 0
  mockForm.is_enabled = true
  selectedErrorTemplate.value = ''
  
  showMockDialog.value = true
}

const applyErrorTemplate = (template: string) => {
  if (!template) return
  
  const errorTemplates = {
    timeout: {
      status: 408,
      headers: { 'Content-Type': 'application/json' },
      body: '{"error": "请求超时", "message": "请求超时，请稍后重试"}'
    },
    server_error: {
      status: 500,
      headers: { 'Content-Type': 'application/json' },
      body: '{"error": "服务器内部错误", "message": "服务器内部错误"}'
    },
    unauthorized: {
      status: 401,
      headers: { 'Content-Type': 'application/json' },
      body: '{"error": "未授权", "message": "未授权访问，请检查认证信息"}'
    },
    not_found: {
      status: 404,
      headers: { 'Content-Type': 'application/json' },
      body: '{"error": "未找到资源", "message": "请求的资源不存在"}'
    },
    bad_request: {
      status: 400,
      headers: { 'Content-Type': 'application/json' },
      body: '{"error": "请求参数错误", "message": "请求参数错误"}'
    },
    service_unavailable: {
      status: 503,
      headers: { 'Content-Type': 'application/json' },
      body: '{"error": "服务暂不可用", "message": "服务暂时不可用"}'
    }
  }
  
  const errorTemplate = errorTemplates[template]
  if (errorTemplate) {
    mockForm.response_status = errorTemplate.status
    mockForm.response_body = errorTemplate.body
    mockResponseHeadersText.value = JSON.stringify(errorTemplate.headers, null, 2)
  }
}

const parseMockHeaders = (value: string) => {
  if (!value.trim()) return {}
  const parsed = JSON.parse(value)
  if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') {
    throw new Error('响应头必须是 JSON 对象')
  }
  return parsed
}

const saveMockRule = async () => {
  try {
    await mockFormRef.value?.validate()
    
    let responseHeaders = {}
    try {
      responseHeaders = parseMockHeaders(mockResponseHeadersText.value)
    } catch (error: any) {
      ElMessage.error(`响应头格式错误：${error?.message || '请输入有效的 JSON 对象'}`)
      return
    }
    
    // 转换数据格式以匹配新的 Mock 规则模型
    const mockRuleData = {
      name: mockForm.name,
      method: mockForm.method,
      url_pattern: mockForm.url_pattern,
      mock_type: 'response',
      mock_response_status: mockForm.response_status,
      mock_response_headers: responseHeaders,
      mock_response_body: mockForm.response_body,
      delay_ms: mockForm.delay_ms,
      is_enabled: mockForm.is_enabled,
      source: "monitor"
    }
    
    await mockApi.createRule(mockRuleData)
    
    ElMessage.success('Mock 规则创建成功')
    showMockDialog.value = false
    resetMockForm()
  } catch (error) {
    console.error('Error saving mock rule:', error)
    ElMessage.error('保存失败')
  }
}

const resetMockForm = () => {
  mockForm.name = ''
  mockForm.method = 'GET'
  mockForm.url_pattern = ''
  mockForm.response_status = 200
  mockForm.response_headers = {}
  mockForm.response_body = ''
  mockForm.delay_ms = 0
  mockForm.is_enabled = true
  mockResponseHeadersText.value = ''
  selectedErrorTemplate.value = ''
}

// 格式化 JSON 值用于对比展示
const formatJsonValue = (value: any): string => {
  if (value === null || value === undefined) {
    return 'null'
  }
  
  // 如果是字符串，尝试解析为 JSON
  if (typeof value === 'string') {
    try {
      const parsed = JSON.parse(value)
      return JSON.stringify(parsed, null, 2)
    } catch (e) {
      // 如果不是有效的 JSON，直接返回字符串
      return value
    }
  }
  
  // 如果是对象或数组，格式化输出
  if (typeof value === 'object') {
    return JSON.stringify(value, null, 2)
  }
  
  // 其他类型直接转换为字符串
  return String(value)
}

// 格式化字节数
const formatBytes = (bytes: number): string => {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i]
}

// 类型定义接口
interface HeaderReplacement {
  name: string
  value: string
}

interface RequestDetail {
  id: number
  sequence: number
  method: string
  url: string
  headers: Record<string, string>
  body: string
  original_status_code?: number
  original_headers?: Record<string, string>
  original_body?: string
  original_response_time?: number
  original?: {
    status_code?: number
    headers?: Record<string, string>
    body?: string
    response_time?: number
  }
  replay?: {
    status_code?: number
    headers?: Record<string, string>
    body?: string
    response_time?: number
  }
  comparison?: {
    is_match?: boolean
    diff_details?: any[]
  }
}

const getMethodTagType = (method: string) => {
  switch (method) {
    case 'GET': return 'success'
    case 'POST': return 'primary'
    case 'PUT': return 'warning'
    case 'DELETE': return 'danger'
    default: return 'info'
  }
}

const getStatusCodeTagType = (statusCode?: number | null) => {
  if (!statusCode) return 'info'
  if (statusCode >= 200 && statusCode < 300) return 'success'
  if (statusCode >= 300 && statusCode < 400) return 'warning'
  if (statusCode >= 400) return 'danger'
  return 'info'
}

const getHeadersArray = (headers: any) => {
  if (!headers) return []
  return Object.entries(headers).map(([name, value]) => ({ name, value }))
}

const getExecutionDuration = (execution: any) => {
  if (!execution.started_at || !execution.completed_at) return '-'
  const start = new Date(execution.started_at)
  const end = new Date(execution.completed_at)
  const duration = Math.round((end.getTime() - start.getTime()) / 1000)
  return `${duration} 秒`
}

// 录制和执行详情查看
const viewRecordingDetail = async (recording: any) => {
  try {
    const response = await fetch(`/api/scenarios/recordings/${recording.id}/detail`)
    if (response.ok) {
      const detail = await response.json()
      currentRecordingDetail.value = detail
      showRecordingDetailDialog.value = true
    } else {
      ElMessage.error('获取录制详情失败')
    }
  } catch (error) {
    console.error('获取录制详情失败:', error)
    ElMessage.error('获取录制详情失败')
  }
}

const viewExecutionDetail = async (execution: any) => {
  try {
    const response = await fetch(`/api/scenarios/executions/${execution.id}/detail`)
    if (response.ok) {
      const detail = await response.json()
      currentExecutionDetail.value = detail
      showExecutionDetailDialog.value = true
    } else {
      ElMessage.error('获取执行详情失败')
    }
  } catch (error) {
    console.error('获取执行详情失败:', error)
    ElMessage.error('获取执行详情失败')
  }
}

// 删除录制和执行
const deleteRecording = async (recording: any) => {
  try {
    await ElMessageBox.confirm(
      `确定要删除录制 "${recording.name}" 吗？此操作不可恢复。`,
      '确认删除',
      {
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        type: 'warning',
      }
    )
    
    const response = await fetch(`/api/scenarios/recordings/${recording.id}`, {
      method: 'DELETE'
    })
    
    if (response.ok) {
      ElMessage.success('录制删除成功')
      await loadScenarioRecordings(currentScenarioDetail.value.id)
      await getScenarioStats(currentScenarioDetail.value.id)
    } else {
      const error = await response.json()
      ElMessage.error(error.detail || '删除录制失败')
    }
  } catch (error) {
    if (error !== 'cancel') {
      console.error('删除录制失败:', error)
      ElMessage.error('删除录制失败')
    }
  }
}

const deleteExecution = async (execution: any) => {
  try {
    await ElMessageBox.confirm(
      `确定要删除执行 "${execution.name}" 吗？此操作不可恢复。`,
      '确认删除',
      {
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        type: 'warning',
      }
    )
    
    const response = await fetch(`/api/scenarios/executions/${execution.id}`, {
      method: 'DELETE'
    })
    
    if (response.ok) {
      ElMessage.success('执行记录删除成功')
      await loadScenarioExecutions(currentScenarioDetail.value.id)
      await getScenarioStats(currentScenarioDetail.value.id)
    } else {
      const error = await response.json()
      ElMessage.error(error.detail || '删除执行记录失败')
    }
  } catch (error) {
    if (error !== 'cancel') {
      console.error('删除执行记录失败:', error)
      ElMessage.error('删除执行记录失败')
    }
  }
}

const handleScenarioAction = async (command: string, scenario: any) => {
  switch (command) {
    case 'edit':
      showEditScenarioDialog(scenario)
      break
    case 'delete':
      await deleteScenario(scenario)
      break
  }
}

const deleteScenario = async (scenario: any) => {
  try {
    await ElMessageBox.confirm(
      `确定要删除场景 "${scenario.name}" 吗？此操作不可恢复。`,
      '确认删除',
      {
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        type: 'warning',
      }
    )
    
    const response = await fetch(`/api/scenarios/${scenario.id}`, {
      method: 'DELETE'
    })
    
    if (response.ok) {
      ElMessage.success('场景删除成功')
      await refreshScenarios()
    } else {
      const error = await response.json()
      ElMessage.error(error.detail || '删除场景失败')
    }
  } catch (error) {
    if (error !== 'cancel') {
      console.error('删除场景失败:', error)
      ElMessage.error('删除场景失败')
    }
  }
}


// 状态查询方法
const isRecording = (scenarioId: number) => {
  return recordingStatuses.value[scenarioId]?.is_recording || false
}

const isExecuting = (scenarioId: number) => {
  return executionStatuses.value[scenarioId]?.is_executing || false
}

const getRecordingStatus = (scenarioId: number) => {
  return recordingStatuses.value[scenarioId]
}

const getExecutionProgress = (scenarioId: number) => {
  const status = executionStatuses.value[scenarioId]
  if (!status) return ''
  return `${status.current_index}/${status.total_requests}`
}

const getRecordingCount = (scenarioId: number) => {
  return scenarioStats.value[scenarioId]?.total_recordings || 0
}

const getExecutionCount = (scenarioId: number) => {
  return scenarioStats.value[scenarioId]?.total_executions || 0
}

const getSuccessRate = (scenarioId: number) => {
  return scenarioStats.value[scenarioId]?.success_rate || null
}

// WebSocket 消息处理
const handleWebSocketMessage = (message: any) => {
  switch (message.type) {
    case 'recording_started':
    case 'recording_completed':
      refreshRecordingStatus(message.scenario_id)
      getScenarioStats(message.scenario_id)
      break
    case 'execution_started':
    case 'execution_completed':
      refreshExecutionStatus(message.scenario_id)
      getScenarioStats(message.scenario_id)
      break
    case 'request_recorded':
      if (recordingStatuses.value[message.scenario_id]) {
        recordingStatuses.value[message.scenario_id].request_count = message.total_count
      }
      break
    case 'execution_progress':
      if (executionStatuses.value[message.scenario_id]) {
        executionStatuses.value[message.scenario_id].current_index = message.current
      }
      break
  }
}

// 定时刷新状态
let statusInterval: NodeJS.Timeout | null = null

const startStatusPolling = () => {
  statusInterval = setInterval(async () => {
    for (const scenario of scenarios.value) {
      if (isRecording(scenario.id)) {
        await refreshRecordingStatus(scenario.id)
      }
      if (isExecuting(scenario.id)) {
        await refreshExecutionStatus(scenario.id)
      }
    }
  }, 500)
}

const stopStatusPolling = () => {
  if (statusInterval) {
    clearInterval(statusInterval)
    statusInterval = null
  }
}

// 生命周期
// 监听所有弹窗状态，控制背景滚动
watch([showCreateDialog, showRecordDialog, showEditDialog, showDetailDialog, 
       showRecordingDetailDialog, showExecutionDetailDialog, showRequestDetailDialog, 
       showMockDialog, showExecuteDialog], ([create, record, edit, detail, recordingDetail, 
       executionDetail, requestDetail, mock, execute]) => {
  const hasOpenDialog = create || record || edit || detail || recordingDetail || 
                       executionDetail || requestDetail || mock || execute
  
  if (hasOpenDialog) {
    onDialogOpen()
  } else {
    onDialogClose()
  }
})

onMounted(async () => {
  await refreshScenarios()
  
  // 监听 WebSocket 消息
  if (!wsStore.connected) wsStore.connect()
  wsStore.addMessageHandler('scenario', handleWebSocketMessage)
  
  // 开始状态轮询
  startStatusPolling()
})

onUnmounted(() => {
  // 移除 WebSocket 消息处理器
  wsStore.removeMessageHandler('scenario')
  
  // 停止状态轮询
  stopStatusPolling()
  
  // 重置弹窗状态
  onDialogClose()
})
</script>

<style scoped>
.scenario-test-container {
  padding: 0;
  max-width: none;
  margin: 0;
}

/* 详情对话框特殊样式 */
.scenario-detail-dialog :deep(.el-dialog) {
  max-height: 95vh;
}

.scenario-detail-dialog :deep(.el-dialog__body) {
  max-height: calc(95vh - 140px);
}

.toolbar-left {
  display: flex;
  gap: 10px;
}

.toolbar-right {
  display: flex;
  align-items: center;
}

.scenario-list-panel {
  min-height: 360px;
}

.scenario-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 12px;
  padding: 14px;
}

.scenario-card {
  margin-bottom: 0;
  transition: all 0.18s ease;
  border-radius: 8px;
  border: 1px solid #dbe3ea;
  box-shadow: none;
  background: #ffffff;
  overflow: hidden;
}

.scenario-card :deep(.el-card__header) {
  padding: 14px 16px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}

.scenario-card :deep(.el-card__body) {
  padding: 16px;
}

.scenario-card.recording {
  border-color: #f59e0b;
  box-shadow: inset 0 0 0 1px rgba(245, 158, 11, 0.24);
}

.scenario-card.executing {
  border-color: #10b981;
  box-shadow: inset 0 0 0 1px rgba(16, 185, 129, 0.24);
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
}

.scenario-info h3 {
  margin: 0 0 4px 0;
  color: #0f172a;
  font-size: 16px;
  font-weight: 760;
}

.scenario-desc {
  margin: 0;
  color: #64748b;
  font-size: 12px;
  line-height: 1.4;
}

.scenario-status {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 14px;
}

.status-item {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  padding: 8px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #f8fafc;
  font-size: 12px;
  color: #475569;
}

.status-item .el-icon {
  margin-right: 0;
  color: #0f6b7e;
  flex-shrink: 0;
}

.recording-indicator,
.executing-indicator {
  display: flex;
  align-items: center;
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 14px;
  margin-bottom: 15px;
}

.recording-indicator {
  background: #fffbeb;
  color: #92400e;
  border: 1px solid #fde68a;
}

.executing-indicator {
  background: #ecfdf5;
  color: #047857;
  border: 1px solid #a7f3d0;
}

.recording-icon,
.executing-icon {
  margin-right: 6px;
  animation: pulse 2s infinite;
}

@keyframes pulse {
  0% { opacity: 1; }
  50% { opacity: 0.5; }
  100% { opacity: 1; }
}

.statistic-item {
  text-align: center;
}

.statistic-title {
  font-size: 14px;
  color: #909399;
  margin-bottom: 8px;
}

.statistic-content {
  font-size: 16px;
  font-weight: 600;
}

.response-time-item {
  text-align: center;
  padding: 10px;
  border: 1px solid #e4e7ed;
  border-radius: 4px;
}

.response-time-item .range {
  font-size: 12px;
  color: #909399;
}

.response-time-item .count {
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.mb-4 {
  margin-bottom: 16px;
}

.mr-2 {
  margin-right: 8px;
}

.scenario-actions-bottom {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.header-replacements {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: min(240px, 45vh);
  overflow-y: auto;
}

.replacement-item {
  display: grid;
  grid-template-columns: minmax(140px, 1fr) minmax(160px, 1.25fr) 32px;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.replacement-input {
  width: 100%;
  min-width: 0;
}

.replacement-remove {
  width: 32px;
  height: 32px;
  padding: 0;
}

/* 响应式设计 */
@media (max-width: 1200px) {
  .scenario-grid {
    grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  }
}

@media (max-width: 768px) {
  .scenario-test-container {
    padding: 0;
  }

  .scenario-grid {
    grid-template-columns: 1fr;
    padding: 10px;
  }

  .scenario-status {
    grid-template-columns: 1fr;
  }
  
  .card-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 8px;
  }
  
  .card-header .el-button {
    font-size: 12px;
    padding: 6px 8px;
  }
  
  .toolbar {
    flex-direction: column;
    gap: 15px;
  }
  
  .toolbar-left,
  .toolbar-right {
    width: 100%;
    justify-content: center;
  }
  
  .el-table {
    font-size: 12px;
  }
  
  .el-table .cell {
    padding: 4px;
  }
  
  .el-table .el-button {
    font-size: 11px;
    padding: 3px 5px;
  }
  
  .el-form-item__label {
    font-size: 12px;
  }
  
  .el-input__inner {
    font-size: 13px;
  }
}

@media (max-width: 640px) {
  .replacement-item {
    grid-template-columns: minmax(0, 1fr) 32px;
    grid-template-areas:
      "name remove"
      "value remove";
    align-items: stretch;
  }

  .replacement-input--name {
    grid-area: name;
  }

  .replacement-input--value {
    grid-area: value;
  }

  .replacement-remove {
    grid-area: remove;
    align-self: center;
  }
}

@media (max-width: 480px) {
  .scenario-test-container {
    padding: 0;
  }
  
  .card-header .el-button {
    font-size: 11px;
    padding: 4px 6px;
    width: 100%;
    margin-bottom: 4px;
  }
  
  .el-table {
    font-size: 11px;
  }
  
  .el-table .cell {
    padding: 2px;
    font-size: 10px;
  }
  
  .el-table .el-button {
    font-size: 10px;
    padding: 2px 4px;
  }
  
  .el-form-item__label {
    font-size: 11px;
  }
  
  .el-input__inner {
    font-size: 12px;
    padding: 6px 8px;
  }
  
  .el-dialog {
    width: 95% !important;
  }
  
  .el-dialog__body {
    padding: 10px;
  }
}

/* 对比结果样式 */
.diff-item {
  margin-bottom: 24px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  overflow: hidden;
}

.diff-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}

.diff-field {
  font-weight: 600;
  font-size: 14px;
  color: #1e293b;
}

.diff-tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
}

.diff-section {
  padding: 16px;
}

.diff-label {
  font-size: 12px;
  font-weight: 600;
  color: #64748b;
  margin-bottom: 8px;
  text-transform: uppercase;
  letter-spacing: 0;
}

.diff-content {
  border-radius: 6px;
  padding: 12px;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', 'Courier New', monospace;
  font-size: 13px;
  line-height: 1.6;
  overflow-x: auto;
  max-height: 400px;
  overflow-y: auto;
}

.diff-content pre {
  margin: 0;
  white-space: pre-wrap;
  word-wrap: break-word;
}

.original-content {
  background: #fef3f2;
  border: 1px solid #fecaca;
}

.original-content pre {
  color: #991b1b;
}

.replay-content {
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
}

.replay-content pre {
  color: #166534;
}

/* 滚动条样式 */
.diff-content::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

.diff-content::-webkit-scrollbar-track {
  background: #f1f1f1;
  border-radius: 3px;
}

.diff-content::-webkit-scrollbar-thumb {
  background: #cbd5e1;
  border-radius: 3px;
}

.diff-content::-webkit-scrollbar-thumb:hover {
  background: #94a3b8;
}

</style>
