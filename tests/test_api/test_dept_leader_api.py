"""部门负责人接口测试（编辑部门弹窗）。"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from yweb.orm import BaseModel, init_database
from yweb.organization import (
    EmployeeStatus,
    ExternalSource,
    create_org_service,
)
from yweb.organization.api import create_org_router

from app.api.v1.dept_leader import create_dept_leader_router
from app.models_registry import ensure_dynamic_models
from app.services.dept_leader_app import build_department_tree_node


@pytest.fixture()
def env():
    engine, _ = init_database("sqlite:///:memory:")
    registry = ensure_dynamic_models()
    BaseModel.metadata.create_all(bind=engine)

    org_models = registry.org_models
    organization = org_models.Organization(
        name="测试公司",
        code="dept-leader",
        is_active=True,
        external_source=ExternalSource.NONE.value,
    )
    organization.save(commit=True)

    dept = org_models.Department(
        name="研发部",
        org_id=organization.id,
        level=1,
        sort_order=0,
        is_active=True,
    )
    dept.save(commit=True)

    other_dept = org_models.Department(
        name="市场部",
        org_id=organization.id,
        level=1,
        sort_order=0,
        is_active=True,
    )
    other_dept.save(commit=True)

    employees = {}
    for name, status in (("张三", EmployeeStatus.ACTIVE.value),
                         ("李四", EmployeeStatus.PROBATION.value),
                         ("王五", EmployeeStatus.RESIGNED.value)):
        employee = org_models.Employee(name=name)
        employee.save(commit=True)
        org_models.EmployeeOrgRel(
            employee_id=employee.id,
            org_id=organization.id,
            status=status,
            position="工程师",
            emp_no=f"E{employee.id}",
        ).save(commit=True)
        employees[name] = employee

    app = FastAPI()
    app.include_router(
        create_dept_leader_router(org_models), prefix="/api/v1"
    )
    client = TestClient(app)
    try:
        yield SimpleEnv(org_models, organization, dept, other_dept, employees, client)
    finally:
        engine.dispose()


class SimpleEnv:
    def __init__(self, org_models, organization, dept, other_dept, employees, client):
        self.org_models = org_models
        self.organization = organization
        self.dept = dept
        self.other_dept = other_dept
        self.employees = employees
        self.client = client


def _set_leaders(client, dept_id, employee_ids, primary=None):
    return client.post(
        "/api/v1/org/dept/leaders/set",
        json={
            "dept_id": dept_id,
            "employee_ids": employee_ids,
            "primary_employee_id": primary,
        },
    )


def test_set_and_list_leaders_keeps_order_and_primary(env):
    """保存负责人后按顺序返回，主负责人按传参标记。"""
    zhangsan = env.employees["张三"].id
    lisi = env.employees["李四"].id

    response = _set_leaders(env.client, env.dept.id, [zhangsan, lisi], primary=lisi)
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    leaders = payload["data"]
    assert [item["employee_id"] for item in leaders] == [zhangsan, lisi]
    assert [item["is_primary"] for item in leaders] == [False, True]
    assert leaders[0]["employee_name"] == "张三"
    assert leaders[0]["sort_order"] == 0
    assert leaders[1]["sort_order"] == 1

    saved = env.org_models.Department.get(env.dept.id)
    assert saved.primary_leader_id == lisi

    listed = env.client.get(
        "/api/v1/org/dept/leaders", params={"dept_id": env.dept.id}
    ).json()
    assert [item["employee_id"] for item in listed["data"]] == [zhangsan, lisi]


def test_set_leaders_replaces_previous_set(env):
    """整体保存：移除的人删除关联，重新排序。"""
    zhangsan = env.employees["张三"].id
    lisi = env.employees["李四"].id
    assert _set_leaders(env.client, env.dept.id, [zhangsan, lisi]).status_code == 200

    response = _set_leaders(env.client, env.dept.id, [lisi], primary=lisi)
    assert response.status_code == 200
    leaders = response.json()["data"]
    assert [item["employee_id"] for item in leaders] == [lisi]
    assert leaders[0]["is_primary"] is True

    rows = env.org_models.DepartmentLeader.query.filter(
        env.org_models.DepartmentLeader.dept_id == env.dept.id
    ).all()
    assert [row.employee_id for row in rows] == [lisi]
    assert env.org_models.Department.get(env.dept.id).primary_leader_id == lisi


def test_clear_leaders(env):
    """传空列表清空负责人和主负责人。"""
    zhangsan = env.employees["张三"].id
    assert _set_leaders(env.client, env.dept.id, [zhangsan]).status_code == 200

    response = _set_leaders(env.client, env.dept.id, [])
    assert response.status_code == 200
    assert response.json()["data"] == []
    assert env.org_models.DepartmentLeader.query.filter(
        env.org_models.DepartmentLeader.dept_id == env.dept.id
    ).count() == 0
    assert env.org_models.Department.get(env.dept.id).primary_leader_id is None


def test_candidates_exclude_resigned_and_include_position(env):
    """候选是本组织未离职员工，带岗位信息。"""
    response = env.client.get(
        "/api/v1/org/dept/leader-candidates",
        params={"dept_id": env.dept.id},
    )
    assert response.status_code == 200
    candidates = response.json()["data"]
    names = [item["name"] for item in candidates]
    assert "张三" in names and "李四" in names
    assert "王五" not in names
    zhangsan = next(item for item in candidates if item["name"] == "张三")
    assert zhangsan["position"] == "工程师"


def test_set_leaders_rejects_unknown_employee_and_bad_primary(env):
    """员工不存在或主负责人不在列表时返回 400。"""
    zhangsan = env.employees["张三"].id

    missing = _set_leaders(env.client, env.dept.id, [999999])
    assert missing.status_code == 400
    assert "员工不存在" in missing.json()["message"]

    bad_primary = _set_leaders(env.client, env.dept.id, [zhangsan], primary=999999)
    assert bad_primary.status_code == 400
    assert "主负责人" in bad_primary.json()["message"]


def test_leaders_reject_missing_department(env):
    """部门不存在时返回 400。"""
    response = env.client.get(
        "/api/v1/org/dept/leaders", params={"dept_id": 999999}
    )
    assert response.status_code == 400
    assert "部门不存在" in response.json()["message"]


def test_department_tree_includes_leaders(env):
    """部门树接口直接带出负责人，前端编辑弹窗无需再请求 /leaders。"""
    org_models = env.org_models
    zhangsan = env.employees["张三"].id
    lisi = env.employees["李四"].id
    assert _set_leaders(env.client, env.dept.id, [zhangsan, lisi], primary=lisi).status_code == 200

    router = create_org_router(
        org_model=org_models.Organization,
        dept_model=org_models.Department,
        employee_model=org_models.Employee,
        emp_org_rel_model=org_models.EmployeeOrgRel,
        emp_dept_rel_model=org_models.EmployeeDeptRel,
        dept_leader_model=org_models.DepartmentLeader,
        org_service=create_org_service(org_models),
        prefix="",
        tree_node_builder=lambda dept, data: build_department_tree_node(
            org_models, dept, data
        ),
    )
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/org")
    client = TestClient(app)

    response = client.get(
        "/api/v1/org/dept/tree",
        params={"org_id": env.organization.id, "include": "employee_count"},
    )
    assert response.status_code == 200
    tree = response.json()["data"]
    node = next(item for item in tree if item["id"] == env.dept.id)
    assert [leader["employee_id"] for leader in node["leaders"]] == [zhangsan, lisi]
    assert [leader["employee_name"] for leader in node["leaders"]] == ["张三", "李四"]
    assert node["primary_leader_id"] == lisi
    assert node["primary_leader_name"] == "李四"
    assert "employee_count" in node
