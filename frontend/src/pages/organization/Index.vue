<template>
  <div class="page-container has-mobile-bar">
    <div class="page-header">
      <h2>组织架构</h2>
      <div class="header-actions">
        <el-button class="btn-modern" @click="handleCreateEmployee">
          <el-icon><User /></el-icon> 新建员工
        </el-button>
        <el-button type="primary" class="btn-modern" @click="handleCreateOrg">
          <el-icon><Plus /></el-icon> 新建组织
        </el-button>
      </div>
    </div>


    <!-- 组织选择 -->
    <el-card class="filter-card desktop-block" shadow="hover">
      <el-form :inline="true" class="filter-form">
        <el-form-item label="当前组织">
          <el-select
            v-model="currentOrgId"
            placeholder="请选择组织"
            @change="handleOrgChange"
          >
            <el-option
              v-for="org in organizations"
              :key="org.id"
              :label="org.name"
              :value="org.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item style="margin-left: -18px" v-if="currentOrg">
          <el-tag type="info" effect="light" size="small" class="org-code-tag">
            编码： {{ currentOrg.code }}
          </el-tag>
        </el-form-item>
        <!-- 企业微信绑定状态 -->
        <el-form-item v-if="currentOrg">
          <el-button
            class="btn-modern"
            @click="handleEditOrg"
            v-if="currentOrg"
          >
            <el-icon><Edit /></el-icon> 编辑组织
          </el-button>
          <el-tooltip
            content="同步通讯录功能，需要绑定企业微信，才能使用"
            :disabled="wechatBound"
          >
            <el-button
              class="btn-modern"
              :disabled="!wechatBound"
              @click="handleWechatSync"
              :loading="wechatSyncLoading"
            >
              同步通讯录
            </el-button>
          </el-tooltip>
          <template v-if="wechatBound">
            <el-tag type="success" effect="light" style="margin-right: 12px;font-size: 12px;" size="small" class="org-code-tag">
            已绑定企业微信
          </el-tag>
            <el-button class="btn-modern" @click="showWechatConfigDialog">
              查看配置
            </el-button>
            <el-tooltip
              content="解除组织与企业微信的绑定，不再接收通讯录变更通知，已同步的数据会保留"
            >
              <el-button class="btn-modern" plain @click="handleWechatUnbind">
                解绑
              </el-button>
            </el-tooltip>
          </template>
          <template v-else>
            <el-button class="btn-modern" @click="showWechatBindDialog">
              绑定企业微信
            </el-button>
          </template>
        </el-form-item>

         <el-form-item label="雇佣状态">
                <el-select v-model="empStatusFilter" placeholder="全部" clearable @change="loadDeptEmployees" style="width: 110px">
                  <el-option label="在职" :value="3" />
                  <el-option label="试用期" :value="2" />
                  <el-option label="待入职" :value="1" />
                  <el-option label="停职" :value="0" />
                  <el-option label="离职" :value="-1" />
                </el-select>
              </el-form-item>
              <el-form-item label="账号状态">
                <el-select v-model="accountStatusFilter" placeholder="全部" clearable @change="loadDeptEmployees" style="width: 110px">
                  <el-option label="已激活" :value="1" />
                  <el-option label="未激活" :value="0" />
                  <el-option label="已禁用" :value="-1" />
                </el-select>
              </el-form-item>
      </el-form>
    </el-card>

    <!-- 空状态：没有组织 -->
    <el-card v-if="!currentOrgId && organizations.length === 0" class="empty-org-card desktop-block" shadow="hover">
      <EmptyState type="data" :icon="OfficeBuilding" title="暂无组织" description="还没有创建任何组织，点击下方按钮创建第一个组织" action-text="新建组织" :action-icon="Plus" @action="handleCreateOrg" />
    </el-card>

    <!-- 主内容区：左右布局 -->
    <div v-else class="main-content-row desktop-block">
      <!-- 左侧：部门树 -->
      <el-card class="department-card" shadow="hover" :style="{ '--card-max-height': cardMaxHeight + 'px' }">
        <div class="dept-card-stack">
         
            <div class="dept-card-header dept-card-header--departments">
              <div class="dept-card-header-title-wrap">
                <h3>部门结构</h3>
              </div>
              <el-button type="primary" size="small" @click="handleCreateDept(null)">
                <el-icon><Plus /></el-icon> 添加部门
              </el-button>
            </div>

            <el-tree v-if="departmentTree.length > 0" ref="deptTreeRef" class="dept-tree-scroll" v-loading="deptLoading" :data="departmentTree" node-key="id" default-expand-all highlight-current :expand-on-click-node="false" :props="{ label: 'name', children: 'children' }" @node-click="handleDeptClick">
              <template #default="{ node, data }">
                <div class="tree-node-content">
                  <el-icon class="dept-icon"><Folder /></el-icon>
                  <span class="dept-name">{{ node.label }}</span>
                  <span class="dept-count">{{ data.employee_count || 0 }}</span>
                  <span v-if="data.primary_leader_name" class="dept-leader" :title="`负责人：${data.primary_leader_name}`">
                    {{ data.primary_leader_name }}
                  </span>
                  <span class="dept-actions">
                    <el-tooltip content="添加子部门">
                      <el-button size="small" link @click.stop="handleCreateDept(data)">
                        <el-icon><Plus /></el-icon>
                      </el-button>
                    </el-tooltip>
                    <el-tooltip content="编辑部门">
                      <el-button size="small" link @click.stop="handleEditDept(data)">
                        <el-icon><Edit /></el-icon>
                      </el-button>
                    </el-tooltip>
                    <el-tooltip content="删除部门">
                      <el-button size="small" link class="btn-delete" @click.stop="handleDeleteDept(data)">
                        <el-icon><Delete /></el-icon>
                      </el-button>
                    </el-tooltip>
                  </span>
                </div>
              </template>
            </el-tree>

            <EmptyState v-else-if="!deptLoading" type="data" :icon="Folder" title="暂无部门" description="当前组织下还没有创建任何部门" compact class="dept-tree-empty" />
        </div>
      </el-card>

      <!-- 右侧：员工列表 -->
      <el-card class="data-card employee-list-card" shadow="hover" :style="{ '--card-max-height': cardMaxHeight + 'px' }">
        <div class="list-header">
          <div class="list-header__title-row">
            <h4>
              <template v-if="selectedDept">{{ selectedDept.name }} - 员工</template>
              <template v-else-if="currentOrg">{{ currentOrg.name }} - 全部员工</template>
              <template v-else>请选择组织</template>
            </h4>
            <el-button
              v-if="selectedDept"
              type="primary"
              link
              size="small"
              class="list-header__back-all"
              @click="clearDeptSelection"
            >
              查看本组织全部员工
            </el-button>
          </div>
          <el-button type="primary" size="small" @click="handleAddEmployeeToDept" :disabled="!selectedDept">
            <el-icon><UserFilled /></el-icon> 添加员工到部门
          </el-button>
        </div>

        <div class="employee-list-main">
          <!-- 筛选条件 -->
         

          <el-table v-if="currentOrgId && deptEmployees.length>0" v-loading="employeeLoading" :data="deptEmployees" style="width: 100%" row-key="id" tooltip-effect="dark">
            <el-table-column prop="name" show-overflow-tooltip label="姓名" width="120">
              <template #default="{ row }">
                <el-avatar :size="32" class="avatar">{{ row.name?.charAt(0) }}</el-avatar>
                <span style="margin-left: 8px">{{ row.name }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="code" label="员工编码" width="120">
              <template #default="{ row }">
                {{ row.code || "未设置" }}
              </template>
            </el-table-column>
            <el-table-column prop="enterprise_wechat_user_id" label="用户Id" width="160" show-overflow-tooltip>
              <template #default="{ row }">
                {{ row.enterprise_wechat_user_id || "未设置" }}
              </template>
            </el-table-column>
            <el-table-column prop="emp_no" label="工号" width="100" />
            <el-table-column prop="position" label="职位" />
            <el-table-column prop="mobile" label="手机" width="120" align="center" />
            <el-table-column label="雇佣状态" width="120" align="left">
              <template #default="{ row }">
                <el-dropdown
                  trigger="click"
                  @command="(cmd) => handleChangeEmpStatus(row, cmd)"
                >
                  <span class="status-text-wrapper" style="cursor: pointer" :class="{ 'status-danger': (row.status ?? row.emp_status) === 0 }">
                    {{ empStatusLabel(row.status ?? row.emp_status) }}
                    <el-icon class="status-arrow"><ArrowDown /></el-icon>
                  </span>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item :command="3" :disabled="(row.status ?? row.emp_status) === 3">在职</el-dropdown-item>
                      <el-dropdown-item :command="2" :disabled="(row.status ?? row.emp_status) === 2">试用期</el-dropdown-item>
                      <el-dropdown-item :command="1" :disabled="(row.status ?? row.emp_status) === 1">待入职</el-dropdown-item>
                      <el-dropdown-item :command="0" :disabled="(row.status ?? row.emp_status) === 0" divided>停职</el-dropdown-item>
                      <el-dropdown-item :command="-1" :disabled="(row.status ?? row.emp_status) === -1">离职</el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
              </template>
            </el-table-column>
            <el-table-column label="账号" width="120" align="center" class-name="table-cell-flex-center-offset">
              <template #default="{ row }">
                <template v-if="row.user_id">
                  <el-dropdown
                    trigger="click"
                    @command="(cmd) => handleChangeAccountStatus(row, cmd)"
                  >
                    <span class="status-text-wrapper" style="cursor: pointer">
                      <span v-if="row.account_status === 1">{{
                        accountStatusLabel(row.account_status)
                      }}</span>
                      <span
                        v-else-if="row.account_status === -1"
                        class="status-danger"
                        >{{ accountStatusLabel(row.account_status) }}</span
                      >
                      <span v-else>{{
                        accountStatusLabel(row.account_status)
                      }}</span>
                      <el-icon class="status-arrow"><ArrowDown /></el-icon>
                    </span>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item :command="1" :disabled="row.account_status === 1">已激活</el-dropdown-item>
                        <el-dropdown-item :command="-1" :disabled="row.account_status === -1">已禁用</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </template>
                <span v-else>无账号</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="140" align="right" fixed="right">
              <template #default="{ row }">
                <el-button size="small" link @click="handleEditEmployee(row)">
                  <el-icon><Edit /></el-icon> 编辑
                </el-button>
                <el-button v-if="selectedDept" size="small" link class="btn-delete" @click="handleRemoveFromDept(row)">
                  <el-icon><Remove /></el-icon> 移出
                </el-button>
              </template>
            </el-table-column>
          </el-table>

          <EmptyState
            v-if="currentOrgId && !employeeLoading && deptEmployees.length === 0"
            type="data"
            :icon="Collection"
            title="暂无员工"
            :description="selectedDept ? '当前部门下暂无员工' : '当前组织下暂无员工'"
            compact
            class="employee-list-empty"
          />
        </div>

        <div class="pagination-container" v-if="currentOrgId && employeePagination.total > 0">
          <el-pagination v-model:current-page="employeePagination.page" v-model:page-size="employeePagination.pageSize" :total="employeePagination.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadDeptEmployees" @size-change="loadDeptEmployees" />
        </div>
      </el-card>
    </div>

    <MobileAdminList
      title="组织架构"
      :searchable="false"
      filterable
      :filter-active="orgFilterActive"
      :loading="mobileOrgTab === 'staff' ? employeeLoading : deptLoading"
      :empty="orgMobileEmpty"
      :infinite="mobileOrgTab === 'staff' && !!currentOrgId"
      :loading-more="orgEmployeeLoadingMore"
      :finished="orgEmployeeFinished"
      :page-actions="orgPageActions"
      @query="applyOrgMobileFilter"
      @reset="resetOrgMobileFilter"
      @load-more="loadMoreOrgEmployees"
    >
      <template v-if="currentOrg" #leading>{{ currentOrg.name }}</template>
      <template #actions>
        <el-select v-if="currentOrgId" v-model="mobileOrgTab" class="m-tab-select">
          <el-option label="部门" value="dept" />
          <el-option label="员工" value="staff" />
        </el-select>
      </template>
      <template #filter>
        <el-form label-position="top" class="m-filter-form" @submit.prevent>
          <el-form-item label="当前组织">
            <el-select v-model="currentOrgId" placeholder="请选择组织" @change="handleOrgChange">
              <el-option v-for="org in organizations" :key="org.id" :label="org.name" :value="org.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="雇佣状态">
            <el-select v-model="empStatusFilter" placeholder="全部" clearable>
              <el-option label="在职" :value="3" />
              <el-option label="试用期" :value="2" />
              <el-option label="待入职" :value="1" />
              <el-option label="停职" :value="0" />
              <el-option label="离职" :value="-1" />
            </el-select>
          </el-form-item>
          <el-form-item label="账号状态">
            <el-select v-model="accountStatusFilter" placeholder="全部" clearable>
              <el-option label="已激活" :value="1" />
              <el-option label="未激活" :value="0" />
              <el-option label="已禁用" :value="-1" />
            </el-select>
          </el-form-item>
        </el-form>
      </template>
      <template #header>
        <div v-if="currentOrgId && mobileOrgTab === 'staff'" class="m-context">
          <span>{{ selectedDept ? selectedDept.name + " - 员工" : currentOrg.name + " - 全部员工" }}</span>
          <el-button v-if="selectedDept" link type="primary" @click="clearDeptSelection">查看全部</el-button>
        </div>
      </template>
      <template v-if="mobileOrgTab === 'dept' && currentOrgId">
        <MobileRecordCard
          v-for="dept in flatDepartments"
          :key="dept.id"
          :row="dept"
          :fields="deptFields(dept)"
          :actions="deptActions(dept)"
        />
      </template>
      <template v-else-if="currentOrgId">
        <MobileRecordCard
          v-for="row in mobileDeptEmployees"
          :key="row.id"
          :row="row"
          :fields="orgEmployeeFields(row)"
          :actions="orgEmployeeActions(row)"
        >
          <template #value="{ field }">
            <el-dropdown
              v-if="field.key === 'emp_status'"
              trigger="click"
              @command="(cmd) => handleChangeEmpStatus(row, cmd)"
            >
              <span class="status-text-wrapper" :class="{ 'status-danger': (row.status ?? row.emp_status) === 0 }">
                {{ empStatusLabel(row.status ?? row.emp_status) }}
                <el-icon class="status-arrow"><ArrowDown /></el-icon>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item :command="3" :disabled="(row.status ?? row.emp_status) === 3">在职</el-dropdown-item>
                  <el-dropdown-item :command="2" :disabled="(row.status ?? row.emp_status) === 2">试用期</el-dropdown-item>
                  <el-dropdown-item :command="1" :disabled="(row.status ?? row.emp_status) === 1">待入职</el-dropdown-item>
                  <el-dropdown-item :command="0" :disabled="(row.status ?? row.emp_status) === 0" divided>停职</el-dropdown-item>
                  <el-dropdown-item :command="-1" :disabled="(row.status ?? row.emp_status) === -1">离职</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-dropdown
              v-else-if="field.key === 'account' && row.user_id"
              trigger="click"
              @command="(cmd) => handleChangeAccountStatus(row, cmd)"
            >
              <span class="status-text-wrapper" :class="{ 'status-danger': row.account_status === -1 }">
                {{ accountStatusLabel(row.account_status) }}
                <el-icon class="status-arrow"><ArrowDown /></el-icon>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item :command="1" :disabled="row.account_status === 1">已激活</el-dropdown-item>
                  <el-dropdown-item :command="-1" :disabled="row.account_status === -1">已禁用</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <span v-else :class="field.tone">{{ field.value || "—" }}</span>
          </template>
        </MobileRecordCard>
      </template>
      <template #empty>
        <EmptyState
          v-if="!currentOrgId"
          type="data"
          :icon="OfficeBuilding"
          :title="organizations.length === 0 ? '暂无组织' : '请选择组织'"
          :description="organizations.length === 0 ? '还没有创建任何组织，点击下方按钮创建第一个组织' : '打开右上角筛选，选择要查看的组织'"
          :action-text="organizations.length === 0 ? '新建组织' : ''"
          :action-icon="Plus"
          @action="handleCreateOrg"
        />
        <EmptyState
          v-else-if="mobileOrgTab === 'dept'"
          type="data"
          :icon="Folder"
          title="暂无部门"
          description="当前组织下还没有创建任何部门"
          action-text="添加部门"
          :action-icon="Plus"
          @action="handleCreateDept(null)"
        />
        <EmptyState
          v-else
          type="data"
          :icon="Collection"
          title="暂无员工"
          :description="selectedDept ? '当前部门下暂无员工' : '当前组织下暂无员工'"
          compact
        />
      </template>
    </MobileAdminList>

    <!-- 组织编辑对话框 -->
    <el-dialog v-model="orgDialogVisible" :title="orgForm.id ? '编辑组织' : '新建组织'" width="500px" align-center destroy-on-close>
      <div class="section-blocks" style="gap: 0">
        <div class="section-block">
          <div class="section-block__header">
            <div class="section-block__title">
              <el-icon><OfficeBuilding /></el-icon>
              <span>基本信息</span>
            </div>
          </div>
          <div class="section-block__content">
            <el-form :model="orgForm" :rules="orgRules" ref="orgFormRef" label-width="80px">
              <el-form-item label="名称" prop="name">
                <el-input v-model="orgForm.name" placeholder="请输入组织名称" autocomplete="off" />
              </el-form-item>
              <el-form-item label="编码" prop="code">
                <el-input v-model="orgForm.code" placeholder="请输入组织编码" autocomplete="off" />
              </el-form-item>
              <el-form-item label="备注">
                <el-input v-model="orgForm.note" type="textarea" :rows="3" placeholder="请输入备注" autocomplete="off" />
              </el-form-item>
            </el-form>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="orgDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitOrgForm" :loading="submitLoading">确定</el-button>
      </template>
    </el-dialog>

    <!-- 部门编辑对话框 -->
    <el-dialog v-model="deptDialogVisible" :title="deptForm.id ? '编辑部门' : '新建部门'" width="500px" align-center destroy-on-close>
      <div class="section-blocks" style="gap: 0">
        <div class="section-block">
          <div class="section-block__header">
            <div class="section-block__title">
              <el-icon><Folder /></el-icon>
              <span>基本信息</span>
            </div>
          </div>
          <div class="section-block__content">
            <el-form :model="deptForm" :rules="deptRules" ref="deptFormRef" label-width="80px">
              <el-form-item label="名称" prop="name">
                <el-input v-model="deptForm.name" placeholder="请输入部门名称" autocomplete="off" />
              </el-form-item>
              <el-form-item label="父部门">
                <el-tree-select v-model="deptForm.parent_id" :data="departmentTree" :props="{ label: 'name', value: 'id', children: 'children' }" placeholder="选择父部门（留空为根部门）" clearable check-strictly style="width: 100%" />
              </el-form-item>
              <el-form-item label="排序">
                <el-input-number v-model="deptForm.sort_order" :min="0" style="width: 120px" />
              </el-form-item>
              <el-form-item v-if="deptForm.id" label="负责人">
                <el-select
                  v-model="deptForm.leader_ids"
                  multiple
                  filterable
                  clearable
                  collapse-tags
                  collapse-tags-tooltip
                  placeholder="选择部门负责人"
                  style="width: 100%"
                  :loading="leaderLoading"
                  @change="handleLeaderChange"
                >
                  <el-option
                    v-for="emp in leaderCandidates"
                    :key="emp.employee_id"
                    :label="leaderCandidateLabel(emp)"
                    :value="emp.employee_id"
                  />
                </el-select>
              </el-form-item>
              <el-form-item v-if="deptForm.id && deptForm.leader_ids.length > 1" label="主负责人">
                <el-select v-model="deptForm.primary_leader_id" clearable placeholder="默认取第一位负责人" style="width: 100%">
                  <el-option
                    v-for="employeeId in deptForm.leader_ids"
                    :key="employeeId"
                    :label="leaderName(employeeId)"
                    :value="employeeId"
                  />
                </el-select>
              </el-form-item>
            </el-form>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="deptDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitDeptForm" :loading="submitLoading" :disabled="leaderLoading">确定</el-button>
      </template>
    </el-dialog>

    <!-- 员工编辑抽屉 -->
    <el-drawer v-model="employeeDialogVisible" :title="employeeForm.id ? '编辑员工' : '新建员工'" size="820px" destroy-on-close>
      <div v-loading="editDetailLoading" class="section-blocks" style="gap: 0">
        <div class="section-block" style="margin-bottom: 16px">
          <div class="section-block__header">
            <div class="section-block__title">
              <el-icon><User /></el-icon>
              <span>基本信息</span>
            </div>
          </div>
          <div class="section-block__content">
            <el-form :model="employeeForm" :rules="employeeRules" ref="employeeFormRef" label-width="80px">
              <el-row :gutter="20">
                <el-col :span="12">
                  <el-form-item label="姓名" prop="name">
                    <el-input v-model="employeeForm.name" placeholder="请输入姓名" autocomplete="off" />
                  </el-form-item>
                </el-col>
                <el-col :span="12">
                  <el-form-item label="员工编号">
                    <el-input v-model="employeeForm.code" placeholder="请输入员工编号" />
                  </el-form-item>
                </el-col>
              </el-row>
              <el-row :gutter="20">
                <el-col :span="12">
                  <el-form-item label="手机号">
                    <el-input v-model="employeeForm.mobile" placeholder="请输入手机号" />
                  </el-form-item>
                </el-col>
                <el-col :span="12">
                  <el-form-item label="邮箱">
                    <el-input v-model="employeeForm.email" placeholder="请输入邮箱" autocomplete="off" />
                  </el-form-item>
                </el-col>
                <el-col :span="12">
                  <el-form-item label="性别">
                    <el-radio-group v-model="employeeForm.gender">
                      <el-radio :value="1">男</el-radio>
                      <el-radio :value="2">女</el-radio>
                      <el-radio :value="0">未知</el-radio>
                    </el-radio-group>
                  </el-form-item>
                </el-col>
              </el-row>
            </el-form>
          </div>
        </div>

        <template v-if="!employeeForm.id">
          <div class="section-block" style="margin-bottom: 16px">
            <div class="section-block__header">
              <div class="section-block__title">
                <el-icon><OfficeBuilding /></el-icon>
                <span>加入组织（可选）</span>
              </div>
            </div>
            <div class="section-block__content">
              <el-form :model="employeeForm" label-width="80px">
                <el-row :gutter="20">
                  <el-col :span="12">
                    <el-form-item label="组织">
                      <el-input :model-value="currentOrg?.name || '-'" disabled />
                    </el-form-item>
                  </el-col>
                  <el-col :span="12">
                    <el-form-item label="工号">
                      <el-input v-model="employeeForm.emp_no" placeholder="请输入工号" autocomplete="off" />
                    </el-form-item>
                  </el-col>
                </el-row>
                <el-row :gutter="20">
                  <el-col :span="12">
                    <el-form-item label="职位">
                      <el-input v-model="employeeForm.position" placeholder="请输入职位" autocomplete="off" />
                    </el-form-item>
                  </el-col>
                  <el-col :span="12">
                    <el-form-item label="部门">
                      <el-tree-select v-model="employeeForm.dept_id" :data="departmentTree" :props="{ label: 'name', value: 'id', children: 'children' }" placeholder="选择部门" clearable check-strictly style="width: 100%" />
                    </el-form-item>
                  </el-col>
                </el-row>
              </el-form>
            </div>
          </div>

          <div class="section-block">
            <div class="section-block__header">
              <div class="section-block__title">
                <el-icon><Key /></el-icon>
                <span>用户账号</span>
              </div>
            </div>
            <div class="section-block__content">
              <el-form :model="employeeForm" label-width="80px">
                <el-form-item>
                  <el-checkbox v-model="employeeForm.create_account">同时创建用户账号</el-checkbox>
                  <el-text type="info" size="small" style="margin-left: 8px">创建后将自动分配「内部员工」角色</el-text>
                </el-form-item>
              </el-form>
            </div>
          </div>
        </template>

        <template v-else>
          <div class="section-block" style="margin-bottom: 16px">
            <div class="section-block__header">
              <div class="section-block__title">
                <el-icon><User /></el-icon>
                <span>雇佣状态</span>
              </div>
            </div>
            <div class="section-block__content">
              <div class="emp-status-selector">
                <div class="current-status">
                  <span class="status-label">当前状态</span>
                  <span class="status-value" :class="{ 'status-danger': currentEmployee?.emp_status === 0 }">
                    {{ empStatusLabel(currentEmployee?.emp_status) }}
                  </span>
                </div>
                <div class="status-options">
                  <el-button v-for="option in empStatusOptions" :key="option.value" size="small"
                    :type="currentEmployee?.emp_status === option.value ? (option.value === 0 ? 'danger' : 'primary') : 'default'"
                    :disabled="currentEmployee?.emp_status === option.value"
                    @click="handleChangeEmpStatus(currentEmployee || {}, option.value)">
                    {{ option.label }}
                  </el-button>
                </div>
                <p class="status-hint">基于当前组织直接调整该员工在本组织内的雇佣状态。</p>
              </div>
            </div>
          </div>

          <div class="section-block">
            <div class="section-block__content edit-manage-tabs">
              <el-tabs v-model="editManageTab" stretch>
                <el-tab-pane name="account">
                  <template #label>
                    <span class="edit-manage-tabs__label">
                      <el-icon><Key /></el-icon>
                      <span>用户账号</span>
                    </span>
                  </template>
                  <template v-if="currentEmployee?.user_id">
                    <div class="inline-summary">
                      <el-tag :type="accountStatusType(currentEmployee.account_status)">
                        {{ accountStatusLabel(currentEmployee.account_status) }}
                      </el-tag>
                      <el-button size="small" :type="currentEmployee.account_status === 1 ? 'success' : 'default'"
                        :plain="currentEmployee.account_status !== 1" :disabled="currentEmployee.account_status === 1"
                        @click="handleChangeAccountStatus(currentEmployee, 1)">激活</el-button>
                      <el-button size="small" :type="currentEmployee.account_status === -1 ? 'danger' : 'default'"
                        :plain="currentEmployee.account_status !== -1" :disabled="currentEmployee.account_status === -1"
                        @click="handleChangeAccountStatus(currentEmployee, -1)">禁用</el-button>
                      <el-text type="info">已在弹窗内支持直接切换账号状态。</el-text>
                    </div>
                  </template>
                  <template v-else>
                    <div class="inline-summary">
                      <el-button type="primary" @click="handleCreateAccount(currentEmployee || employeeForm)"
                        :disabled="!canCreateAccountInDialog">创建账号</el-button>
                      <el-text type="info">{{
                        canCreateAccountInDialog
                          ? "创建后将自动分配「内部员工」角色。"
                          : "当前员工未处于可创建账号的在职状态。"
                      }}</el-text>
                    </div>
                  </template>
                </el-tab-pane>

                <el-tab-pane name="org">
                  <template #label>
                    <span class="edit-manage-tabs__label">
                      <el-icon><OfficeBuilding /></el-icon>
                      <span>组织管理</span>
                    </span>
                  </template>
                  <div class="section-block__table">
                    <el-table
                      :data="currentEmployee?.organizations || []"
                      size="small"
                      max-height="260"
                    >
                      <el-table-column prop="org_name" label="组织" min-width="140" />
                      <el-table-column prop="emp_no" label="工号" width="120" />
                      <el-table-column prop="position" label="职位" width="120" />
                      <el-table-column label="主组织" width="120" align="center">
                        <template #default="{ row }">
                          <el-tag v-if="row.is_primary" type="success" size="small">是</el-tag>
                          <span v-else class="text-gray">—</span>
                        </template>
                      </el-table-column>
                    </el-table>
                    <div v-if="!currentEmployee?.organizations?.length" class="section-block__empty">
                      <el-empty description="暂未加入任何组织" :image-size="60" />
                    </div>
                  </div>
                </el-tab-pane>

                <el-tab-pane name="dept">
                  <template #label>
                    <span class="edit-manage-tabs__label">
                      <el-icon><Folder /></el-icon>
                      <span>部门管理</span>
                    </span>
                  </template>
                  <div class="section-block__table">
                    <el-table :data="currentEmployee?.departments || []" size="small" max-height="260">
                      <el-table-column prop="dept_name" label="部门" min-width="180" />
                      <el-table-column label="主部门" width="120" align="center">
                        <template #default="{ row }">
                          <el-tag v-if="row.is_primary" type="success" size="small">是</el-tag>
                          <span v-else class="text-gray">—</span>
                        </template>
                      </el-table-column>
                    </el-table>
                    <div v-if="!currentEmployee?.departments?.length" class="section-block__empty">
                      <el-empty description="暂未加入任何部门" :image-size="60" />
                    </div>
                  </div>
                </el-tab-pane>
              </el-tabs>
            </div>
          </div>
        </template>
      </div>
      <template #footer>
        <el-button @click="employeeDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitEmployeeForm" :loading="submitLoading">确定</el-button>
      </template>
    </el-drawer>

    <el-dialog v-model="accountResultVisible" title="用户账号已创建" width="480px" align-center :close-on-click-modal="false">
      <el-alert :title="'账号已创建，默认密码 ' + accountResult.raw_password + '，首次登录时需强制修改密码'" type="success" :closable="false" show-icon style="margin-bottom: 16px" />
      <el-descriptions :column="1" border>
        <el-descriptions-item label="员工姓名">{{ accountResult.employee_name }}</el-descriptions-item>
        <el-descriptions-item label="用户名"><code>{{ accountResult.username }}</code></el-descriptions-item>
        <el-descriptions-item label="默认密码"><code>{{ accountResult.raw_password }}</code><el-tag size="small" style="margin-left: 8px">首次登录需修改</el-tag></el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button type="primary" @click="accountResultVisible = false">知道了</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="syncResultVisible"
      :title="syncResult.hasErrors ? '同步完成，但有失败' : '同步完成'"
      width="680px"
      align-center
      :close-on-click-modal="false"
    >
      <el-alert
        :title="syncResult.message"
        :type="syncResult.hasErrors ? 'warning' : 'success'"
        :closable="false"
        show-icon
        class="sync-result-alert"
      />
      <el-descriptions :column="2" border class="sync-result-stats">
        <el-descriptions-item label="新建">{{ syncResult.createdCount }}</el-descriptions-item>
        <el-descriptions-item label="更新">{{ syncResult.updatedCount }}</el-descriptions-item>
        <el-descriptions-item label="删除">{{ syncResult.deletedCount }}</el-descriptions-item>
        <el-descriptions-item label="耗时">{{ syncResult.durationText }}</el-descriptions-item>
      </el-descriptions>
      <div v-if="syncResult.errors.length" class="sync-error-list">
        <div class="sync-error-list__title">错误详情（可复制给开发人员定位）</div>
        <div
          v-for="(error, index) in syncResult.errors"
          :key="index"
          class="sync-error-item"
        >{{ error }}</div>
      </div>
      <template #footer>
        <el-button v-if="syncResult.errors.length" @click="copySyncErrors">复制错误信息</el-button>
        <el-button type="primary" @click="syncResultVisible = false">知道了</el-button>
      </template>
    </el-dialog>

    <!-- 添加员工到部门抽屉 -->
    <el-drawer v-model="addToDeptDialogVisible" title="添加员工到部门" size="800px" destroy-on-close>
      <div class="section-blocks" style="gap: 0">
        <!-- 部门信息 -->
        <div class="section-block" style="margin-bottom: 16px">
          <div class="section-block__content" style="padding: 12px 16px">
            <div class="dept-tips">
              <el-icon style="color: var(--el-color-info); font-size: var(--el-font-size-md);"><Info-Filled /></el-icon>
              <div class="dept-tips__content">
                <div class="dept-tips__title">将员工添加到「{{ selectedDept?.name }}」部门</div>
                <div class="dept-tips__desc">搜索系统中的员工，如果员工尚未加入当前组织，将自动添加</div>
              </div>
            </div>
          </div>
        </div>

        <!-- 搜索员工 -->
        <div class="section-block" style="margin-bottom: 16px">
          <div class="section-block__header">
            <div class="section-block__title">
              <el-icon><Search /></el-icon>
              <span>搜索员工</span>
            </div>
            <div class="section-block__actions">
              <el-button type="primary" size="small" @click="handleCreateAndAddEmployee">
                <el-icon><Plus /></el-icon> 新建并添加
              </el-button>
            </div>
          </div>
          <div class="section-block__content">
            <el-form :inline="true" class="section-block__add-form">
              <el-form-item label="关键词">
                <el-input v-model="searchKeyword" placeholder="输入姓名或手机号" clearable autocomplete="off" @keyup.enter="searchEmployees" style="width: 200px" />
              </el-form-item>
              <el-form-item>
                <el-button type="primary" @click="searchEmployees">
                  <el-icon><Search /></el-icon> 搜索
                </el-button>
              </el-form-item>
            </el-form>
          </div>
        </div>

        <!-- 搜索结果 -->
        <div class="section-block">
          <div class="section-block__header">
            <div class="section-block__title">
              <el-icon><User /></el-icon>
              <span>搜索结果</span>
            </div>
          </div>
          <div class="section-block__table">
            <el-table v-loading="searchLoading" :data="searchResults" size="small">
              <el-table-column prop="name" label="姓名" width="110" />
              <el-table-column prop="mobile" label="手机" width="130" align="center" />
              <el-table-column prop="email" label="邮箱" min-width="140" show-overflow-tooltip />
              <el-table-column label="当前部门" min-width="100" show-overflow-tooltip>
                <template #default="{ row }">
                  <span>{{ row.primary_dept_name || "未分配" }}</span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="130" align="right">
                <template #default="{ row }">
                  <el-button v-if="!isAlreadyInDept(row)" type="primary" size="small" @click="handleAddExistingToDept(row)">添加</el-button>
                  <el-tag v-else type="info" size="small">已在部门</el-tag>
                </template>
              </el-table-column>
            </el-table>
            <div v-if="!searchLoading && searchResults.length === 0" class="section-block__empty">
              <el-empty description="暂无员工数据" :image-size="60" />
            </div>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="addToDeptDialogVisible = false">关闭</el-button>
      </template>
    </el-drawer>

    <!-- 企业微信绑定抽屉 -->
    <el-drawer v-model="wechatBindDialogVisible" :title="wechatBindMode === 'bind' ? '绑定企业微信' : '企业微信配置'" size="560px" destroy-on-close>
      <div class="section-blocks" style="gap: 0">
        <!-- 提示信息 -->
        <div v-if="wechatBindMode === 'bind'" class="section-block" style="margin-bottom: 16px">
          <div class="section-block__content" style="padding: 12px 16px">
            <div class="wechat-tips">
              <el-icon style="color: var(--el-color-info); font-size: var(--el-font-size-md);"><Info-Filled /></el-icon>
              <div class="wechat-tips__content">
                <div class="wechat-tips__title">请在企业微信管理后台获取以下配置信息</div>
                <div class="wechat-tips__desc">进入「管理工具 → 通讯录同步」获取 Secret；设置「接收事件服务器」获取 Token 和 EncodingAESKey</div>
              </div>
            </div>
          </div>
        </div>

        <el-form :model="wechatForm" :rules="wechatRules" ref="wechatFormRef" label-width="160px" :disabled="wechatBindMode === 'view'">
          <!-- 基础配置 -->
          <div class="section-block" style="margin-bottom: 16px">
            <div class="section-block__header">
              <div class="section-block__title">
                <el-icon><Connection /></el-icon>
                <span>基础配置</span>
              </div>
            </div>
            <div class="section-block__content">
              <el-form-item label="企业 ID (corp_id)" prop="corp_id">
                <el-input v-model="wechatForm.corp_id" placeholder="如 wwxxxxxxxxxxxxxxxxxx" autocomplete="off" />
              </el-form-item>
              <el-form-item label="通讯录 Secret" prop="corp_secret">
                <el-input v-model="wechatForm.corp_secret" placeholder="通讯录同步专用 Secret" show-password autocomplete="off" />
              </el-form-item>
            </div>
          </div>

          <!-- 扫码登录配置 -->
          <div class="section-block" style="margin-bottom: 16px">
            <div class="section-block__header">
              <div class="section-block__title">
                <el-icon><Key /></el-icon>
                <span>扫码登录配置（可选）</span>
              </div>
            </div>
            <div class="section-block__content">
              <el-form-item label="自建应用 AgentID">
                <el-input v-model="wechatForm.login_agent_id" placeholder="应用管理 → 自建应用 → AgentID" autocomplete="off" />
              </el-form-item>
              <el-form-item label="自建应用 Secret">
                <el-input v-model="wechatForm.login_secret" placeholder="自建应用的 Secret" show-password autocomplete="off" />
              </el-form-item>
            </div>
          </div>

          <!-- 回调配置 -->
          <div class="section-block">
            <div class="section-block__header">
              <div class="section-block__title">
                <el-icon><Link /></el-icon>
                <span>回调配置（可选）</span>
              </div>
            </div>
            <div class="section-block__content">
              <el-form-item label="回调 Token">
                <el-input
                  v-model="wechatForm.callback_token"
                  placeholder="事件服务器 Token"
                  autocomplete="off"
                />
              </el-form-item>
              <el-form-item label="EncodingAESKey">
                <el-input
                  v-model="wechatForm.callback_aes_key"
                  placeholder="事件服务器 EncodingAESKey"
                  autocomplete="off"
                />
              </el-form-item>
              <el-form-item v-if="wechatBindMode !== 'view'" label="回调 URL">
                <el-input :model-value="wechatWebhookUrl" readonly disabled>
                  <template #append>
                    <el-button @click="copyWebhookUrl">复制</el-button>
                  </template>
                </el-input>
                <div
                  style="
                    font-size: var(--el-font-size-xs);
                    color: var(--el-text-color-secondary);
                    margin-top: 4px;
                  "
                >
                  将此 URL 填入企业微信「接收事件服务器」的 URL 字段
                </div>
              </el-form-item>
            </div>
          </div>
        </el-form>
      </div>
      <template #footer>
        <el-button @click="wechatBindDialogVisible = false">{{ wechatBindMode === "view" ? "关闭" : "取消" }}</el-button>
        <el-button v-if="wechatBindMode === 'bind'" type="primary" @click="submitWechatBind" :loading="wechatSubmitLoading">验证并绑定</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted, nextTick } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import {
  Plus,
  Edit,
  Delete,
  Folder,
  User,
  UserFilled,
  ArrowDown,
  Search,
  OfficeBuilding,
  Connection,
  Key,
  Link,
  InfoFilled,
  Remove,
  Collection,
  Refresh,
  View,
} from "@element-plus/icons-vue";
import EmptyState from "@/components/EmptyState.vue";
import MobileAdminList from "@/components/mobile/MobileAdminList.vue";
import MobileRecordCard from "@/components/mobile/MobileRecordCard.vue";
import { useMobileInfinite } from "@/composables/useMobileInfinite";
import {
  organizationApi,
  departmentApi,
  employeeApi,
  wechatWorkApi,
} from "@/api";

