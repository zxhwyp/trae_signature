from datetime import datetime, date, time, timedelta
from typing import List, Optional, Dict, Tuple
from models import (
    Database, Person, AttendanceRecord, 
    DailyLedger, MonthlyReport, PersonStats
)
import csv
import json


class AttendanceService:
    def __init__(self, db: Database):
        self.db = db

    def _get_end_of_day(self, d: date) -> datetime:
        hour, minute = map(int, self.db.config.auto_checkout_time.split(":"))
        return datetime.combine(d, time(hour, minute))

    def _auto_checkout_old_records(self):
        today = date.today()
        for record in self.db.records.values():
            if record.check_out_time is None:
                check_in_date = record.check_in_time.date()
                if check_in_date < today:
                    record.check_out_time = self._get_end_of_day(check_in_date)
                    record.duration = int((record.check_out_time - record.check_in_time).total_seconds() / 60)
        self.db.save_records()

    def find_person_by_name_or_code(self, query: str) -> Optional[Person]:
        query = query.strip().lower()
        for person in self.db.people.values():
            if not person.is_active:
                continue
            if (person.name.lower() == query or 
                person.contact.lower() == query):
                return person
        return None

    def search_people(self, query: str, limit: int = 5) -> List[Person]:
        query = query.strip().lower()
        if not query:
            return []
        matches = []
        for person in self.db.people.values():
            if not person.is_active:
                continue
            if (query in person.name.lower() or 
                query in person.contact.lower() or
                query in person.department.lower()):
                matches.append(person)
                if len(matches) >= limit:
                    break
        return matches

    def get_or_create_person(self, name: str, department: str = "") -> Person:
        existing = self.find_person_by_name_or_code(name)
        if existing:
            return existing
        
        person = Person(name=name, department=department)
        self.db.people[person.id] = person
        self.db.save_people()
        return person

    def _has_active_checkin(self, person_id: str) -> Optional[AttendanceRecord]:
        for record in self.db.records.values():
            if record.person_id == person_id and record.check_out_time is None:
                return record
        return None

    def check_in(self, person_id: str) -> Tuple[bool, str, Optional[AttendanceRecord]]:
        self._auto_checkout_old_records()
        
        person = self.db.people.get(person_id)
        if not person:
            return False, "人员不存在", None

        active_record = self._has_active_checkin(person_id)
        if active_record:
            active_record.check_in_time = datetime.now()
            self.db.save_records()
            return True, f"已更新签到时间: {active_record.check_in_time.strftime('%H:%M')}", active_record

        record = AttendanceRecord(
            person_id=person.id,
            person_name=person.name,
            check_in_time=datetime.now()
        )
        self.db.records[record.id] = record
        self.db.save_records()
        return True, f"签到成功: {datetime.now().strftime('%H:%M')}", record

    def check_out(self, person_id: str) -> Tuple[bool, str, Optional[AttendanceRecord]]:
        self._auto_checkout_old_records()
        
        person = self.db.people.get(person_id)
        if not person:
            return False, "人员不存在", None

        active_record = self._has_active_checkin(person_id)
        if not active_record:
            return False, "没有找到未签退的签到记录", None

        check_out_time = datetime.now()
        if check_out_time <= active_record.check_in_time:
            return False, "签退时间不能早于签到时间", None

        active_record.check_out_time = check_out_time
        duration = int((check_out_time - active_record.check_in_time).total_seconds() / 60)
        active_record.duration = duration
        self.db.save_records()

        msg = f"签退成功: {check_out_time.strftime('%H:%M')}, 本次停留 {duration} 分钟"
        if duration < self.db.config.min_duration:
            msg += " (停留时间过短, 不计入统计)"
        
        return True, msg, active_record

    def get_present_people(self) -> List[Dict]:
        self._auto_checkout_old_records()
        present = []
        for record in self.db.records.values():
            if record.check_out_time is None:
                duration = int((datetime.now() - record.check_in_time).total_seconds() / 60)
                present.append({
                    "person_id": record.person_id,
                    "person_name": record.person_name,
                    "check_in_time": record.check_in_time,
                    "duration": duration
                })
        return sorted(present, key=lambda x: x["check_in_time"])

    def get_daily_stats(self, d: date = None) -> Dict:
        if d is None:
            d = date.today()
        
        check_in_count = 0
        check_out_count = 0
        
        for record in self.db.records.values():
            if record.check_in_time.date() == d:
                check_in_count += 1
                if record.check_out_time:
                    check_out_count += 1
        
        return {
            "date": d,
            "check_in_count": check_in_count,
            "check_out_count": check_out_count,
            "present_count": check_in_count - check_out_count
        }


