"""全量通讯录同步：员工主部门、多部门与部门负责人。"""

import pytest
from sqlalchemy import text
from yweb.orm import BaseModel, init_database
from yweb.organization import ExternalSource

from app.domain.wechat_work.sync_service import WechatWorkSyncService
from app.models_registry import ensure_dynamic_models


class FakeWechatClient:
    """按部门返回成员，模拟企业微信通讯录接口。"""

    def __init__(self, departments, users_by_dept):
        self.departments = departments
        self.users_by_dept = users_by_dept
        self.detail_calls = []
        self.member_calls = []
        self.leader_by_dept = {}

    def get_departments(self, dept_id=None):
        return [dict(dept) for dept in self.departments]

    def get_department_users(self, dept_id):
        self.member_calls.append(dept_id)
        return [dict(user) for user in self.users_by_dept.get(int(dept_id), [])]

    def get_department_detail(self, dept_id):
        self.detail_calls.append(int(dept_id))
        for dept in self.departments:
            if int(dept["id"]) == int(dept_id):
                payload = dict(dept)
                if int(dept_id) in self.leader_by_dept:
                    payload["department_leader"] = self.leader_by_dept[int(dept_id)]
                return payload
        raise ValueError(f"部门不存在: {dept_id}")

    def convert_userid_to_openid(self, userid):
        return f"openid-{userid}"


def _departments_with_leaders():
    return [
        {"id": 1, "name": "根部门", "parentid": 0},
        {
            "id": 2,
            "name": "研发部",
            "parentid": 1,
            "order": 1,
            "department_leader": ["lisi"],
        },
        {
            "id": 3,
            "name": "测试组",
            "parentid": 1,
            "order": 2,
            "department_leader": ["zhangsan"],
        },
        {"id": 4, "name": "平台组", "parentid": 1, "order": 3, "department_leader": []},
    ]


def _users():
    return {
        "lisi": {
            "userid": "lisi",
            "name": "李四",
            "department": [2],
            "main_department": 2,
            "status": 1,
        },
        "zhangsan": {
            "userid": "zhangsan",
            "name": "张三",
            "department": [1, 2, 3],
            "main_department": 3,
            "status": 1,
        },
        "wangwu": {
            "userid": "wangwu",
            "name": "王五",
            "department": [2, 3],
            "main_department": 3,
            "status": 1,
        },
    }


def _users_by_dept(users):
    return {
        1: [users["zhangsan"]],
        2: [users["lisi"], users["zhangsan"], users["wangwu"]],
        3: [users["zhangsan"], users["wangwu"]],
        4: [],
    }


@pytest.fixture()
def env():
    """内存库 + 一个已绑定企业微信的组织。"""
    engine, _ = init_database("sqlite:///:memory:")
    registry = ensure_dynamic_models()
    BaseModel.metadata.create_all(bind=engine)

    org_models = registry.org_models
    organization = org_models.Organization(
        name="测试公司",
        code="wecom-full-sync",
        is_active=True,
        external_source=ExternalSource.WECHAT_WORK.value,
        external_corp_id="ww-test",
    )
    organization.add(True)
    try:
        yield org_models, organization, engine
    finally:
        engine.dispose()


def _employee_by_userid(org_models):
    employees = {}
    for rel in org_models.EmployeeOrgRel.query.all():
        employees[rel.external_user_id] = org_models.Employee.get(rel.employee_id)
    return employees


def _dept_by_ext_id(org_models):
    return {
        dept.external_dept_id: dept
        for dept in org_models.Department.query.all()
        if dept.external_dept_id
    }