// 组织列表
const organizations = ref([]);
const currentOrgId = ref(null);
const currentOrg = computed(() =>
  organizations.value.find((o) => o.id === currentOrgId.value),
);

// 部门树
const departmentTree = ref([]);
const deptLoading = ref(false);
const selectedDept = ref(null);
const deptTreeRef = ref(null);

// 部门员工
const deptEmployees = ref([]);
const employeeLoading = ref(false);
const employeePagination = reactive({ page: 1, pageSize: 10, total: 0 });

// 对话框
const orgDialogVisible = ref(false);
const deptDialogVisible = ref(false);
const employeeDialogVisible = ref(false);
const addToDeptDialogVisible = ref(false);
const submitLoading = ref(false);
const editDetailLoading = ref(false);
const editManageTab = ref("account");
const currentEmployee = ref(null);

// 表单
const orgFormRef = ref(null);
const orgForm = reactive({ id: null, name: "", code: "", note: "" });
const orgRules = {
  name: [{ required: true, message: "请输入组织名称", trigger: "blur" }],
  code: [{ required: true, message: "请输入组织编码", trigger: "blur" }],
};

const deptFormRef = ref(null);
const deptForm = reactive({
  id: null,
  name: "",
  parent_id: null,
  sort_order: 0,
  leader_ids: [],
  primary_leader_id: null,
});
const deptRules = {
  name: [{ required: true, message: "请输入部门名称", trigger: "blur" }],
};
const leaderCandidates = ref([]);
const leaderLoading = ref(false);
const leaderLoaded = ref(false);

