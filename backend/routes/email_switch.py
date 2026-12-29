from fastapi import APIRouter, Depends
from pydantic import BaseModel

import email_switch
from routes.demo_analytics import require_master_admin

router = APIRouter(prefix="/api/admin/email-switch", tags=["admin"])


class SwitchIn(BaseModel):
    enabled: bool


@router.get("")
def get_switch(_admin: dict = Depends(require_master_admin)):
    return email_switch.status()


@router.post("")
def set_switch(body: SwitchIn, admin: dict = Depends(require_master_admin)):
    return email_switch.set_enabled(body.enabled, admin.get("email"))
