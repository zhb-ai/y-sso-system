"""部门负责人的读取与整体保存。

组织架构页「编辑部门」弹窗通过本模块查看和替换某部门的负责人。
企业微信全量同步写入的 sys_department_leader 与 department.primary_leader_id
在这里以同样的方式维护，保证两边读写一致。
"""

from typing import Any, Dict, List, Optional

from yweb.organization import EmployeeStatus


def list_department_leaders(org_models, dept_id: int) -> List[Dict[str, Any]]:
    """返回部门负责人列表，按排序号升序。"""
    dept = _get_department(org_models, dept_id)
    return _leaders_of_dept(org_models, dept)


def build_department_tree_node(org_models, dept, data: Dict[str, Any]) -> Dict[str, Any]:
    """部门树节点：基础字段 + 员工数 + 负责人。

    作为 yweb create_org_router 的 tree_node_builder 使用，让部门树接口
    一次返回负责人，前端编辑弹窗不必再单独请求 /org/dept/leaders。
    """
    node = dict(data)
    node["children"] = []
    if hasattr(dept, "employee_dept_rels"):
        node["employee_count"] = len(dept.employee_dept_rels)
    else:
        node["employee_count"] = 0

    leaders = _leaders_of_dept(org_models, dept)
    node["leaders"] = leaders
    node["primary_leader_id"] = dept.primary_leader_id
    node["primary_leader_name"] = next(
        (item["employee_name"] for item in leaders if item["is_primary"]),
        None,
    )
    return node


def list_leader_candidates(org_models, dept_id: int) -> List[Dict[str, Any]]:
    """返回该组织未离职员工，作为负责人候选。"""
    dept = _get_department(org_models, dept_id)
    rel_model = org_models.EmployeeOrgRel
    rels = [
        rel for rel in rel_model.query.filter(rel_model.org_id == dept.org_id).all()
        if rel.status != EmployeeStatus.RESIGNED.value
    ]
    rels.sort(key=lambda rel: rel.employee_id)

    employee_model = org_models.Employee
    employee_ids = [rel.employee_id for rel in rels]
    employees = {
        employee.id: employee
        for employee in (
            employee_model.query.filter(employee_model.id.in_(employee_ids)).all()
            if employee_ids else []
        )
    }

    candidates = []
    for rel in rels:
        employee = employees.get(rel.employee_id)
        if employee is None:
            continue
        candidates.append({
            "employee_id": employee.id,
            "name": employee.name or "",
            "position": getattr(rel, "position", None),
            "emp_no": getattr(rel, "emp_no", None),
        })
    return candidates


def set_department_leaders(
    org_models,
    dept_id: int,
    employee_ids: List[int],
    primary_employee_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """整体替换部门负责人。

    employee_ids 的顺序即负责人排序；primary_employee_id 为空时取第一位。
    列表为空表示清空该部门负责人。
    """
    dept = _get_department(org_models, dept_id)
    target_ids = _normalize_employee_ids(employee_ids)

    employee_model = org_models.Employee
    missing = [
        employee_id for employee_id in target_ids
        if employee_model.get(employee_id) is None
    ]
    if missing:
        raise ValueError(
            f"员工不存在: {', '.join(str(item) for item in missing)}"
        )

    if primary_employee_id is not None:
        primary_employee_id = int(primary_employee_id)
        if primary_employee_id not in target_ids:
            raise ValueError("主负责人必须是负责人之一")

    leader_model = org_models.DepartmentLeader
    existing = {
        row.employee_id: row
        for row in leader_model.query.filter(leader_model.dept_id == dept.id).all()
    }

    for index, employee_id in enumerate(target_ids):
        row = existing.pop(employee_id, None)
        if row is None:
            leader_model(
                dept_id=dept.id,
                employee_id=employee_id,
                sort_order=index,
            ).save(commit=True)
        elif getattr(row, "sort_order", None) != index:
            row.sort_order = index
            row.save(commit=True)

    for row in existing.values():
        # synchronize_session=False：避免随后的 dept.save() 级联碰到已删除实例
        leader_model.query.filter(
            leader_model.id == row.id
        ).delete(synchronize_session=False)

    primary_leader_id = (
        primary_employee_id if primary_employee_id is not None
        else (target_ids[0] if target_ids else None)
    )
    if dept.primary_leader_id != primary_leader_id:
        dept.primary_leader_id = primary_leader_id
        dept.save(commit=True)

    return list_department_leaders(org_models, dept.id)


def _normalize_employee_ids(employee_ids) -> List[int]:
    """转成去重后的整数列表，保持传入顺序。"""
    result: List[int] = []
    for employee_id in employee_ids or []:
        try:
            employee_id = int(employee_id)
        except (TypeError, ValueError):
            raise ValueError(f"员工 ID 不是有效整数: {employee_id}")
        if employee_id not in result:
            result.append(employee_id)
    return result


def _leaders_of_dept(org_models, dept) -> List[Dict[str, Any]]:
    """按排序号返回部门负责人，employee_name 一并带出。"""
    leader_model = org_models.DepartmentLeader
    rows = leader_model.query.filter(
        leader_model.dept_id == dept.id
    ).order_by(leader_model.sort_order, leader_model.id).all()
    if not rows:
        return []

    employee_model = org_models.Employee
    employee_ids = [row.employee_id for row in rows]
    employees = {
        employee.id: employee
        for employee in employee_model.query.filter(
            employee_model.id.in_(employee_ids)
        ).all()
    }

    leaders = []
    for row in rows:
        employee = employees.get(row.employee_id)
        leaders.append({
            "employee_id": row.employee_id,
            "employee_name": getattr(employee, "name", None) if employee else None,
            "sort_order": row.sort_order,
            "is_primary": dept.primary_leader_id == row.employee_id,
        })
    return leaders


def _get_department(org_models, dept_id: int):
    dept = org_models.Department.get(int(dept_id))
    if dept is None:
        raise ValueError(f"部门不存在: {dept_id}")
    return dept