const employeeFormRef = ref(null);
const employeeForm = reactive({
  id: null,
  name: "",
  code: "",
  mobile: "",
  email: "",
  gender: 0,
  emp_no: "",
  position: "",
  dept_id: null,
  create_account: false,
});
const employeeRules = {
  name: [{ required: true, message: "请输入姓名", trigger: "blur" }],
};

const accountResultVisible = ref(false);
const accountResult = reactive({
  employee_name: "",
  username: "",
  raw_password: "",
});

// 筛选条件
const empStatusFilter = ref(null);
const accountStatusFilter = ref(null);

// 搜索
const searchKeyword = ref("");
const searchResults = ref([]);
const searchLoading = ref(false);

// 企业微信绑定
const wechatBound = ref(false);
const wechatConfig = ref({});
const wechatBindDialogVisible = ref(false);
const wechatBindMode = ref("bind"); // 'bind' | 'view'
const wechatSubmitLoading = ref(false);
const wechatSyncLoading = ref(false);
const syncResultVisible = ref(false);
const syncResult = reactive({
  message: "",
  hasErrors: false,
  createdCount: 0,
  updatedCount: 0,
  deletedCount: 0,
  durationText: "0.0s",
  errors: [],
});
const wechatFormRef = ref(null);
const wechatForm = reactive({
  corp_id: "",
  corp_secret: "",
  login_agent_id: "",
  login_secret: "",
  callback_token: "",
  callback_aes_key: "",
});
const wechatRules = {
  corp_id: [{ required: true, message: "请输入企业 ID", trigger: "blur" }],
  corp_secret: [
    { required: true, message: "请输入通讯录 Secret", trigger: "blur" },
  ],
};
const wechatWebhookUrl = computed(() => {
  const baseUrl = window.location.origin;
  return currentOrgId.value
    ? `${baseUrl}/api/v1/wechat-work/webhook/${currentOrgId.value}`
    : "";
});

