"""企业微信组织架构同步服务

继承 YWeb 框架的 BaseSyncService，实现企业微信特有的数据获取和转换逻辑。

功能：
- 全量同步：从企微拉取完整组织架构（部门 + 成员 + 关系）
- 增量事件：处理通讯录变更回调的单条事件
- 单成员同步：按 userid 拉取成员，写入员工与部门，并创建系统用户
- 同步锁：使用 threading.Lock 防止并发同步冲突

使用示例::

    from app.domain.wechat_work import WechatWorkClient, WechatWorkSyncService

    client = WechatWorkClient.from_organization(org)
    sync_service = WechatWorkSyncService(client)
    result = sync_service.sync_from_external(org.id)
"""

import threading
from collections import defaultdict, deque
from datetime import datetime
from typing import List, Dict, Any, Optional

from yweb.organization import BaseSyncService, ExternalSource, EmployeeStatus, SyncResult
from yweb.log import get_logger
from yweb.orm import transaction_manager as tm

from .attrs import extract_id_card, normalize_mobile
from .client import WechatWorkClient
from .hr_roster import (
    apply_staff_rosters,
    fetch_staff_field_infos,
    get_access_token,
    get_field_groups,
    now_shanghai_iso,
)

logger = get_logger()

WECHAT_WORK_ROOT_DEPT_ID = "1"


def _wechat_parent_id(value: Any) -> Optional[str]:
    """企微用 parentid=0 表示没有父部门。"""
    parent_id = str(value or "0")
    return parent_id if parent_id != "0" else None


def _wecom_member_absent(exc: BaseException) -> bool:
    """企业微信表示该 userid 已不存在。其它错误不是这个结果。"""
    text = str(exc).lower()
    return (
        "60111" in text
        or "userid not found" in text
        or "userid not exist" in text
    )