class PersonManagementService:
    def __init__(self, db: Database):
        self.db = db

    def add_person(self, name: str, department: str = "", contact: str = "") -> Tuple[bool, str, Optional[Person]]:
        name = name.strip()
        if not name:
            return False, "姓名不能为空", None

        for p in self.db.people.values():
            if p.name == name:
                return False, "该姓名已存在", None

        person = Person(name=name, department=department, contact=contact)
        self.db.people[person.id] = person
        self.db.save_people()
        return True, "添加成功", person

    def update_person(self, person_id: str, **kwargs) -> Tuple[bool, str]:
        person = self.db.people.get(person_id)
        if not person:
            return False, "人员不存在"

        for key, value in kwargs.items():
            if hasattr(person, key):
                setattr(person, key, value)
        
        self.db.save_people()
        return True, "更新成功"

    def delete_person(self, person_id: str) -> Tuple[bool, str]:
        if person_id in self.db.people:
            del self.db.people[person_id]
            self.db.save_people()
            return True, "删除成功"
        return False, "人员不存在"

    def toggle_active(self, person_id: str) -> Tuple[bool, str]:
        person = self.db.people.get(person_id)
        if not person:
            return False, "人员不存在"
        person.is_active = not person.is_active
        self.db.save_people()
        return True, f"已{'启用' if person.is_active else '停用'}"

    def get_all_people(self, active_only: bool = False) -> List[Person]:
        people = list(self.db.people.values())
        if active_only:
            people = [p for p in people if p.is_active]
        return sorted(people, key=lambda x: x.name)


class RecordService:
    def __init__(self, db: Database):
        self.db = db

    def get_person_records(self, person_id: str, month: str = None) -> List[AttendanceRecord]:
        if month is None:
            month = datetime.now().strftime("%Y-%m")
        
        records = []
        for record in self.db.records.values():
            if record.person_id == person_id:
                record_month = record.check_in_time.strftime("%Y-%m")
                if record_month == month:
                    records.append(record)
        return sorted(records, key=lambda x: x.check_in_time, reverse=True)

    def add_record(self, person_id: str, check_in: datetime, check_out: datetime = None) -> Tuple[bool, str]:
        person = self.db.people.get(person_id)
        if not person:
            return False, "人员不存在"

        if check_out and check_out <= check_in:
            return False, "签退时间不能早于签到时间"

        record = AttendanceRecord(
            person_id=person_id,
            person_name=person.name,
            check_in_time=check_in,
            check_out_time=check_out
        )
        if check_out:
            record.duration = int((check_out - check_in).total_seconds() / 60)

        self.db.records[record.id] = record
        self.db.save_records()
        return True, "补录成功"

    def update_record(self, record_id: str, **kwargs) -> Tuple[bool, str]:
        record = self.db.records.get(record_id)
        if not record:
            return False, "记录不存在"

        for key, value in kwargs.items():
            if hasattr(record, key):
                setattr(record, key, value)

        if record.check_out_time:
            record.duration = int((record.check_out_time - record.check_in_time).total_seconds() / 60)
        else:
            record.duration = 0

        self.db.save_records()
        return True, "更新成功"

    def delete_record(self, record_id: str) -> Tuple[bool, str]:
        if record_id in self.db.records:
            del self.db.records[record_id]
            self.db.save_records()
            return True, "删除成功"
        return False, "记录不存在"