const getPrimaryOrgRel = (employee = {}) => {
  const orgs = employee.organizations || [];
  return (
    orgs.find((org) => org.org_id === currentOrgId.value) ||
    orgs.find((org) => org.is_primary) ||
    orgs[0] ||
    null
  );
};

const mergeEmployeeDetail = (detail = {}, fallback = {}) => {
  const merged = {
    ...fallback,
    ...detail,
  };
  const primaryOrg = getPrimaryOrgRel(merged);

  return {
    ...merged,
    user_id: detail.user_id ?? fallback.user_id ?? null,
    account_status: detail.account_status ?? fallback.account_status ?? null,
    primary_org_id:
      detail.primary_org_id ??
      fallback.primary_org_id ??
      primaryOrg?.org_id ??
      currentOrgId.value ??
      null,
    emp_status:
      detail.emp_status ??
      primaryOrg?.status ??
      fallback.emp_status ??
      fallback.status ??
      null,
  };
};

const canCreateAccountInDialog = computed(() => {
  if (
    !employeeForm.id ||
    !currentEmployee.value ||
    currentEmployee.value.user_id
  )
    return false;
  const orgStatuses = (currentEmployee.value.organizations || [])
    .map((org) => Number(org.status))
    .filter((status) => !Number.isNaN(status));
  if (orgStatuses.length) return orgStatuses.some((status) => status > 0);
  return Number(currentEmployee.value.emp_status) > 0;
});

