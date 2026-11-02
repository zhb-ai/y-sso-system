"""部门负责人管理 API

组织架构页「编辑部门」弹窗使用：
    GET  /org/dept/leaders             查看部门负责人
    GET  /org/dept/leader-candidates   负责人候选（本组织未离职员工）
    POST /org/dept/leaders/set         整体保存部门负责人

只负责参数校验与响应封装，业务逻辑在 app.services.dept_leader_app。
"""

from typing import List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from yweb.response import OkResponse, Resp

from app.services.dept_leader_app import (
    list_department_leaders,
    list_leader_candidates,
    set_department_leaders,
)


class SetDeptLeadersRequest(BaseModel):
    """整体保存部门负责人请求"""

    dept_id: int = Field(..., description="部门 ID")
    employee_ids: List[int] = Field(
        default_factory=list,
        description="负责人员工 ID，顺序即负责人排序；空列表表示清空",
    )
    primary_employee_id: Optional[int] = Field(
        None, description="主负责人员工 ID，为空时取第一位"
    )


def create_dept_leader_router(org_models):
    """创建部门负责人路由

    Args:
        org_models: OrgModels 实例（setup_organization 的返回值）
    """
    router = APIRouter(prefix="/org/dept", tags=["组织架构"])

    @router.get(
        "/leaders",
        response_model=OkResponse,
        summary="获取部门负责人",
        description="按排序返回部门的全部负责人，并标明主负责人",
    )
    def get_department_leaders(
        dept_id: int = Query(..., description="部门 ID"),
    ):
        """获取部门负责人"""
        try:
            return Resp.OK(data=list_department_leaders(org_models, dept_id))
        except ValueError as e:
            return Resp.BadRequest(message=str(e))

    @router.get(
        "/leader-candidates",
        response_model=OkResponse,
        summary="获取部门负责人候选",
        description="返回该部门所在组织中未离职的员工，供负责人选择",
    )
    def get_leader_candidates(
        dept_id: int = Query(..., description="部门 ID"),
    ):
        """获取负责人候选"""
        try:
            return Resp.OK(data=list_leader_candidates(org_models, dept_id))
        except ValueError as e:
            return Resp.BadRequest(message=str(e))

    @router.post(
        "/leaders/set",
        response_model=OkResponse,
        summary="保存部门负责人",
        description="按传入列表整体替换部门负责人；primary_employee_id 为空时取第一位为主负责人",
    )
    def save_department_leaders(data: SetDeptLeadersRequest):
        """整体保存部门负责人"""
        try:
            leaders = set_department_leaders(
                org_models,
                data.dept_id,
                data.employee_ids,
                data.primary_employee_id,
            )
            return Resp.OK(data=leaders, message="保存成功")
        except ValueError as e:
            return Resp.BadRequest(message=str(e))

    return router