class ReportService:
    def __init__(self, db: Database):
        self.db = db

    def _is_valid_duration(self, duration: int) -> bool:
        return duration >= self.db.config.min_duration

    def generate_monthly_report(self, month: str = None) -> MonthlyReport:
        if month is None:
            month = datetime.now().strftime("%Y-%m")

        person_data: Dict[str, Dict] = {}
        
        for record in self.db.records.values():
            record_month = record.check_in_time.strftime("%Y-%m")
            if record_month != month:
                continue

            if record.duration and not self._is_valid_duration(record.duration):
                continue

            person_id = record.person_id
            if person_id not in person_data:
                person_data[person_id] = {
                    "name": record.person_name,
                    "count": 0,
                    "total_duration": 0,
                    "valid_count": 0
                }

            person_data[person_id]["count"] += 1
            if record.duration:
                person_data[person_id]["total_duration"] += record.duration
                if self._is_valid_duration(record.duration):
                    person_data[person_id]["valid_count"] += 1

        person_stats = []
        total_visits = 0
        for person_id, data in person_data.items():
            avg_duration = 0
            if data["valid_count"] > 0:
                avg_duration = int(data["total_duration"] / data["valid_count"])
            
            person_stats.append(PersonStats(
                person_id=person_id,
                person_name=data["name"],
                visit_count=data["count"],
                total_duration=data["total_duration"],
                avg_duration=avg_duration
            ))
            total_visits += data["count"]

        person_stats.sort(key=lambda x: x.visit_count, reverse=True)

        return MonthlyReport(
            report_month=month,
            person_stats=person_stats,
            total_visits=total_visits
        )

    def get_personal_monthly_stats(self, person_id: str, month: str = None) -> Dict:
        if month is None:
            month = datetime.now().strftime("%Y-%m")

        records = []
        total_duration = 0
        valid_days = 0

        for record in self.db.records.values():
            if record.person_id == person_id:
                record_month = record.check_in_time.strftime("%Y-%m")
                if record_month == month:
                    records.append(record)
                    if record.duration and self._is_valid_duration(record.duration):
                        total_duration += record.duration
                        valid_days += 1

        avg_duration = int(total_duration / valid_days) if valid_days > 0 else 0

        return {
            "person_id": person_id,
            "month": month,
            "visit_count": len(records),
            "valid_days": valid_days,
            "total_duration": total_duration,
            "avg_duration": avg_duration,
            "records": sorted(records, key=lambda x: x.check_in_time, reverse=True)
        }

    def export_monthly_csv(self, month: str, filepath: str) -> Tuple[bool, str]:
        report = self.generate_monthly_report(month)
        
        try:
            with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["姓名", "出勤次数", "总时长(分钟)", "平均停留(分钟)", "总时长(小时)"])
                for stat in report.person_stats:
                    writer.writerow([
                        stat.person_name,
                        stat.visit_count,
                        stat.total_duration,
                        stat.avg_duration,
                        round(stat.total_duration / 60, 2)
                    ])
            return True, f"导出成功: {filepath}"
        except Exception as e:
            return False, f"导出失败: {str(e)}"


class BackupService:
    def __init__(self, db: Database):
        self.db = db

    def export_backup(self, filepath: str) -> Tuple[bool, str]:
        try:
            data = {
                "people": [p.to_dict() for p in self.db.people.values()],
                "records": [r.to_dict() for r in self.db.records.values()],
                "config": self.db.config.to_dict(),
                "export_time": datetime.now().isoformat()
            }
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True, f"备份成功: {filepath}"
        except Exception as e:
            return False, f"备份失败: {str(e)}"

    def import_backup(self, filepath: str, merge: bool = False) -> Tuple[bool, str]:
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)

            if not merge:
                self.db.people.clear()
                self.db.records.clear()

            for item in data.get("people", []):
                person = Person.from_dict(item)
                self.db.people[person.id] = person

            for item in data.get("records", []):
                record = AttendanceRecord.from_dict(item)
                self.db.records[record.id] = record

            if data.get("config"):
                self.db.config = SystemConfig.from_dict(data["config"])

            self.db.save_all()
            return True, "恢复成功"
        except Exception as e:
            return False, f"恢复失败: {str(e)}"
