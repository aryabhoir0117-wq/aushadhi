import datetime as dt

from pydantic import BaseModel, Field


class PrefsIn(BaseModel):
    dose_reminders: bool = True
    missed_dose_alerts: bool = True
    expiry_alerts: bool = True
    expiry_lead_days: int = Field(default=30, ge=1, le=180)
    low_stock_alerts: bool = True
    hide_medicine_names: bool = False
    reminder_lead_minutes: int = Field(default=0, ge=0, le=60)


class PrefsOut(PrefsIn):
    pass


class ScheduledNotification(BaseModel):
    id: int
    key: str
    type: str
    title: str
    body: str
    at: dt.datetime
    profile_id: str
    deep_link: str
    ref_id: str | None = None
    cancel_when_logged: bool = False


class ScheduleFeed(BaseModel):
    generated_at: dt.datetime
    horizon_hours: int
    items: list[ScheduledNotification]
    preferences: PrefsOut
    note: str


class NotificationOut(BaseModel):
    id: str
    profile_id: str
    type: str
    severity: str
    title: str
    body: str
    deep_link: str
    params: dict = {}
    read: bool
    resolved: bool
    created_at: dt.datetime


class SyncOut(BaseModel):
    created: int
    unread: int


class UnreadOut(BaseModel):
    unread: int


class DeviceIn(BaseModel):
    token: str = Field(min_length=20, max_length=4096)
    platform: str = Field(default="android", pattern="^(android|ios|web)$")
    device_name: str | None = Field(default=None, max_length=80)


class DeviceOut(BaseModel):
    id: str
    platform: str
    device_name: str | None = None
    created_at: dt.datetime


class TestPushOut(BaseModel):
    sent: int
    failed: int
    removed: int
