from dataclasses import dataclass, field
from datetime import datetime, date
from typing import List, Optional, Dict
import json
import os
import uuid


@dataclass
class Person:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    department: str = ""
    contact: str = ""
    is_active: bool = True
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "department": self.department,
            "contact": self.contact,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            name=data.get("name", ""),
            department=data.get("department", ""),
            contact=data.get("contact", ""),
            is_active=data.get("is_active", True),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.now()
        )


@dataclass
class AttendanceRecord:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    person_id: str = ""
    person_name: str = ""
    check_in_time: datetime = field(default_factory=datetime.now)
    check_out_time: Optional[datetime] = None
    duration: int = 0
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self):
        return {
            "id": self.id,
            "person_id": self.person_id,
            "person_name": self.person_name,
            "check_in_time": self.check_in_time.isoformat() if self.check_in_time else None,
            "check_out_time": self.check_out_time.isoformat() if self.check_out_time else None,
            "duration": self.duration,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            person_id=data.get("person_id", ""),
            person_name=data.get("person_name", ""),
            check_in_time=datetime.fromisoformat(data["check_in_time"]) if data.get("check_in_time") else datetime.now(),
            check_out_time=datetime.fromisoformat(data["check_out_time"]) if data.get("check_out_time") else None,
            duration=data.get("duration", 0),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.now()
        )


@dataclass
class DailyLedger:
    ledger_date: date = field(default_factory=date.today)
    records: List[AttendanceRecord] = field(default_factory=list)
    active_count: int = 0

    def to_dict(self):
        return {
            "ledger_date": self.ledger_date.isoformat(),
            "records": [r.to_dict() for r in self.records],
            "active_count": self.active_count
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            ledger_date=date.fromisoformat(data["ledger_date"]),
            records=[AttendanceRecord.from_dict(r) for r in data.get("records", [])],
            active_count=data.get("active_count", 0)
        )


@dataclass
class PersonStats:
    person_id: str = ""
    person_name: str = ""
    visit_count: int = 0
    total_duration: int = 0
    avg_duration: int = 0

    def to_dict(self):
        return {
            "person_id": self.person_id,
            "person_name": self.person_name,
            "visit_count": self.visit_count,
            "total_duration": self.total_duration,
            "avg_duration": self.avg_duration
        }


@dataclass
class MonthlyReport:
    report_month: str = ""
    person_stats: List[PersonStats] = field(default_factory=list)
    total_visits: int = 0

    def to_dict(self):
        return {
            "report_month": self.report_month,
            "person_stats": [s.to_dict() for s in self.person_stats],
            "total_visits": self.total_visits
        }


@dataclass
class SystemConfig:
    activity_name: str = "活动签名系统"
    current_month: str = ""
    min_duration: int = 5
    auto_checkout_time: str = "23:59"

    def __post_init__(self):
        if not self.current_month:
            self.current_month = datetime.now().strftime("%Y-%m")

    def to_dict(self):
        return {
            "activity_name": self.activity_name,
            "current_month": self.current_month,
            "min_duration": self.min_duration,
            "auto_checkout_time": self.auto_checkout_time
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            activity_name=data.get("activity_name", "活动签名系统"),
            current_month=data.get("current_month", ""),
            min_duration=data.get("min_duration", 5),
            auto_checkout_time=data.get("auto_checkout_time", "23:59")
        )


class Database:
    def __init__(self, storage_dir: str = "./data"):
        self.storage_dir = storage_dir
        os.makedirs(storage_dir, exist_ok=True)
        
        self.people: Dict[str, Person] = {}
        self.records: Dict[str, AttendanceRecord] = {}
        self.config: SystemConfig = SystemConfig()
        
        self._load_data()

    def _load_data(self):
        self._load_people()
        self._load_records()
        self._load_config()

    def _load_people(self):
        path = os.path.join(self.storage_dir, "people.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for item in data:
                    person = Person.from_dict(item)
                    self.people[person.id] = person

    def _load_records(self):
        path = os.path.join(self.storage_dir, "records.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for item in data:
                    record = AttendanceRecord.from_dict(item)
                    self.records[record.id] = record

    def _load_config(self):
        path = os.path.join(self.storage_dir, "config.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.config = SystemConfig.from_dict(data)

    def save_people(self):
        path = os.path.join(self.storage_dir, "people.json")
        data = [p.to_dict() for p in self.people.values()]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def save_records(self):
        path = os.path.join(self.storage_dir, "records.json")
        data = [r.to_dict() for r in self.records.values()]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def save_config(self):
        path = os.path.join(self.storage_dir, "config.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.config.to_dict(), f, ensure_ascii=False, indent=2)

    def save_all(self):
        self.save_people()
        self.save_records()
        self.save_config()