class TestWechatWorkFullSyncOrgInfo:
    """同步通讯录按钮的后端全量同步：主部门、多部门、部门负责人。"""

    def test_full_sync_writes_primary_departments_and_leaders(self, env):
        """主部门按 main_department 写入，多部门全部建关系，负责人写关联与主负责人。"""
        org_models, org, _engine = env
        client = FakeWechatClient(_departments_with_leaders(), _users_by_dept(_users()))
        service = WechatWorkSyncService(client, org_models)

        result = service.sync_from_external(org.id)

        assert result.success, result.errors
        assert client.member_calls == [1, 2, 3, 4]
        depts = _dept_by_ext_id(org_models)
        employees = _employee_by_userid(org_models)

        assert employees["lisi"].primary_dept_id == depts["2"].id
        assert employees["zhangsan"].primary_dept_id == depts["3"].id
        assert employees["wangwu"].primary_dept_id == depts["3"].id

        rels = {}
        for rel in org_models.EmployeeDeptRel.query.all():
            rels.setdefault(rel.employee_id, set()).add(rel.dept_id)
        assert rels[employees["zhangsan"].id] == {
            depts["1"].id, depts["2"].id, depts["3"].id,
        }
        assert rels[employees["wangwu"].id] == {depts["2"].id, depts["3"].id}
        assert rels[employees["lisi"].id] == {depts["2"].id}

        leader_pairs = {
            (row.dept_id, row.employee_id)
            for row in org_models.DepartmentLeader.query.all()
        }
        assert leader_pairs == {
            (depts["2"].id, employees["lisi"].id),
            (depts["3"].id, employees["zhangsan"].id),
        }
        assert depts["2"].primary_leader_id == employees["lisi"].id
        assert depts["3"].primary_leader_id == employees["zhangsan"].id
        assert depts["4"].primary_leader_id is None

    def test_resync_inserts_wechat_root_above_existing_subtree(self, env):
        """旧数据只有直属部门，重新同步后保留部门 ID 并补全整棵子树的路径。"""
        org_models, org, _engine = env
        existing = org_models.Department(org_id=org.id, name="采购部", external_dept_id="2")
        existing.save(commit=True)
        existing.update_path_and_level()
        child = org_models.Department(
            org_id=org.id, name="采购组", external_dept_id="3", parent_id=existing.id,
        )
        child.save(commit=True)
        child.update_path_and_level()
        child.save(commit=True)
        original_ids = (existing.id, child.id)
        removed = org_models.Department(org_id=org.id, name="旧部门", external_dept_id="4")
        removed.save(commit=True)

        departments = [
            {"id": 3, "name": "采购组", "parentid": 2},
            {"id": 2, "name": "采购部", "parentid": "1"},
            {"id": 1, "name": "洋帆", "parentid": "0"},
        ]
        root_member = {
            "userid": "root-member", "name": "直属员工", "department": [1],
            "main_department": 1,
        }
        client = FakeWechatClient(departments, {1: [root_member]})
        service = WechatWorkSyncService(client, org_models)

        result = service.sync_from_external(org.id)
        assert result.success, result.errors
        assert result.deleted_count == 1
        depts = _dept_by_ext_id(org_models)
        assert "4" not in depts
        root = depts["1"]
        root_id = root.id
        assert root.name == "洋帆"
        assert root.parent_id is None
        assert root.external_parent_id is None
        assert root.path == f"/{root_id}/"
        assert root.level == 1
        assert (depts["2"].id, depts["3"].id) == original_ids
        assert depts["2"].parent_id == root_id
        assert depts["2"].external_parent_id == "1"
        assert depts["3"].parent_id == depts["2"].id
        assert depts["3"].path == f"/{root_id}/{depts['2'].id}/{depts['3'].id}/"
        assert depts["3"].level == 3
        assert [dept.id for dept in root.get_descendants()] == list(original_ids)

        employee = _employee_by_userid(org_models)["root-member"]
        assert employee.primary_dept_id == root_id
        assert [rel.dept_id for rel in org_models.EmployeeDeptRel.query.all()] == [root_id]

        result = service.sync_from_external(org.id)
        assert result.success, result.errors
        assert result.created_count == 0
        assert _dept_by_ext_id(org_models)["1"].id == root_id

    def test_department_events_keep_root_as_parent(self, env):
        org_models, org, _engine = env
        service = WechatWorkSyncService(FakeWechatClient([], {}), org_models)
        service.handle_create_department(org, {"Id": "1", "Name": "洋帆", "ParentId": "0"})
        service.handle_create_department(org, {"Id": "2", "Name": "采购部", "ParentId": "1"})
        service.handle_create_department(org, {"Id": "3", "Name": "采购组", "ParentId": "2"})
        service.handle_update_department(org, {"Id": "3", "ParentId": "1"})

        depts = _dept_by_ext_id(org_models)
        root = depts["1"]
        assert root.parent_id is None
        assert depts["2"].parent_id == root.id
        assert depts["3"].parent_id == root.id
        assert depts["3"].external_parent_id == "1"
        assert depts["3"].path == f"/{root.id}/{depts['3'].id}/"

    def test_resync_replaces_stale_department_leaders(self, env):
        """负责人变化后再次同步：旧负责人关联删除，主负责人跟着更新。"""
        org_models, org, _engine = env
        users = _users()
        departments = _departments_with_leaders()
        client = FakeWechatClient(departments, _users_by_dept(users))
        assert WechatWorkSyncService(client, org_models).sync_from_external(org.id).success

        depts = _dept_by_ext_id(org_models)
        employees = _employee_by_userid(org_models)

        departments[1]["department_leader"] = ["wangwu"]
        result = WechatWorkSyncService(client, org_models).sync_from_external(org.id)

        assert result.success, result.errors
        rows = org_models.DepartmentLeader.query.filter(
            org_models.DepartmentLeader.dept_id == depts["2"].id
        ).all()
        assert [row.employee_id for row in rows] == [employees["wangwu"].id]
        assert org_models.Department.get(depts["2"].id).primary_leader_id == employees["wangwu"].id

    def test_resync_clears_removed_leader_assignments(self, env):
        """清空负责人及移除次要负责人后，关联和主负责人均已提交。"""
        org_models, org, _engine = env
        org_id = org.id
        departments = _departments_with_leaders()
        departments[2]["department_leader"] = ["zhangsan", "wangwu"]
        client = FakeWechatClient(departments, _users_by_dept(_users()))
        service = WechatWorkSyncService(client, org_models)
        first_result = service.sync_from_external(org_id)
        assert first_result.success, first_result.errors

        departments[1]["department_leader"] = []
        departments[2]["department_leader"] = ["zhangsan"]
        result = service.sync_from_external(org_id)
        assert result.success, result.errors

        org_models.Department.query.session.rollback()
        depts = _dept_by_ext_id(org_models)
        employee_id = _employee_by_userid(org_models)["zhangsan"].id
        assert depts["2"].primary_leader_id is None
        assert depts["2"].department_leader_rels == []
        assert depts["3"].primary_leader_id == employee_id
        assert [row.employee_id for row in depts["3"].department_leader_rels] == [employee_id]

    def test_department_leader_falls_back_to_department_detail(self, env):
        """部门列表不返回负责人字段时，按部门详情补取。"""
        org_models, org, _engine = env
        departments = _departments_with_leaders()
        leader_by_dept = {
            dept["id"]: dept.get("department_leader", []) for dept in departments
        }
        for dept in departments:
            dept.pop("department_leader", None)
        client = FakeWechatClient(departments, _users_by_dept(_users()))
        client.leader_by_dept = leader_by_dept
        service = WechatWorkSyncService(client, org_models)

        result = service.sync_from_external(org.id)

        assert result.success, result.errors
        assert client.detail_calls == [1, 2, 3, 4]
        depts = _dept_by_ext_id(org_models)
        assert depts["2"].primary_leader_id is not None
        assert org_models.DepartmentLeader.query.count() == 2

    def test_delete_department_clears_leaders(self, env):
        """删除部门回调同时清掉负责人关联和主负责人。"""
        org_models, org, engine = env
        client = FakeWechatClient(_departments_with_leaders(), _users_by_dept(_users()))
        service = WechatWorkSyncService(client, org_models)
        assert service.sync_from_external(org.id).success

        depts = _dept_by_ext_id(org_models)
        dept_id = depts["2"].id
        service.handle_delete_department(org, {"Id": "2"})

        assert org_models.DepartmentLeader.query.filter(
            org_models.DepartmentLeader.dept_id == dept_id
        ).count() == 0
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "select primary_leader_id, deleted_at from department "
                    "where id = :id"
                ),
                {"id": dept_id},
            ).fetchone()
        assert row[0] is None
        assert row[1] is not None

    def test_missing_main_department_falls_back_to_single_department(self, env):
        """main_department 缺失且只有一个部门时，该部门即主部门。"""
        org_models, org, _engine = env
        users = _users()
        users["wangwu"]["department"] = [4]
        users["wangwu"].pop("main_department")
        users_by_dept = _users_by_dept(users)
        users_by_dept[2] = [users["lisi"], users["zhangsan"]]
        users_by_dept[3] = [users["zhangsan"]]
        users_by_dept[4] = [users["wangwu"]]
        client = FakeWechatClient(_departments_with_leaders(), users_by_dept)
        service = WechatWorkSyncService(client, org_models)

        result = service.sync_from_external(org.id)

        assert result.success, result.errors
        depts = _dept_by_ext_id(org_models)
        employees = _employee_by_userid(org_models)
        assert employees["wangwu"].primary_dept_id == depts["4"].id