const refreshCurrentEmployee = async (employeeId, fallback = {}) => {
  if (!employeeId) return null;
  const res = await employeeApi.get(employeeId);
  currentEmployee.value = mergeEmployeeDetail(res.data, fallback);
  return currentEmployee.value;
};

// 加载企微绑定状态
const loadWechatConfig = async () => {
  if (!currentOrgId.value) {
    wechatBound.value = false;
    return;
  }
  try {
    const res = await wechatWorkApi.getConfig(currentOrgId.value);
    wechatConfig.value = res.data || {};
    wechatBound.value = res.data?.is_bound || false;
  } catch {
    wechatBound.value = false;
  }
};

// 显示绑定对话框
const showWechatBindDialog = () => {
  wechatBindMode.value = "bind";
  Object.assign(wechatForm, {
    corp_id: "",
    corp_secret: "",
    login_agent_id: "",
    login_secret: "",
    callback_token: "",
    callback_aes_key: "",
  });
  wechatBindDialogVisible.value = true;
};

// 显示查看配置对话框
const showWechatConfigDialog = async () => {
  await loadWechatConfig();
  wechatBindMode.value = "view";
  Object.assign(wechatForm, {
    corp_id: wechatConfig.value.corp_id || "",
    corp_secret: wechatConfig.value.corp_secret || "",
    login_agent_id: wechatConfig.value.login_agent_id || "",
    login_secret: wechatConfig.value.login_secret || "",
    callback_token: wechatConfig.value.callback_token || "",
    callback_aes_key: wechatConfig.value.callback_aes_key || "",
  });
  wechatBindDialogVisible.value = true;
};

// 提交绑定
const submitWechatBind = async () => {
  if (!wechatFormRef.value) {
    ElMessage.warning("表单尚未加载完成，请稍后重试");
    return;
  }

  // 先进行表单校验，校验失败直接返回，不进入后续逻辑
  const isValid = await wechatFormRef.value.validate().catch(() => false);
  if (!isValid) return;

  wechatSubmitLoading.value = true;
  try {
    await wechatWorkApi.bind({
      org_id: currentOrgId.value,
      ...wechatForm,
    });
    ElMessage.success("企业微信绑定成功");
    wechatBindDialogVisible.value = false;
    await loadWechatConfig();
  } catch (e) {
    ElMessage.error(e.message || "绑定失败");
  } finally {
    wechatSubmitLoading.value = false;
  }
};

// 解绑
const handleWechatUnbind = async () => {
  try {
    await ElMessageBox.confirm(
      "解绑后将无法接收企业微信通讯录变更通知，已同步的数据会保留。确认解绑？",
      "解绑企业微信",
      { type: "warning" },
    );
    await wechatWorkApi.unbind({ org_id: currentOrgId.value });
    ElMessage.success("已解绑企业微信");
    await loadWechatConfig();
  } catch (e) {
    if (e !== "cancel") {
      ElMessage.error(e.message || "解绑失败");
    }
  }
};

// 同步通讯录
const handleWechatSync = async () => {
  try {
    await ElMessageBox.confirm(
      "将从企业微信拉取完整通讯录并同步到本地，可能需要一些时间。确认同步？",
      "同步通讯录",
      { type: "info" },
    );
    wechatSyncLoading.value = true;
    const res = await wechatWorkApi.manualSync({ org_id: currentOrgId.value });
    showSyncResultFromResponse(res);
    loadDeptTree();
    loadDeptEmployees();
  } catch (e) {
    if (e !== "cancel") {
      showSyncFailure(e.message || "同步失败");
    }
  } finally {
    wechatSyncLoading.value = false;
  }
};

const collectSyncErrors = (res = {}) => {
  const details = Array.isArray(res.msg_details) ? res.msg_details : [];
  const dataErrors = Array.isArray(res.data?.errors) ? res.data.errors : [];
  const errors = [];
  for (const item of [...details, ...dataErrors]) {
    if (item && !errors.includes(item)) {
      errors.push(item);
    }
  }
  return errors;
};

const showSyncResultFromResponse = (res = {}) => {
  const result = res.data || {};
  const errors = collectSyncErrors(res);
  const createdCount = result.created_count || 0;
  const updatedCount = result.updated_count || 0;
  const deletedCount = result.deleted_count || 0;
  const durationText = `${(result.duration_seconds || 0).toFixed(1)}s`;
  const summary = `新建 ${createdCount}，更新 ${updatedCount}，删除 ${deletedCount}，耗时 ${durationText}`;

  Object.assign(syncResult, {
    message: errors.length
      ? (res.message || "同步完成，但有失败")
      : (res.message || "同步完成"),
    hasErrors: errors.length > 0,
    createdCount,
    updatedCount,
    deletedCount,
    durationText,
    errors,
  });

  if (errors.length) {
    syncResultVisible.value = true;
  } else {
    ElMessage.success(`同步完成：${summary}`);
  }
};

const showSyncFailure = (message) => {
  Object.assign(syncResult, {
    message,
    hasErrors: true,
    createdCount: 0,
    updatedCount: 0,
    deletedCount: 0,
    durationText: "-",
    errors: [message],
  });
  syncResultVisible.value = true;
};

const copySyncErrors = async () => {
  try {
    await navigator.clipboard.writeText(syncResult.errors.join("\n\n"));
    ElMessage.success("已复制错误信息");
  } catch {
    ElMessage.warning("复制失败，请手动复制");
  }
};

// 复制回调 URL
const copyWebhookUrl = async () => {
  try {
    await navigator.clipboard.writeText(wechatWebhookUrl.value);
    ElMessage.success("已复制到剪贴板");
  } catch {
    ElMessage.warning("复制失败，请手动复制");
  }
};

// 加载组织列表
const loadOrganizations = async () => {
  try {
    const res = await organizationApi.list();
    // 组织列表接口返回分页格式 { rows, total_records, page, page_size }
    organizations.value = res.data?.rows || [];
    if (organizations.value.length > 0 && !currentOrgId.value) {
      currentOrgId.value = organizations.value[0].id;
      loadDeptTree();
      loadWechatConfig();
      loadDeptEmployees();
    }
  } catch (e) {
    ElMessage.error("加载组织列表失败");
  }
};

// 加载部门树
const loadDeptTree = async () => {
  if (!currentOrgId.value) return;
  deptLoading.value = true;
  try {
    const res = await departmentApi.tree(currentOrgId.value);
    departmentTree.value = res.data || [];
  } catch (e) {
    ElMessage.error("加载部门树失败");
  } finally {
    deptLoading.value = false;
  }
};

// 加载右侧员工表：选中部门走部门接口；未选部门走员工列表接口（当前组织下全部员工，与员工管理页一致）
const loadDeptEmployees = async () => {
  if (!currentOrgId.value) return;
  employeeLoading.value = true;
  try {
    const params = {
      page: employeePagination.page,
      page_size: employeePagination.pageSize,
    };
    if (empStatusFilter.value !== null && empStatusFilter.value !== "") {
      params.emp_status = empStatusFilter.value;
    }
    if (
      accountStatusFilter.value !== null &&
      accountStatusFilter.value !== ""
    ) {
      params.account_status = accountStatusFilter.value;
    }
    let res;
    if (selectedDept.value) {
      res = await departmentApi.getEmployees(selectedDept.value.id, params);
    } else {
      res = await employeeApi.list({
        ...params,
        org_id: currentOrgId.value,
        include: "primary_org_name,primary_dept_name",
      });
    }
    const rows = res.data?.rows || [];
    deptEmployees.value = rows.map((r) => ({
      ...r,
      status: r.status ?? r.emp_status ?? null,
    }));
    employeePagination.total = res.data?.total_records || 0;
  } catch (e) {
    ElMessage.error("加载员工列表失败");
  } finally {
    employeeLoading.value = false;
  }
};

const fetchDeptEmployeePage = async (page) => {
  if (!currentOrgId.value) return [];
  const params = {
    page,
    page_size: employeePagination.pageSize,
  };
  if (empStatusFilter.value !== null && empStatusFilter.value !== "") {
    params.emp_status = empStatusFilter.value;
  }
  if (accountStatusFilter.value !== null && accountStatusFilter.value !== "") {
    params.account_status = accountStatusFilter.value;
  }
  let res;
  if (selectedDept.value) {
    res = await departmentApi.getEmployees(selectedDept.value.id, params);
  } else {
    res = await employeeApi.list({
      ...params,
      org_id: currentOrgId.value,
      include: "primary_org_name,primary_dept_name",
    });
  }
  const rows = (res.data?.rows || []).map((r) => ({
    ...r,
    status: r.status ?? r.emp_status ?? null,
  }));
  employeePagination.total = res.data?.total_records || 0;
  return rows;
};

const {
  items: mobileDeptEmployees,
  loadingMore: orgEmployeeLoadingMore,
  finished: orgEmployeeFinished,
  loadMore: loadMoreOrgEmployees,
} = useMobileInfinite(deptEmployees, {
  pageSize: () => employeePagination.pageSize,
  total: () => employeePagination.total,
  fetchPage: fetchDeptEmployeePage,
});