class WechatWorkSyncService(BaseSyncService):
    """企业微信组织架构同步服务

    继承 BaseSyncService，实现三个抽象方法：
    - fetch_departments: 从企微获取部门列表
    - fetch_employees: 从企微获取员工列表
    - fetch_organization_info: 获取企业信息

    同步锁机制：
    - 使用 threading.Lock 按 org_id 隔离
    - 全量同步和增量回调不会并发冲突
    - 非阻塞：已有同步在进行时，新请求直接返回错误
    """

    external_source = ExternalSource.WECHAT_WORK

    # 模型类（在 __init__ 中从 OrgModels 获取）
    org_model = None
    dept_model = None
    employee_model = None
    emp_org_rel_model = None
    emp_dept_rel_model = None
    dept_leader_model = None

    # ==================== 同步锁 ====================

    _sync_locks: Dict[int, threading.Lock] = {}
    _locks_lock = threading.Lock()

    @classmethod
    def _get_lock(cls, org_id: int) -> threading.Lock:
        """获取指定组织的同步锁"""
        with cls._locks_lock:
            if org_id not in cls._sync_locks:
                cls._sync_locks[org_id] = threading.Lock()
            return cls._sync_locks[org_id]

    # ==================== 初始化 ====================

    def __init__(self, client: WechatWorkClient, org_models=None):
        """初始化同步服务

        Args:
            client: 企业微信 API 客户端
            org_models: OrgModels 实例（包含所有组织架构模型类）
        """
        # 设置模型类（从 OrgModels 获取）
        if org_models:
            self.org_model = org_models.Organization
            self.dept_model = org_models.Department
            self.employee_model = org_models.Employee
            self.emp_org_rel_model = org_models.EmployeeOrgRel
            self.emp_dept_rel_model = org_models.EmployeeDeptRel
            self.dept_leader_model = getattr(org_models, "DepartmentLeader", None)

        self.client = client
        self._strict_refresh = False
        super().__init__()

    # ==================== 全量同步（带锁） ====================

    def sync_from_external(self, org_id: int, *, strict: bool = False):
        """全量同步（带锁保护 + 缓存管理）

        Args:
            org_id: 组织 ID
            strict: 下游读取前要求完整刷新，写入失败时回滚

        Returns:
            SyncResult 同步结果
        """
        lock = self._get_lock(org_id)
        if not lock.acquire(blocking=False):
            result = SyncResult()
            result.add_error("同步正在进行中，请稍后再试")
            return result

        try:
            self._strict_refresh = strict
            # 清理缓存（确保每次全量同步使用新鲜数据）
            self._cached_departments = None
            self._cached_employees = None

            logger.info(f"开始全量同步: org_id={org_id}")
            if strict:
                # 下游即将读取部门和员工，任一步失败均须回滚，提交后才释放组织锁。
                with tm.transaction():
                    result = super().sync_from_external(org_id)
                    if not result.success or result.errors:
                        logger.warning("企微通讯录刷新失败 org_id=%s errors=%s", org_id, result.errors)
                        raise ValueError("企业微信通讯录刷新失败，请检查 SSO 同步日志")
            else:
                result = super().sync_from_external(org_id)
            if result.success:
                logger.info(
                    f"全量同步完成: org_id={org_id}, "
                    f"新建={result.created_count}, "
                    f"更新={result.updated_count}, "
                    f"删除={result.deleted_count}, "
                    f"耗时={result.duration_seconds:.1f}s"
                )
            else:
                logger.warning(
                    f"全量同步完成（有错误）: org_id={org_id}, "
                    f"errors={result.errors}"
                )
            return result
        finally:
            self._strict_refresh = False
            # 确保缓存被清理
            self._cached_departments = None
            self._cached_employees = None
            lock.release()

    def sync_departments(self, org) -> SyncResult:
        """同步部门，并按最终父子关系更新完整路径。"""
        result = super().sync_departments(org)
        if not result.success:
            return result

        with tm.transaction():
            # 基类先逐条设置父节点。根部门补齐后，已有下级也需要更新路径和层级。
            children_by_parent = defaultdict(list)
            for dept in self.dept_model.query.filter_by(org_id=org.id).all():
                children_by_parent[dept.parent_id].append(dept)

            pending = deque(children_by_parent[None])
            while pending:
                dept = pending.popleft()
                dept.update_path_and_level()
                pending.extend(children_by_parent.get(dept.id, ()))
        return result

    def sync_hr_roster(self, org_id: int) -> List[str]:
        """拉取本组织全部企微成员的花名册并写入 employee.hr_roster。

        不由通讯录同步调用。由 scripts/sync_hr_roster.py 手动执行。
        单人失败只记入返回的错误列表，不改该员工已有快照。
        """
        org = self.org_model.get(org_id) if self.org_model else None
        if org is None:
            return [f"花名册同步失败: 组织不存在: id={org_id}"]

        config = org.get_external_config_dict()
        secret = (config.get("wechat_work") or {}).get("corp_secret")
        if not org.external_corp_id or not secret:
            return ["花名册同步失败: 未配置企业微信"]

        token = get_access_token(org.external_corp_id, secret)
        group_list = get_field_groups(token)
        employees = self._employees_with_wecom_userid(org_id)
        if not employees:
            return []

        fetched = fetch_staff_field_infos(
            token, [userid for _, userid in employees]
        )
        errors = apply_staff_rosters(
            employees, group_list, fetched, now_shanghai_iso()
        )
        logger.info(
            f"花名册同步完成: org_id={org_id}, "
            f"成功={len(employees) - len(errors)}, 失败={len(errors)}"
        )
        return errors

    def _employees_with_wecom_userid(self, org_id: int) -> List[tuple]:
        """返回 (employee, userid)，同一员工只出现一次。"""
        if self.emp_org_rel_model is None or self.employee_model is None:
            return []
        relations = self.emp_org_rel_model.query.filter(
            self.emp_org_rel_model.org_id == org_id
        ).all()
        employees = []
        seen = set()
        for relation in relations:
            if relation.employee_id in seen:
                continue
            seen.add(relation.employee_id)
            employee = self.employee_model.get(relation.employee_id)
            if employee is None:
                continue
            userid = str(getattr(employee, "enterprise_wechat_user_id", "") or "").strip()
            if userid:
                employees.append((employee, userid))
        return employees

    # ==================== 抽象方法实现 ====================

    def fetch_departments(self, org) -> List[Dict[str, Any]]:
        """从企微获取部门列表（支持缓存）

        保留企微根部门及其直属部门的父子关系。

        缓存机制：全量同步时由 BaseSyncService 预拉取并缓存，
        避免 fetch_employees 内部重复调用。
        """
        # 如果已有缓存，直接返回（全量同步预拉取场景）
        if self._cached_departments is not None:
            return self._cached_departments

        raw_depts = self.client.get_departments()
        if self._strict_refresh and not raw_depts:
            raise ValueError("企业微信未返回部门列表")
        result = []

        for d in raw_depts:
            result.append({
                "external_dept_id": str(d.get("id", "")),
                "external_parent_id": _wechat_parent_id(d.get("parentid")),
                "name": d.get("name", ""),
                "sort_order": d.get("order", 0),
                "department_leader": self._department_leader_ids(d),
            })

        logger.debug(f"获取企微部门: 共 {len(result)} 个")
        return result

    def _department_leader_ids(self, raw: Dict[str, Any]) -> Optional[List[str]]:
        """读取部门负责人 userid 列表。

        department/list 在部分应用类型下不返回 department_leader，此时按部门详情补取。
        返回 None 表示企微没有给出该字段（同步时跳过该部门负责人，不清空本地数据）；
        空列表表示该部门确实没有负责人。
        """
        if "department_leader" in raw:
            if self._strict_refresh and not isinstance(raw["department_leader"], list):
                raise ValueError("企业微信部门负责人名单格式异常")
            return self._clean_leader_ids(raw.get("department_leader"))

        dept_id = raw.get("id")
        get_detail = getattr(self.client, "get_department_detail", None)
        if dept_id is None or get_detail is None:
            return None
        try:
            detail = get_detail(int(dept_id))
        except Exception as exc:
            if self._strict_refresh:
                raise
            logger.warning(
                f"读取部门负责人失败，本次跳过该部门负责人: "
                f"external_dept_id={dept_id}, error={exc}"
            )
            return None
        if not isinstance(detail, dict) or "department_leader" not in detail:
            return None
        if self._strict_refresh and not isinstance(detail["department_leader"], list):
            raise ValueError("企业微信部门负责人名单格式异常")
        return self._clean_leader_ids(detail.get("department_leader"))

    @staticmethod
    def _clean_leader_ids(values) -> List[str]:
        """把负责人 userid 列表规整成去重后的字符串列表。"""
        result: List[str] = []
        for value in values or []:
            userid = str(value or "").strip()
            if userid and userid not in result:
                result.append(userid)
        return result

    def fetch_employees(self, org) -> List[Dict[str, Any]]:
        """从企微获取所有员工（支持缓存）

        遍历所有部门获取成员详情，去重合并多部门归属信息。

        缓存机制：全量同步时由 BaseSyncService 预拉取并缓存，
        sync_employee_dept_relations 直接复用缓存数据，避免重复 API 调用。
        """
        # 如果已有缓存，直接返回
        if self._cached_employees is not None:
            return self._cached_employees

        all_users: Dict[str, Dict[str, Any]] = {}

        # 收集所有需要遍历的部门 ID（包含根部门下的直属成员）
        # 使用缓存的部门数据避免重复调用 fetch_departments
        dept_ids = [WECHAT_WORK_ROOT_DEPT_ID]
        dept_ids.extend(
            d["external_dept_id"] for d in self.fetch_departments(org)
            if d["external_dept_id"] != WECHAT_WORK_ROOT_DEPT_ID
        )

        for dept_id in dept_ids:
            try:
                users = self.client.get_department_users(int(dept_id))
            except ValueError:
                if self._strict_refresh:
                    raise
                logger.warning(f"获取部门成员失败，跳过: dept_id={dept_id}")
                continue

            for u in users:
                uid = str(u.get("userid", ""))
                if self._strict_refresh and (not u.get("userid") or not isinstance(u.get("department"), list)):
                    raise ValueError(f"企业微信成员或任职数据不完整，部门 {dept_id}")
                if not uid:
                    continue

                user_dept_ids = [str(d) for d in u.get("department", [])]

                if uid not in all_users:
                    all_users[uid] = {
                        "external_user_id": uid,
                        "name": u.get("name", ""),
                        "mobile": normalize_mobile(u),
                        "id_card": extract_id_card(u),
                        "email": u.get("email"),
                        "avatar": u.get("avatar"),
                        "gender": u.get("gender", 0),
                        "emp_no": u.get("alias"),
                        "position": u.get("position"),
                        "status": self._map_status(u.get("status", 1)),
                        "department_ids": user_dept_ids,
                        "main_department": u.get("main_department"),
                        "enterprise_wechat_user_id": u.get("userid"),
                    }
                else:
                    # 合并多部门归属
                    existing = set(all_users[uid]["department_ids"])
                    existing.update(user_dept_ids)
                    all_users[uid]["department_ids"] = list(existing)
                    # 补全首次未拿到的手机号/身份证号
                    if not all_users[uid].get("mobile"):
                        all_users[uid]["mobile"] = normalize_mobile(u)
                    if not all_users[uid].get("id_card"):
                        all_users[uid]["id_card"] = extract_id_card(u)

        if self._strict_refresh and not all_users:
            raise ValueError("企业微信未返回任何成员，不能核实离职范围")
        logger.debug(f"获取企微员工: 共 {len(all_users)} 人（已去重）")
        return list(all_users.values())

    def fetch_organization_info(self, org) -> Optional[Dict[str, Any]]:
        """获取企业信息

        企微没有直接的企业信息查询接口，返回 None 跳过此步骤。
        """
        return None

    # ==================== 增量事件处理 ====================

    def handle_create_department(self, org, event_data: Dict[str, Any]):
        """处理部门创建事件

        Args:
            org: Organization 实例
            event_data: 事件数据（已解析的 XML 字典）
        """
        dept_id = str(event_data.get("Id", ""))
        name = event_data.get("Name", "")
        order = int(event_data.get("Order", 0))

        logger.info(f"回调事件: 创建部门 [{name}] id={dept_id}")

        data = {
            "external_dept_id": dept_id,
            "external_parent_id": _wechat_parent_id(event_data.get("ParentId")),
            "name": name,
            "sort_order": order,
        }
        self._create_wechat_department(org, data)

    def handle_update_department(self, org, event_data: Dict[str, Any]):
        """处理部门更新事件"""
        dept_id = str(event_data.get("Id", ""))
        logger.info(f"回调事件: 更新部门 id={dept_id}")

        dept = self.dept_model.query.filter(
            self.dept_model.org_id == org.id,
            self.dept_model.external_dept_id == dept_id,
        ).first()

        if not dept:
            logger.warning(f"部门不存在，忽略更新事件: external_dept_id={dept_id}")
            return

        # 更新字段（只更新事件中存在的字段）
        if "Name" in event_data:
            dept.name = event_data["Name"]
        if "Order" in event_data:
            dept.sort_order = int(event_data["Order"])

        # 处理父部门变更
        if "ParentId" in event_data:
            dept.external_parent_id = _wechat_parent_id(event_data["ParentId"])
            self._update_single_dept_parent(org, dept)

        dept.save(commit=True)

    def handle_delete_department(self, org, event_data: Dict[str, Any]):
        """处理部门删除事件

        安全删除策略：
        1. 子部门上移到父部门（避免孤儿部门）
        2. 清理员工-部门关联（避免指向不存在的部门）
        3. 软删除部门（设置 deleted_at，不物理删除）
        """
        dept_id = str(event_data.get("Id", ""))
        logger.info(f"回调事件: 删除部门 id={dept_id}")

        dept = self.dept_model.query.filter(
            self.dept_model.org_id == org.id,
            self.dept_model.external_dept_id == dept_id,
        ).first()

        if not dept:
            logger.warning(f"部门不存在，忽略删除事件: external_dept_id={dept_id}")
            return

        # 1. 子部门上移到父部门（而非变成孤儿）
        children = self.dept_model.query.filter(
            self.dept_model.parent_id == dept.id,
        ).all()
        for child in children:
            child.parent_id = dept.parent_id
            child.update_path_and_level()
            child.save(commit=True)

        # 2. 清理员工-部门关联
        # synchronize_session=False：批量删除后不让 session 标记已加载的关联对象为已删除，
        # 避免随后 dept.save() 的级联保存碰到已删除实例而报错。
        self.emp_dept_rel_model.query.filter(
            self.emp_dept_rel_model.dept_id == dept.id,
        ).delete(synchronize_session=False)

        # 3. 清理部门负责人关联
        if self.dept_leader_model is not None:
            self.dept_leader_model.query.filter(
                self.dept_leader_model.dept_id == dept.id,
            ).delete(synchronize_session=False)
        dept.primary_leader_id = None

        # 4. 软删除部门
        dept.deleted_at = datetime.now()
        internal_dept_id = dept.id
        dept.save(commit=True)
        # 软删除后框架会把实例当作已删除，不能再读属性，日志用之前取到的 ID
        logger.info(f"部门已软删除: external_dept_id={dept_id}, id={internal_dept_id}")

    def handle_create_user(self, org, event_data: Dict[str, Any]):
        """处理成员创建事件"""
        user_id = str(event_data.get("UserID", ""))
        name = event_data.get("Name", "")
        logger.info(f"回调事件: 创建成员 [{name}] userid={user_id}")

        # 从企微 API 获取完整成员信息（事件只包含部分字段）
        try:
            user_detail = self.client.get_user(user_id)
        except ValueError:
            logger.error(f"获取新成员详情失败: userid={user_id}")
            return

        data = self._member_data_from_detail(
            user_id, user_detail, fallback_name=name,
        )

        # 创建员工 + 组织关联
        employee = self._create_employee_from_external(org, data)

        # 创建部门关联
        self._sync_single_employee_dept_rels(org, employee, data)

    def handle_update_user(self, org, event_data: Dict[str, Any]):
        """处理成员更新事件"""
        user_id = str(event_data.get("UserID", ""))
        logger.info(f"回调事件: 更新成员 userid={user_id}")

        # 查找已有员工
        rel = self.emp_org_rel_model.query.filter(
            self.emp_org_rel_model.org_id == org.id,
            self.emp_org_rel_model.external_user_id == user_id,
        ).first()

        if not rel:
            logger.warning(f"成员不存在，尝试作为新成员创建: userid={user_id}")
            self.handle_create_user(org, event_data)
            return

        employee = self.employee_model.get(rel.employee_id)
        if not employee:
            logger.error(f"员工记录丢失: employee_id={rel.employee_id}")
            return

        # 从企微 API 获取完整信息
        try:
            user_detail = self.client.get_user(user_id)
        except ValueError:
            logger.error(f"获取成员详情失败: userid={user_id}")
            return

        data = self._member_data_from_detail(user_id, user_detail)

        # 更新员工 + 组织关联
        self._update_employee_from_external(employee, rel, data)

        # 更新部门关联
        self._sync_single_employee_dept_rels(org, employee, data)

    def handle_delete_user(self, org, event_data: Dict[str, Any]):
        """处理成员删除事件

        标记为离职（RESIGNED）、清理部门关联、禁用关联的 User 账号。
        """
        user_id = str(event_data.get("UserID", ""))
        logger.info(f"回调事件: 删除成员 userid={user_id}")

        rel = self.emp_org_rel_model.query.filter(
            self.emp_org_rel_model.org_id == org.id,
            self.emp_org_rel_model.external_user_id == user_id,
        ).first()

        if not rel:
            logger.warning(f"成员不存在，忽略删除事件: userid={user_id}")
            return

        # 标记离职
        rel.status = EmployeeStatus.RESIGNED.value
        rel.save(commit=True)

        # 清理部门关联
        self.emp_dept_rel_model.query.filter(
            self.emp_dept_rel_model.employee_id == rel.employee_id,
        ).delete()

        # 禁用关联的 User 账号
        employee = self.employee_model.get(rel.employee_id)
        if employee:
            self._on_employee_mark_resigned(employee, rel)

        logger.info(f"成员已标记离职: userid={user_id}, employee_id={rel.employee_id}")

    def refresh_user_from_wecom(self, org, user_id: str) -> None:
        """从企业微信读取一名成员，并按读取结果更新本组织的员工。

        读到成员时，同步员工、部门和雇佣状态。状态 5（已离职）时停用关联用户。
        企业微信返回成员不存在（errcode 60111）时，按删除成员事件更新本组织：
        雇佣状态改为离职，删除部门任职，停用关联用户。
        其它读取失败原样抛出，不改本地员工。
        """
        user_id = str(user_id or "").strip()
        if not user_id:
            raise ValueError("缺少 userid 参数")
        try:
            detail = self.client.get_user(user_id)
        except ValueError as exc:
            if not _wecom_member_absent(exc):
                raise
            self.handle_delete_user(org, {"UserID": user_id})
            rel = self.emp_org_rel_model.query.filter(
                self.emp_org_rel_model.org_id == org.id,
                self.emp_org_rel_model.external_user_id == user_id,
            ).first()
            if rel is None:
                raise ValueError(
                    f"企业微信没有这个成员，本组织也没有: userid={user_id}"
                ) from exc
            return
        if not isinstance(detail, dict) or not detail:
            raise ValueError(f"获取企业微信成员详情失败: userid={user_id}")
        self.sync_user_by_userid(org, user_id)
        self._apply_pulled_status(org, user_id, detail)

    def _apply_pulled_status(self, org, user_id: str, detail: Dict[str, Any]) -> None:
        """把本次读到的企微成员状态写到组织任职。离职时停用关联用户。"""
        rel = self.emp_org_rel_model.query.filter(
            self.emp_org_rel_model.org_id == org.id,
            self.emp_org_rel_model.external_user_id == user_id,
        ).first()
        if rel is None:
            raise ValueError(f"拉取企业微信成员后未找到组织任职: userid={user_id}")
        try:
            wechat_status = int(detail.get("status") or 1)
        except (TypeError, ValueError):
            wechat_status = 1
        status = self._map_status(wechat_status)
        if rel.status != status:
            rel.status = status
            rel.save(commit=True)
        if status == EmployeeStatus.RESIGNED.value:
            employee = self.employee_model.get(rel.employee_id)
            if employee is not None:
                self._on_employee_mark_resigned(employee, rel)

    def sync_user_by_userid(self, org, user_id: str) -> Dict[str, Any]:
        """按 userid 拉取一名企微成员，同步员工、部门，并绑定系统用户。

        同一组织的全量同步、增量回调和本方法共用一把锁。
        拿不到锁时拒绝本次同步。结束时清掉本实例的部门/员工预拉取缓存。

        Args:
            org: Organization 实例
            user_id: 企业微信 userid

        Returns:
            employee: 员工对象
            is_new_employee: 本次是否新建员工
            account_created: 本次是否新建系统用户
            user_id: 系统用户 ID
            username: 系统用户名

        Raises:
            ValueError: userid 为空、同步锁超时、企微接口失败或账号创建失败
        """
        user_id = str(user_id or "").strip()
        if not user_id:
            raise ValueError("缺少 userid 参数")

        lock = self._get_lock(org.id)
        if not lock.acquire(blocking=True, timeout=60):
            raise ValueError("组织同步正在进行中，请稍后再试")

        try:
            user_detail = self.client.get_user(user_id)
            if not isinstance(user_detail, dict) or not user_detail:
                raise ValueError(f"获取企业微信成员详情失败: userid={user_id}")

            data = self._member_data_from_detail(user_id, user_detail)
            rel = self.emp_org_rel_model.query.filter(
                self.emp_org_rel_model.org_id == org.id,
                self.emp_org_rel_model.external_user_id == user_id,
            ).first()
            employee = self.employee_model.get(rel.employee_id) if rel else None
            if rel is not None and employee is None:
                raise ValueError(f"员工记录丢失: employee_id={rel.employee_id}")
            if rel is not None and employee is not None:
                self._update_employee_from_external(employee, rel, data)
                is_new_employee = False
            else:
                employee = self._create_employee_from_external(org, data)
                is_new_employee = True

            self._sync_single_employee_dept_rels(org, employee, data)
            account_created, bound_user_id, username = self._bind_user_account(employee)
            logger.info(
                f"单成员同步完成: org_id={org.id}, userid={user_id}, "
                f"employee_id={employee.id}, is_new_employee={is_new_employee}, "
                f"account_created={account_created}"
            )
            return {
                "employee": employee,
                "is_new_employee": is_new_employee,
                "account_created": account_created,
                "user_id": bound_user_id,
                "username": username,
            }
        finally:
            self._cached_departments = None
            self._cached_employees = None
            lock.release()

    def _bind_user_account(self, employee):
        """员工没有系统用户时创建账号。已有 user_id 时不重复创建。"""
        bound_user_id = getattr(employee, "user_id", None)
        if not bound_user_id:
            from app.services.employee_app import EmployeeAccountService

            account = EmployeeAccountService(
                employee_model=self.employee_model,
            ).create_account_for_employee(employee_id=employee.id)
            employee.user_id = account["user_id"]
            return True, account["user_id"], account.get("username") or ""

        from app.domain.auth.model.user import User

        user = User.get(bound_user_id)
        username = getattr(user, "username", None) if user is not None else None
        if not username:
            username = str(bound_user_id)
        return False, bound_user_id, username

    def _member_data_from_detail(
        self,
        user_id: str,
        user_detail: Dict[str, Any],
        fallback_name: str = "",
    ) -> Dict[str, Any]:
        """把企微成员详情转成员工同步字典。"""
        return {
            "external_user_id": user_id,
            "name": user_detail.get("name", fallback_name),
            "mobile": normalize_mobile(user_detail),
            "id_card": extract_id_card(user_detail),
            "email": user_detail.get("email"),
            "avatar": user_detail.get("avatar"),
            "gender": user_detail.get("gender", 0),
            "emp_no": user_detail.get("alias"),
            "position": user_detail.get("position"),
            "status": self._map_status(user_detail.get("status", 1)),
            "department_ids": [str(d) for d in user_detail.get("department", [])],
            "main_department": user_detail.get("main_department"),
            "enterprise_wechat_user_id": user_detail.get("userid", None),
        }

    # ==================== 辅助方法 ====================

    @staticmethod
    def _map_status(wechat_status: int) -> int:
        """企微状态码 → YWeb EmployeeStatus

        企微状态: 1=已激活, 2=已禁用, 4=未激活, 5=已离职
        """
        mapping = {
            1: EmployeeStatus.ACTIVE.value,       # 已激活 → 在职
            2: EmployeeStatus.SUSPENDED.value,     # 已禁用 → 停职
            4: EmployeeStatus.PENDING.value,       # 未激活 → 待入职
            5: EmployeeStatus.RESIGNED.value,      # 已离职 → 离职
        }
        return mapping.get(wechat_status, EmployeeStatus.ACTIVE.value)

    def _create_wechat_department(self, org, data: Dict[str, Any]):
        dept = self._create_dept_from_external(org, data)
        # 先用已分配的 ID 生成路径，移动子树时不能使用插入前的临时路径。
        dept.update_path_and_level()
        self._update_single_dept_parent(org, dept)
        dept.save(commit=True)
        return dept

    def _update_single_dept_parent(self, org, dept):
        """按企微父部门建立父子关系，并维护子树路径。"""
        ext_parent_id = dept.external_parent_id
        parent_id = None
        if ext_parent_id:
            parent = self.dept_model.query.filter_by(
                org_id=org.id, external_dept_id=ext_parent_id,
            ).first()
            if parent is None and ext_parent_id == WECHAT_WORK_ROOT_DEPT_ID:
                parent = self._ensure_department_from_wechat(org, ext_parent_id)
            if parent is None:
                dept.update_path_and_level()
                return
            parent_id = parent.id

        if dept.parent_id != parent_id:
            dept.move_to_parent(parent_id)
        else:
            dept.update_path_and_level()

    def _create_employee_from_external(self, org, data: Dict[str, Any]) -> Any:
        # 创建员工
        employee = self.employee_model(
            name=data.get('name', ''),
            mobile=data.get('mobile'),
            id_card=data.get('id_card'),
            email=data.get('email'),
            avatar=data.get('avatar'),
            gender=data.get('gender', 0),
            enterprise_wechat_user_id=data.get('enterprise_wechat_user_id'),
        )
        employee.save(commit=True)
        
        # 尝试转换 userid 为 openid
        enterprise_wechat_user_id = data.get('enterprise_wechat_user_id')
        if enterprise_wechat_user_id:
            try:
                openid = self.client.convert_userid_to_openid(enterprise_wechat_user_id)
                employee.enterprise_wechat_openid = openid
                employee.save(commit=True)
            except Exception as e:
                logger.warning(f"转换 userid 为 openid 失败，将在后续同步时重试: userid={enterprise_wechat_user_id}, {e}")
        
        # 创建员工-组织关联
        rel = self.emp_org_rel_model(
            employee_id=employee.id,
            org_id=org.id,
            status=data.get('status', EmployeeStatus.ACTIVE.value),
            emp_no=data.get('emp_no'),
            position=data.get('position'),
            external_user_id=str(data.get('enterprise_wechat_user_id', '')),
            enterprise_wechat_openid=employee.enterprise_wechat_openid,
        )
        rel.save(commit=True)
        
        return employee
    
    def _update_employee_from_external(self, employee, rel, data: Dict[str, Any]):
        """根据外部数据更新员工，添加 wechat_user_id 和 wechat_openid 字段处理"""
        employee.name = data.get('name', employee.name)
        # 企微未返回敏感字段时保留本地已有值，避免被空值覆盖
        if data.get('mobile'):
            employee.mobile = data['mobile']
        if data.get('id_card'):
            employee.id_card = data['id_card']
        employee.email = data.get('email', employee.email)
        employee.avatar = data.get('avatar', employee.avatar)
        employee.gender = data.get('gender', employee.gender)
        
        # 更新 enterprise_wechat_user_id
        new_wechat_user_id = data.get('enterprise_wechat_user_id')
        if new_wechat_user_id != employee.enterprise_wechat_user_id:
            employee.enterprise_wechat_user_id = new_wechat_user_id
            # 如果 userid 变化，重新转换 openid
            if new_wechat_user_id:
                try:
                    openid = self.client.convert_userid_to_openid(new_wechat_user_id)
                    employee.enterprise_wechat_openid = openid
                except Exception as e:
                    logger.warning(f"转换 userid 为 openid 失败，将在后续同步时重试: userid={new_wechat_user_id}, {e}")
        
        employee.save(commit=True)
        
        if self._cached_employees is not None and "status" in data:
            rel.status = data["status"]
            if rel.status == EmployeeStatus.RESIGNED.value:
                self._on_employee_mark_resigned(employee, rel)
        rel.emp_no = data.get('emp_no', rel.emp_no)
        rel.position = data.get('position', rel.position)
        rel.enterprise_wechat_openid = employee.enterprise_wechat_openid
        rel.save(commit=True)
    
    def _pick_wechat_department(self, payload, external_dept_id: str):
        """从 get_department 的返回值里取出指定部门。

        wechatpy 的 department.get 返回部门列表，测试或其它调用方也可能返回单个字典。
        """
        if isinstance(payload, dict) and "id" in payload:
            items = [payload]
        elif isinstance(payload, dict):
            nested = payload.get("department")
            items = nested if isinstance(nested, list) else []
        elif isinstance(payload, list):
            items = payload
        else:
            items = []
        for item in items:
            if isinstance(item, dict) and str(item.get("id", "")) == external_dept_id:
                return item
        return None

    def _ensure_department_from_wechat(self, org, external_dept_id: str):
        """本地没有该企微部门时，按部门详情补建。失败只记警告。"""
        if not external_dept_id:
            return None
        existing = self.dept_model.query.filter_by(
            org_id=org.id, external_dept_id=external_dept_id,
        ).first()
        if existing is not None:
            return existing
        try:
            dept_id = int(external_dept_id)
        except (TypeError, ValueError):
            logger.warning(
                f"补建部门失败，部门 ID 不是整数，员工同步继续: "
                f"external_dept_id={external_dept_id}"
            )
            return None
        try:
            payload = self.client.get_department(dept_id)
        except Exception as exc:
            logger.warning(
                f"补建部门失败，读取企微部门详情失败，员工同步继续: "
                f"external_dept_id={external_dept_id}, error={exc}"
            )
            return None
        raw = self._pick_wechat_department(payload, external_dept_id)
        if raw is None:
            logger.warning(
                f"补建部门失败，企微返回中没有该部门，员工同步继续: "
                f"external_dept_id={external_dept_id}"
            )
            return None
        data = {
            "external_dept_id": external_dept_id,
            "external_parent_id": _wechat_parent_id(raw.get("parentid")),
            "name": raw.get("name") or external_dept_id,
            "sort_order": raw.get("order", 0),
        }
        try:
            dept = self._create_wechat_department(org, data)
        except Exception as exc:
            logger.warning(
                f"补建部门失败，写入本地部门失败，员工同步继续: "
                f"external_dept_id={external_dept_id}, error={exc}"
            )
            return None
        logger.info(
            f"已补建缺失部门: org_id={org.id}, "
            f"external_dept_id={external_dept_id}, name={data['name']}"
        )
        return dept

    def _sync_single_employee_dept_rels(
        self, org, employee, data: Dict[str, Any]
    ):
        """同步单个员工的部门关联关系。

        成员所属部门在本地不存在时，先按企微部门详情补建再关联。
        补建失败只记警告，不中断员工和系统用户创建。
        """
        ext_dept_ids = [str(item) for item in data.get("department_ids", []) if str(item)]
        main_dept_id = data.get("main_department")

        # 建立外部部门ID → 内部部门ID 的映射
        depts = self.dept_model.query.filter(
            self.dept_model.org_id == org.id,
        ).all()
        ext_to_dept_id = {
            str(d.external_dept_id): d.id for d in depts if d.external_dept_id
        }
        for ext_id in ext_dept_ids:
            if ext_id in ext_to_dept_id:
                continue
            created = self._ensure_department_from_wechat(org, ext_id)
            if created is None or getattr(created, "id", None) is None:
                continue
            ext_to_dept_id[str(getattr(created, "external_dept_id", None) or ext_id)] = created.id

        target_dept_ids = {
            ext_to_dept_id[eid] for eid in ext_dept_ids
            if eid in ext_to_dept_id
        }

        # 获取现有关联
        existing_rels = self.emp_dept_rel_model.query.filter(
            self.emp_dept_rel_model.employee_id == employee.id,
        ).all()
        current_dept_ids = {r.dept_id for r in existing_rels}

        # 添加新关联
        for dept_id in target_dept_ids - current_dept_ids:
            ext_dept_id = next(
                (k for k, v in ext_to_dept_id.items() if v == dept_id), None
            )
            rel = self.emp_dept_rel_model(
                employee_id=employee.id,
                dept_id=dept_id,
                external_dept_id=ext_dept_id,
            )
            rel.save(commit=True)

        # 删除多余关联
        for dept_id in current_dept_ids - target_dept_ids:
            self.emp_dept_rel_model.query.filter(
                self.emp_dept_rel_model.employee_id == employee.id,
                self.emp_dept_rel_model.dept_id == dept_id,
            ).delete()

        # 设置主部门（优先使用企业微信返回的 main_department）
        if target_dept_ids:
            # 尝试使用企业微信返回的主部门
            primary_dept_id = None
            if main_dept_id:
                main_dept_id_str = str(main_dept_id)
                if main_dept_id_str in ext_to_dept_id:
                    primary_dept_id = ext_to_dept_id[main_dept_id_str]
            
            # 如果没有主部门或主部门不存在，使用第一个部门
            if primary_dept_id is None and target_dept_ids:
                primary_dept_id = min(target_dept_ids)
            
            if primary_dept_id and employee.primary_dept_id != primary_dept_id:
                employee.primary_dept_id = primary_dept_id
                employee.save(commit=True)

    # ==================== 全量同步：主部门与部门负责人 ====================

    def sync_employee_dept_relations(self, org) -> SyncResult:
        """全量同步最后一步：员工-部门关系，并补齐主部门与部门负责人。

        基类只维护任职关系。企业微信返回的 main_department（主部门）和
        department_leader（部门负责人）在本方法里补写，失败只记错误不中断同步。
        """
        result = super().sync_employee_dept_relations(org)
        try:
            self._apply_primary_departments(org)
        except Exception as exc:
            logger.error(f"同步员工主部门失败: org_id={org.id}, {exc}")
            result.add_error(f"同步员工主部门失败: {exc}")
        try:
            self._apply_department_leaders(org)
        except Exception as exc:
            logger.error(f"同步部门负责人失败: org_id={org.id}, {exc}")
            result.add_error(f"同步部门负责人失败: {exc}")
        return result

    def _apply_primary_departments(self, org) -> None:
        """按企微 main_department 写员工主部门。

        main_department 缺失或不在可见范围内时，保留已有的有效主部门；
        已有主部门已不属于该员工的任职部门时，退回最小部门 ID。
        """
        employees = self._cached_employees or []
        if not employees:
            return

        ext_to_dept_id = self._external_dept_map(org)
        rels = self.emp_org_rel_model.query.filter(
            self.emp_org_rel_model.org_id == org.id
        ).all()
        ext_to_employee_id = {
            str(r.external_user_id): r.employee_id
            for r in rels if r.external_user_id
        }

        for emp_data in employees:
            ext_user_id = str(emp_data.get("external_user_id") or "")
            employee_id = ext_to_employee_id.get(ext_user_id)
            if not employee_id:
                continue

            employee = self.employee_model.get(employee_id)
            if employee is None:
                continue

            department_ids = [
                ext_to_dept_id[str(ext_id)]
                for ext_id in emp_data.get("department_ids") or []
                if str(ext_id) in ext_to_dept_id
            ]

            primary_dept_id = None
            main_dept_id = emp_data.get("main_department")
            if main_dept_id is not None:
                primary_dept_id = ext_to_dept_id.get(str(main_dept_id))
            if primary_dept_id is None:
                current = getattr(employee, "primary_dept_id", None)
                if current in department_ids or not department_ids:
                    continue
                primary_dept_id = min(department_ids)

            if getattr(employee, "primary_dept_id", None) != primary_dept_id:
                employee.primary_dept_id = primary_dept_id
                employee.save(commit=True)

    @tm.transactional()
    def _apply_department_leaders(self, org) -> None:
        """按企微 department_leader 写部门负责人。

        企微只给负责人列表，不区分主负责人；这里取第一个可解析的负责人
        写 Department.primary_leader_id。企微未返回该字段的部门跳过。
        """
        if self.dept_leader_model is None:
            logger.warning("未配置部门负责人模型，跳过部门负责人同步")
            return

        departments = self._cached_departments
        if departments is None:
            departments = self.fetch_departments(org)

        depts = self.dept_model.query.filter(
            self.dept_model.org_id == org.id
        ).all()
        dept_by_ext = {
            str(d.external_dept_id): d for d in depts if d.external_dept_id
        }
        rels = self.emp_org_rel_model.query.filter(
            self.emp_org_rel_model.org_id == org.id
        ).all()
        ext_to_employee_id = {
            str(r.external_user_id): r.employee_id
            for r in rels if r.external_user_id
        }

        for data in departments:
            dept = dept_by_ext.get(str(data.get("external_dept_id") or ""))
            leader_userids = data.get("department_leader")
            if dept is None or leader_userids is None:
                continue

            employee_ids: List[int] = []
            for userid in leader_userids:
                employee_id = ext_to_employee_id.get(str(userid))
                if self._strict_refresh and not employee_id:
                    raise ValueError(f"部门 {dept.id} 的负责人缺少员工记录")
                if employee_id and employee_id not in employee_ids:
                    employee_ids.append(employee_id)
            self._save_department_leaders(dept, employee_ids)

    def _save_department_leaders(self, dept, employee_ids: List[int]) -> None:
        """把某个部门的负责人写成 DepartmentLeader 关联，并更新主负责人。"""
        leader_model = self.dept_leader_model
        relations = leader_model.query.filter(leader_model.dept_id == dept.id)
        current = {row.employee_id: row for row in relations.all()}

        for index, employee_id in enumerate(employee_ids):
            row = current.pop(employee_id, None)
            if row is None:
                leader_model(
                    dept_id=dept.id,
                    employee_id=employee_id,
                    sort_order=index,
                ).save()
            elif getattr(row, "sort_order", None) != index:
                row.sort_order = index

        if current:
            stale_ids = [row.id for row in current.values()]
            relations.filter(leader_model.id.in_(stale_ids)).delete()

        # 部门已由当前 Session 跟踪，直接修改字段可避免级联保存刚删除的关联。
        primary_leader_id = employee_ids[0] if employee_ids else None
        if getattr(dept, "primary_leader_id", None) != primary_leader_id:
            dept.primary_leader_id = primary_leader_id

    def _external_dept_map(self, org) -> Dict[str, int]:
        """外部部门 ID → 本地部门 ID。"""
        depts = self.dept_model.query.filter(
            self.dept_model.org_id == org.id
        ).all()
        return {
            str(d.external_dept_id): d.id
            for d in depts if d.external_dept_id
        }

    # ==================== 生命周期钩子 ====================

    def _on_employee_mark_resigned(self, employee, rel):
        """员工标记离职时：同时禁用关联的 User 账号

        恢复（员工重新出现在企微通讯录）时，仅恢复员工状态，
        User 账号需要管理员手工启用。
        """
        user_id = getattr(employee, 'user_id', None)
        if not user_id:
            return

        from app.models_registry import User
        user = User.get(user_id)
        if user and user.is_active:
            user.is_active = False
            user.save(commit=True)
            logger.info(
                f"员工离职，已禁用关联用户账号: "
                f"employee_id={employee.id}, user_id={user_id}, "
                f"username={user.username}"
            )