const clearDeptSelection = () => {
  selectedDept.value = null;
  employeePagination.page = 1;
  nextTick(() => {
    deptTreeRef.value?.setCurrentKey?.(undefined);
  });
  loadDeptEmployees();
};

// 组织切换
const handleOrgChange = () => {
  selectedDept.value = null;
  deptEmployees.value = [];
  employeePagination.page = 1;
  nextTick(() => {
    deptTreeRef.value?.setCurrentKey?.(undefined);
  });
  loadDeptTree();
  loadWechatConfig();
  loadDeptEmployees();
};

// 部门点击
const handleDeptClick = (data) => {
  selectedDept.value = data;
  employeePagination.page = 1;
  empStatusFilter.value = null;
  accountStatusFilter.value = null;
  loadDeptEmployees();
};

// 创建组织
const handleCreateOrg = () => {
  Object.assign(orgForm, { id: null, name: "", code: "", note: "" });
  orgDialogVisible.value = true;
};

// 编辑组织
const handleEditOrg = () => {
  if (!currentOrg.value) return;
  Object.assign(orgForm, currentOrg.value);
  orgDialogVisible.value = true;
};

// 提交组织表单
const submitOrgForm = async () => {
  if (!orgFormRef.value) return;

  // 先进行表单校验，校验失败直接返回，不进入后续逻辑
  const isValid = await orgFormRef.value.validate().catch(() => false);
  if (!isValid) return;

  submitLoading.value = true;
  try {
    if (orgForm.id) {
      await organizationApi.update(orgForm.id, orgForm);
      ElMessage.success("更新成功");
    } else {
      const res = await organizationApi.create(orgForm);
      currentOrgId.value = res.data?.id;
      ElMessage.success("创建成功");
    }
    orgDialogVisible.value = false;
    loadOrganizations();
  } catch (e) {
    ElMessage.error(e.message || "操作失败");
  } finally {
    submitLoading.value = false;
  }
};

// 创建部门
const handleCreateDept = (parent) => {
  Object.assign(deptForm, {
    id: null,
    name: "",
    parent_id: parent?.id || null,
    sort_order: 0,
    leader_ids: [],
    primary_leader_id: null,
  });
  leaderCandidates.value = [];
  leaderLoaded.value = false;
  deptDialogVisible.value = true;
};

// 编辑部门
const handleEditDept = async (dept) => {
  const leaders = Array.isArray(dept.leaders) ? dept.leaders : [];
  const primary = leaders.find((item) => item.is_primary);
  Object.assign(deptForm, {
    id: dept.id,
    name: dept.name,
    parent_id: dept.parent_id ?? null,
    sort_order: dept.sort_order ?? 0,
    leader_ids: leaders.map((item) => item.employee_id),
    primary_leader_id: primary
      ? primary.employee_id
      : (leaders[0]?.employee_id ?? null),
  });
  leaderCandidates.value = leaders.map((item) => ({
    employee_id: item.employee_id,
    name: item.employee_name || String(item.employee_id),
  }));
  // 部门树没返回负责人字段时不读写负责人，避免误清空
  leaderLoaded.value = Array.isArray(dept.leaders);
  deptDialogVisible.value = true;
  if (leaderLoaded.value) {
    await loadLeaderCandidates(dept.id);
  }
};

// 负责人候选展示名
const leaderCandidateLabel = (emp) => {
  const name = emp.name || String(emp.employee_id);
  const extra = emp.position || emp.emp_no;
  return extra ? `${name}（${extra}）` : name;
};

const leaderName = (employeeId) => {
  const candidate = leaderCandidates.value.find((item) => item.employee_id === employeeId);
  return candidate ? leaderCandidateLabel(candidate) : String(employeeId);
};

// 负责人变化时同步主负责人
const handleLeaderChange = (values) => {
  if (!values || values.length === 0) {
    deptForm.primary_leader_id = null;
    return;
  }
  if (!values.includes(deptForm.primary_leader_id)) {
    deptForm.primary_leader_id = values[0];
  }
};

// 加载负责人候选（负责人本身来自部门树节点）
const loadLeaderCandidates = async (deptId) => {
  leaderLoading.value = true;
  try {
    const res = await departmentApi.getLeaderCandidates(deptId);
    const candidates = res.data || [];
    // 当前负责人不在候选里（如已离职）时仍要显示，便于查看和移除
    for (const leaderId of deptForm.leader_ids) {
      if (!candidates.some((item) => item.employee_id === leaderId)) {
        const existing = leaderCandidates.value.find(
          (item) => item.employee_id === leaderId,
        );
        candidates.push(existing || { employee_id: leaderId, name: String(leaderId) });
      }
    }
    leaderCandidates.value = candidates;
  } catch (e) {
    ElMessage.error(e.message || "加载负责人候选失败");
  } finally {
    leaderLoading.value = false;
  }
};

// 删除部门
const handleDeleteDept = async (dept) => {
  try {
    await ElMessageBox.confirm(`确定删除部门「${dept.name}」吗？`, "确认删除", {
      type: "warning",
    });
    await departmentApi.delete(dept.id);
    ElMessage.success("删除成功");
    if (selectedDept.value?.id === dept.id) {
      selectedDept.value = null;
      deptEmployees.value = [];
      nextTick(() => {
        deptTreeRef.value?.setCurrentKey?.(undefined);
      });
    }
    loadDeptTree();
    loadDeptEmployees();
  } catch (e) {
    if (e !== "cancel") ElMessage.error(e.message || "删除失败");
  }
};

// 提交部门表单
const submitDeptForm = async () => {
  if (!deptFormRef.value) return;
  // 负责人还在加载时提交会把负责人误清空
  if (deptForm.id && leaderLoading.value) return;

  // 先进行表单校验，校验失败直接返回，不进入后续逻辑
  const isValid = await deptFormRef.value.validate().catch(() => false);
  if (!isValid) return;

  submitLoading.value = true;
  try {
    if (deptForm.id) {
      await departmentApi.update(deptForm.id, {
        name: deptForm.name,
        parent_id: deptForm.parent_id,
        sort_order: deptForm.sort_order,
      });
      // 负责人数据没加载成功时不动服务端负责人，避免误清空
      if (leaderLoaded.value) {
        await departmentApi.setLeaders({
          dept_id: deptForm.id,
          employee_ids: deptForm.leader_ids,
          primary_employee_id: deptForm.primary_leader_id,
        });
      }
      ElMessage.success("更新成功");
    } else {
      await departmentApi.create({ ...deptForm, org_id: currentOrgId.value });
      ElMessage.success("创建成功");
    }
    deptDialogVisible.value = false;
    loadDeptTree();
  } catch (e) {
    ElMessage.error(e.message || "操作失败");
  } finally {
    submitLoading.value = false;
  }
};

// 创建员工
const handleCreateEmployee = () => {
  Object.assign(employeeForm, {
    id: null,
    name: "",
    code: "",
    mobile: "",
    email: "",
    gender: 0,
    emp_no: "",
    position: "",
    dept_id: selectedDept.value?.id || null,
    create_account: false,
  });
  currentEmployee.value = null;
  editManageTab.value = "account";
  employeeDialogVisible.value = true;
};

// 编辑员工
const handleEditEmployee = async (emp) => {
  Object.assign(employeeForm, {
    id: emp.id,
    name: emp.name,
    code: emp.code || "",
    mobile: emp.mobile || "",
    email: emp.email || "",
    gender: emp.gender || 0,
  });
  editManageTab.value = "account";
  employeeDialogVisible.value = true;
  editDetailLoading.value = true;
  try {
    await refreshCurrentEmployee(emp.id, {
      ...emp,
      emp_status: emp.status,
      primary_org_id: currentOrgId.value,
    });
  } catch (e) {
    ElMessage.error("加载员工详情失败");
  } finally {
    editDetailLoading.value = false;
  }
};

// 提交员工表单
const submitEmployeeForm = async () => {
  if (!employeeFormRef.value) {
    ElMessage.warning("表单尚未加载完成，请稍后重试");
    return;
  }

  // 先进行表单校验，校验失败直接返回，不进入后续逻辑
  const isValid = await employeeFormRef.value.validate().catch(() => false);
  if (!isValid) return;

  submitLoading.value = true;
  try {
    if (employeeForm.id) {
      // 编辑
      await employeeApi.update(employeeForm.id, {
        name: employeeForm.name,
        code: employeeForm.code,
        mobile: employeeForm.mobile,
        email: employeeForm.email,
        gender: employeeForm.gender,
      });
      ElMessage.success("更新成功");
    } else {
      // 新建员工
      const res = await employeeApi.create({
        name: employeeForm.name,
        code: employeeForm.code,
        mobile: employeeForm.mobile,
        email: employeeForm.email,
        gender: employeeForm.gender,
      });
      const newEmpId = res.data?.id;

      if (newEmpId && currentOrgId.value) {
        // 添加到组织
        await employeeApi.addToOrg({
          employee_id: newEmpId,
          org_id: currentOrgId.value,
          emp_no: employeeForm.emp_no,
          position: employeeForm.position,
          set_primary: true,
        });

        // 添加到部门（如果选择了）
        if (employeeForm.dept_id) {
          await employeeApi.addToDept({
            employee_id: newEmpId,
            dept_id: employeeForm.dept_id,
            set_primary: true,
          });
        }
      }
      if (newEmpId && employeeForm.create_account) {
        try {
          const accountRes = await employeeApi.createAccount({
            employee_id: newEmpId,
          });
          const data = accountRes.data;
          Object.assign(accountResult, {
            employee_name: data.employee_name,
            username: data.username,
            raw_password: data.raw_password,
          });
          accountResultVisible.value = true;
        } catch (accountErr) {
          ElMessage.warning(
            "员工已创建，但用户账号创建失败：" +
              (accountErr.message || "未知错误"),
          );
        }
      }
      ElMessage.success("创建成功");
    }

    employeeDialogVisible.value = false;
    loadDeptTree();
    loadDeptEmployees();
  } catch (e) {
    ElMessage.error(e.message || "操作失败");
  } finally {
    submitLoading.value = false;
  }
};

// 添加员工到部门
const handleAddEmployeeToDept = async () => {
  searchKeyword.value = "";
  searchResults.value = [];
  addToDeptDialogVisible.value = true;
  // 自动加载员工列表
  await searchEmployees();
};

// 搜索员工（搜索所有员工，不限制组织，支持空关键词）
const searchEmployees = async () => {
  searchLoading.value = true;
  try {
    const params = {
      page: 1,
      page_size: 20,
    };
    // 如果有关键词才添加
    if (searchKeyword.value.trim()) {
      params.keyword = searchKeyword.value;
    }
    const res = await employeeApi.list(params);
    searchResults.value = res.data?.rows || [];
  } catch (e) {
    ElMessage.error("搜索失败");
  } finally {
    searchLoading.value = false;
  }
};

// 检查员工是否已在当前部门
const isAlreadyInDept = (emp) => {
  return deptEmployees.value.some((e) => e.id === emp.id);
};

// 添加已有员工到部门
const handleAddExistingToDept = async (emp) => {
  try {
    // 首先检查员工是否已在当前组织中
    const empDetail = await employeeApi.get(emp.id);
    const isInOrg = empDetail.data?.organizations?.some(
      (o) => o.org_id === currentOrgId.value,
    );

    // 如果不在当前组织，先添加到组织
    if (!isInOrg) {
      await employeeApi.addToOrg({
        employee_id: emp.id,
        org_id: currentOrgId.value,
        set_primary: false,
      });
    }

    // 然后添加到部门
    await employeeApi.addToDept({
      employee_id: emp.id,
      dept_id: selectedDept.value.id,
      set_primary: false,
    });
    ElMessage.success(`已将「${emp.name}」添加到部门`);
    loadDeptEmployees();
    loadDeptTree();
    // 更新搜索结果中的状态
    searchResults.value = [...searchResults.value];
  } catch (e) {
    ElMessage.error(e.message || "添加失败");
  }
};

// 新建员工并添加到当前部门
const handleCreateAndAddEmployee = () => {
  addToDeptDialogVisible.value = false;
  Object.assign(employeeForm, {
    id: null,
    name: "",
    mobile: "",
    email: "",
    gender: 0,
    emp_no: "",
    position: "",
    dept_id: selectedDept.value?.id,
    create_account: false,
  });
  currentEmployee.value = null;
  editManageTab.value = "account";
  employeeDialogVisible.value = true;
};

// 从部门移除员工
const handleRemoveFromDept = async (emp) => {
  if (!selectedDept.value) return;
  try {
    await ElMessageBox.confirm(
      `确定将「${emp.name}」从部门移除吗？`,
      "确认移除",
      { type: "warning" },
    );
    await employeeApi.removeFromDept(emp.id, selectedDept.value.id);
    ElMessage.success("移除成功");
    loadDeptEmployees();
    loadDeptTree();
  } catch (e) {
    if (e !== "cancel") ElMessage.error(e.message || "移除失败");
  }
};

// ==================== 状态辅助函数 ====================

const empStatusOptions = [
  { value: 3, label: "在职" },
  { value: 2, label: "试用期" },
  { value: 1, label: "待入职" },
  { value: 0, label: "停职" },
  { value: -1, label: "离职" },
];

const empStatusLabel = (status) => {
  const map = { "-1": "离职", 0: "停职", 1: "待入职", 2: "试用期", 3: "在职" };
  return map[status] ?? "未知";
};

const empStatusType = (status) => {
  const map = { "-1": "info", 0: "danger", 1: "", 2: "", 3: "" };
  return map[status] ?? "info";
};

const accountStatusLabel = (status) => {
  const map = { "-1": "已禁用", 0: "未激活", 1: "已激活" };
  return map[status] ?? "未知";
};

const mobileOrgTab = ref("staff");

const orgFilterActive = computed(
  () =>
    (empStatusFilter.value !== null && empStatusFilter.value !== "") ||
    (accountStatusFilter.value !== null && accountStatusFilter.value !== ""),
);

const flatDepartments = computed(() => {
  const list = [];
  const walk = (nodes, parentName) => {
    for (const node of nodes || []) {
      list.push({
        id: node.id,
        name: node.name,
        parentName: parentName || "—",
        employee_count: node.employee_count || 0,
        raw: node,
      });
      if (node.children?.length) walk(node.children, node.name);
    }
  };
  walk(departmentTree.value, "");
  return list;
});

const orgMobileEmpty = computed(() => {
  if (!currentOrgId.value) return true;
  if (mobileOrgTab.value === "dept") return !deptLoading.value && flatDepartments.value.length === 0;
  return !employeeLoading.value && deptEmployees.value.length === 0;
});

const deptFields = (dept) => [
  { key: "name", label: "部门", value: dept.name },
  { key: "parent", label: "上级部门", value: dept.parentName },
  { key: "count", label: "人数", value: dept.employee_count },
];

const openDeptEmployees = (dept) => {
  handleDeptClick(dept.raw);
  mobileOrgTab.value = "staff";
};

const deptActions = (dept) => [
  { label: "查看员工", icon: User, onClick: () => openDeptEmployees(dept) },
  { label: "编辑", icon: Edit, onClick: () => handleEditDept(dept.raw) },
  { label: "子部门", icon: Plus, onClick: () => handleCreateDept(dept.raw) },
  { label: "删除", icon: Delete, danger: true, onClick: () => handleDeleteDept(dept.raw) },
];

const orgEmployeeFields = (row) => [
  { key: "name", label: "姓名", value: row.name },
  { key: "code", label: "员工编码", value: row.code || "未设置" },
  { key: "wechat", label: "用户Id", value: row.enterprise_wechat_user_id || "未设置" },
  { key: "emp_no", label: "工号", value: row.emp_no },
  { key: "position", label: "职位", value: row.position },
  { key: "mobile", label: "手机", value: row.mobile },
  { key: "emp_status", label: "雇佣状态", value: empStatusLabel(row.status ?? row.emp_status) },
  {
    key: "account",
    label: "账号",
    value: row.user_id ? accountStatusLabel(row.account_status) : "无账号",
    tone: row.account_status === -1 ? "status-danger" : "",
  },
];

const orgEmployeeActions = (row) => {
  const actions = [{ label: "编辑", icon: Edit, onClick: () => handleEditEmployee(row) }];
  if (selectedDept.value) {
    actions.push({
      label: "移出",
      icon: Remove,
      danger: true,
      onClick: () => handleRemoveFromDept(row),
    });
  }
  return actions;
};

const applyOrgMobileFilter = () => {
  employeePagination.page = 1;
  loadDeptEmployees();
};

const resetOrgMobileFilter = () => {
  empStatusFilter.value = null;
  accountStatusFilter.value = null;
  employeePagination.page = 1;
  loadDeptEmployees();
};

const orgPageActions = computed(() => {
  const actions = [
    { label: "新建组织", type: "primary", icon: Plus, onClick: handleCreateOrg },
    { label: "新建员工", icon: User, onClick: handleCreateEmployee },
  ];
  if (!currentOrg.value) return actions.slice(0, 1);
  actions.push(
    { label: "编辑组织", icon: Edit, onClick: handleEditOrg },
    { label: "添加部门", icon: Folder, onClick: () => handleCreateDept(null) },
    {
      label: "同步通讯录",
      icon: Refresh,
      disabled: !wechatBound.value,
      loading: wechatSyncLoading.value,
      onClick: handleWechatSync,
    },
  );
  if (wechatBound.value) {
    actions.push(
      { label: "查看配置", icon: View, onClick: showWechatConfigDialog },
      { label: "解绑企业微信", icon: Link, onClick: handleWechatUnbind },
    );
  } else {
    actions.push({ label: "绑定企业微信", icon: Link, onClick: showWechatBindDialog });
  }
  if (selectedDept.value) {
    actions.push({ label: "添加员工到部门", icon: UserFilled, onClick: handleAddEmployeeToDept });
  }
  return actions;
});

const accountStatusType = (status) => {
  const map = { "-1": "danger", 0: "warning", 1: "success" };
  return map[status] ?? "info";
};

// 修改雇佣状态
const handleChangeEmpStatus = async (row, newStatus) => {
  const currentStatus = row.status ?? row.emp_status;
  if (currentStatus === newStatus) return;
  try {
    await ElMessageBox.confirm(
      `确定将「${row.name}」的雇佣状态改为「${empStatusLabel(newStatus)}」吗？`,
      "确认修改",
      { type: "warning" },
    );
    await employeeApi.updateOrgStatus(row.id, currentOrgId.value, newStatus);
    ElMessage.success("状态更新成功");
    if (currentEmployee.value?.id === row.id) {
      currentEmployee.value = {
        ...currentEmployee.value,
        emp_status: newStatus,
        status: newStatus,
        primary_org_id: currentOrgId.value,
        organizations: (currentEmployee.value.organizations || []).map((org) =>
          org.org_id === currentOrgId.value
            ? { ...org, status: newStatus }
            : org,
        ),
      };
    }
    loadDeptEmployees();
  } catch (e) {
    if (e !== "cancel") ElMessage.error(e.message || "操作失败");
  }
};

// 修改账号状态
const handleChangeAccountStatus = async (row, newStatus) => {
  if (row.account_status === newStatus) return;
  try {
    await ElMessageBox.confirm(
      `确定将「${row.name}」的账号状态改为「${accountStatusLabel(newStatus)}」吗？`,
      "确认修改",
      { type: "warning" },
    );
    await employeeApi.updateAccountStatus(row.id, newStatus);
    ElMessage.success("账号状态更新成功");
    if (currentEmployee.value?.id === row.id) {
      currentEmployee.value = {
        ...currentEmployee.value,
        account_status: newStatus,
      };
    }
    loadDeptEmployees();
  } catch (e) {
    if (e !== "cancel") ElMessage.error(e.message || "操作失败");
  }
};

const handleCreateAccount = async (row) => {
  try {
    await ElMessageBox.confirm(
      `确定为员工「${row.name}」创建用户账号吗？`,
      "创建账号",
      { confirmButtonText: "确定", cancelButtonText: "取消", type: "info" },
    );
    const res = await employeeApi.createAccount({ employee_id: row.id });
    const data = res.data;
    Object.assign(accountResult, {
      employee_name: data.employee_name,
      username: data.username,
      raw_password: data.raw_password,
    });
    accountResultVisible.value = true;
    if (currentEmployee.value?.id === row.id) {
      currentEmployee.value = {
        ...currentEmployee.value,
        user_id: data.user_id,
        account_status: 1,
      };
    }
    loadDeptEmployees();
  } catch (e) {
    if (e !== "cancel") ElMessage.error(e.message || "创建账号失败");
  }
};

// 动态计算卡片高度
const cardMaxHeight = ref(620);

const updateCardHeight = () => {
  const viewportHeight = window.innerHeight;
  // 顶栏、面包屑、页内标题与内边距约 180–200px，尽量让主卡片贴近视窗剩余高度
  cardMaxHeight.value = Math.max(520, viewportHeight - 268);
};

onMounted(() => {
  loadOrganizations();
  updateCardHeight();
  window.addEventListener("resize", updateCardHeight);
});

onUnmounted(() => {
  window.removeEventListener("resize", updateCardHeight);
});
</script>

<style scoped>
/* ===== 组织架构页面按钮颜色优化 - 增强视觉区分 ===== */

/* 头部主要操作按钮 - 使用鲜明的渐变色 */
/* 按钮样式 - 使用主题色，保持简洁 */
.header-actions .el-button--success {
  background: rgb(var(--success));
  border-color: rgb(var(--success));
}

.header-actions .el-button--success:hover {
  background: rgba(var(--success), 0.9);
  border-color: rgba(var(--success), 0.9);
}

.header-actions .el-button--primary {
  background: var(--el-color-primary);
  border-color: var(--el-color-primary);
}

.header-actions .el-button--primary:hover {
  background: var(--el-color-primary-light-3);
  border-color: var(--el-color-primary-light-3);
}

/* 部门树操作按钮 - 简洁的链接样式 */
.dept-actions .el-button {
  color: rgb(var(--gray-600));
}

.dept-actions .el-button:hover {
  color: var(--el-color-primary);
  background-color: rgb(var(--gray-50));
}

.dept-actions .el-button .el-icon {
  margin-right: 0;
}

/* 添加部门按钮 */
.dept-card-header .el-button--primary {
  background: var(--el-color-primary);
  border-color: var(--el-color-primary);
}

.dept-card-header .el-button--primary:hover {
  background: var(--el-color-primary-light-3);
  border-color: var(--el-color-primary-light-3);
}

.org-code-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-family: var(--font-mono, monospace);
  font-size: 12px;
  height: 100%;
}

.page-container {
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  height:100%;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  flex-shrink: 0;
}
.header-actions {
  display: flex;
  gap: 8px;
}
.main-content-row {
  display: flex;
  gap: 16px;
  flex: 1;
  align-items: stretch;
  min-height: 0;
}
.department-card {
  flex: 0 0 360px;
  box-sizing: border-box;
  height: var(--card-max-height, 620px);
  min-height: var(--card-max-height, 620px);
  max-height: var(--card-max-height, 620px);
  display: flex;
  flex-direction: column;
}

.department-card :deep(.el-card__body) {
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.dept-card-stack {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  gap: 0;
}

.dept-card-block {
  display: flex;
  flex-direction: column;
}

.dept-card-block--org {
  flex-shrink: 0;
  box-sizing: border-box;
  width: 100%;
  padding: 8px 10px 10px;
  margin: 0 0 8px;
  border-radius: var(--app-border-radius, 8px);
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
}

.dept-card-section-label {
  margin: 0 0 4px;
  font-size: var(--el-font-size-extra-small);
  font-weight: var(--el-font-weight-bold);
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--el-text-color-secondary);
  line-height: 1.2;
}

.dept-card-section-label--inline {
  margin: 0 0 1px;
}

.dept-card-header--org {
  margin-bottom: 0;
  align-items: center;
}

.dept-card-org-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
  width: 100%;
  justify-content: space-between;
}

.dept-card-header--org .dept-card-org-row h3 {
  margin: 0;
  flex: 0 0 auto;
  font-size: var(--el-font-size-base);
  font-weight: var(--el-font-weight-extra-bold);
  line-height: 1.3;
}

.dept-card-org-select {
  flex: 1 1 160px;
  min-width: 120px;
  max-width: 100%;
}

.dept-card-org-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-start;
  gap: 6px 9px;
  margin-top: 2px;
}
.dept-card-org-actions .el-button {
  margin-left: 0;
}
.dept-card-wechat-tag {
  margin-right: 0;
  font-size: 12px;
}

.dept-card-block--departments {
  flex: 1;
  min-height: 0;
  box-sizing: border-box;
  width: 100%;
  border: 1px solid var(--el-border-color-extra-light);
  border-radius: var(--app-border-radius, 8px);
  padding: 8px 10px 10px;
  background: rgb(var(--white));
}

.dept-card-header--departments {
  margin-bottom: 8px;
  align-items: flex-start;
}

.dept-card-header-title-wrap {
  display: flex;
  flex-direction: column;
  gap: 0;
  min-width: 0;
}

.dept-card-header-title-wrap h3 {
  margin: 0;
  line-height: 1.25;
}

.dept-tree-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}

.dept-tree-empty {
  flex: 1;
  min-height: 120px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.department-card :deep(.dept-tree-scroll.el-tree) {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}

.data-card {
  flex: 1;
  min-width: 0;
  box-sizing: border-box;
  height: var(--card-max-height, 620px);
  min-height: var(--card-max-height, 620px);
  max-height: var(--card-max-height, 620px);
  display: flex;
  flex-direction: column;
}
.employee-list-card.data-card {
  flex: 1;
  margin-bottom: 0;
}
/* 员工列表卡片内部样式 */
.department-card :deep(.el-card__body),
.employee-list-card :deep(.el-card__body) {
  padding: 16px;
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.employee-list-card .list-header {
  flex-shrink: 0;
}

.employee-list-main {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.employee-list-empty {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.employee-list-card .list-filter {
  flex-shrink: 0;
}

.employee-list-card .el-table {
  flex: 1;
  overflow-y: auto;
}

.employee-list-card .pagination-container {
  flex-shrink: 0;
  margin-top: 12px;
}

.list-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  padding: 0 4px;
}

.list-header__title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
}

.list-header h4 {
  margin: 0;
  font-size: var(--el-font-size-base);
  font-weight: var(--el-font-weight-extra-bold);
  color: var(--font-color);
}

.list-filter {
  background: rgb(var(--white));
  border-radius: var(--app-border-radius);
  padding: 12px 16px;
  margin-bottom: 12px;
  border: 1px solid var(--border_color);
}

/* 部门卡片头部样式 */
.dept-card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.dept-card-header h3 {
  margin: 0;
  font-size: var(--el-font-size-md);
  font-weight: var(--el-font-weight-extra-bold);
}

.tree-node-content {
  display: flex;
  align-items: center;
  flex: 1;
  padding-right: 8px;
}
.dept-icon {
  margin-left: -6px;
  margin-right: 6px;
  color: var(--el-color-primary);
}
.dept-name {
  flex: 1;
}
.dept-count {
  margin: 0 8px;
}
.dept-leader {
  margin-right: 8px;
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--el-font-size-xs);
  color: var(--el-text-color-secondary);
}
.dept-actions {
  opacity: 0;
  transition: opacity 0.2s;
}
.el-tree-node__content:hover .dept-actions {
  opacity: 1;
}
.employee-name {
  display: flex;
  align-items: center;
  gap: 8px;
}
.status-tag-wrapper {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  cursor: pointer;
}
.status-arrow {
  font-size: var(--el-font-size-xs);
  color: var(--el-text-color-secondary);
  top: 1px;
  margin-left: 2px;
}
.inline-summary {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.inline-summary--stacked {
  align-items: flex-start;
  flex-direction: column;
  gap: 10px;
}

/* 删除按钮样式 - 默认无颜色，hover 显示 danger 色 */
.btn-delete {
  transition: color 0.2s ease;
}

.btn-delete:hover {
  color: var(--el-color-danger) !important;
}
.edit-manage-tabs {
  padding-top: 4px;
}
.edit-manage-tabs__label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

@media (max-width: 1024px) {
  .main-content-row {
    flex-direction: column;
  }
  .department-card {
    flex: none;
  }
}

/* 企业微信绑定提示 */
.wechat-tips {
  display: flex;
  align-items: flex-start;
}

/* 空状态卡片样式 */
.empty-org-card {
  min-height: 400px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.empty-org-card :deep(.el-card__body) {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}
.wechat-tips__content {
  flex: 1;
}
.wechat-tips__title {
  font-size: var(--el-font-size-sm);
  color: var(--el-text-color-primary);
  line-height: var(--c-line-height-sm);
  margin-bottom: 2px;
}
.wechat-tips__desc {
  font-size: var(--el-font-size-xs);
  color: var(--el-text-color-secondary);
  line-height: var(--c-line-height-sm);
}

/* 添加员工到部门提示 */
.dept-tips {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}
.dept-tips__content {
  flex: 1;
}
.dept-tips__title {
  font-size: var(--el-font-size-sm);
  color: var(--el-text-color-primary);
  line-height: var(--c-line-height-sm);
  margin-bottom: 2px;
}
.dept-tips__desc {
  font-size: var(--el-font-size-xs);
  color: var(--el-text-color-secondary);
  line-height: var(--c-line-height-sm);
}

/* 雇佣状态选择器 - 简洁设计 */
.emp-status-selector {
  padding: 8px 0;
}

.current-status {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
  padding: 12px 16px;
  background: var(--el-fill-color-light);
  border-radius: 8px;
}

.status-label {
  font-size: var(--el-font-size-small);
  color: var(--el-text-color-secondary);
}

.status-value {
  font-size: var(--el-font-size-base);
  font-weight: var(--el-font-weight-bold);
  color: var(--el-text-color-primary);
}

.status-value.status-danger {
  color: var(--el-color-danger);
}

.status-options {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.status-option {
  padding: 8px 16px;
  border: 1px solid var(--el-border-color);
  border-radius: 6px;
  background: rgb(var(--white));
  color: var(--el-text-color-regular);
  font-size: var(--el-font-size-base);
  cursor: pointer;
  transition: all 0.2s ease;
}

.status-option:hover:not(:disabled) {
  border-color: var(--el-color-primary);
  color: var(--el-color-primary);
}

.status-option.is-active {
  background: var(--el-color-primary-light-9);
  border-color: var(--el-color-primary);
  color: var(--el-color-primary);
  font-weight: var(--el-font-weight-medium);
}

.status-option.is-danger.is-active {
  background: var(--el-color-danger-light-9);
  border-color: var(--el-color-danger);
  color: var(--el-color-danger);
}

.status-option:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.status-hint {
  margin: 0;
  font-size: var(--el-font-size-small);
  color: var(--el-text-color-secondary);
}

.sync-result-alert {
  margin-bottom: 16px;
}

.sync-result-stats {
  margin-bottom: 12px;
}

.sync-error-list {
  max-height: 320px;
  overflow: auto;
  padding: 12px;
  background: var(--el-fill-color-light);
  border-radius: 8px;
}

.sync-error-list__title {
  margin-bottom: 8px;
  font-size: var(--el-font-size-sm);
  color: var(--el-text-color-regular);
}

.sync-error-item {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: var(--el-font-size-xs);
  color: var(--el-color-danger);
  line-height: var(--c-line-height-sm);
  white-space: pre-wrap;
  word-break: break-word;
  overflow-wrap: anywhere;
}

.sync-error-item + .sync-error-item {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--el-border-color-lighter);
}
</style>
