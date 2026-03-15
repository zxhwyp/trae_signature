from flask import Flask, render_template, request, jsonify, send_file
from datetime import datetime, date
import os
from models import Database
from services import (
    AttendanceService, PersonManagementService,
    RecordService, ReportService, BackupService
)

app = Flask(__name__)

db = Database()
attendance_service = AttendanceService(db)
person_service = PersonManagementService(db)
record_service = RecordService(db)
report_service = ReportService(db)
backup_service = BackupService(db)


@app.context_processor
def inject_config():
    return {
        "activity_name": db.config.activity_name,
        "current_date": date.today()
    }


@app.route("/")
def index():
    present = attendance_service.get_present_people()
    daily_stats = attendance_service.get_daily_stats()
    return render_template("index.html", 
        present=present, 
        daily_stats=daily_stats,
        people=person_service.get_all_people(active_only=True)
    )


@app.route("/api/check_in", methods=["POST"])
def api_check_in():
    query = request.form.get("query", "")
    person = attendance_service.find_person_by_name_or_code(query)
    if not person:
        parts = query.split(",")
        name = parts[0].strip()
        dept = parts[1].strip() if len(parts) > 1 else ""
        person = attendance_service.get_or_create_person(name, dept)
    
    success, msg, record = attendance_service.check_in(person.id)
    return jsonify({"success": success, "message": msg})


@app.route("/api/check_out", methods=["POST"])
def api_check_out():
    query = request.form.get("query", "")
    person = attendance_service.find_person_by_name_or_code(query)
    if not person:
        return jsonify({"success": False, "message": "未找到人员"})
    
    success, msg, record = attendance_service.check_out(person.id)
    return jsonify({"success": success, "message": msg})


@app.route("/api/search_people")
def api_search_people():
    query = request.args.get("q", "")
    people = attendance_service.search_people(query)
    result = [{"id": p.id, "name": p.name, "department": p.department} for p in people]
    return jsonify(result)


@app.route("/api/present")
def api_present():
    present = attendance_service.get_present_people()
    result = [{
        "person_name": p["person_name"],
        "check_in_time": p["check_in_time"].strftime("%H:%M:%S"),
        "duration": p["duration"]
    } for p in present]
    return jsonify(result)


@app.route("/people")
def people_page():
    people = person_service.get_all_people()
    return render_template("people.html", people=people)


@app.route("/stats")
def stats_page():
    month = request.args.get("month", datetime.now().strftime("%Y-%m"))
    report = report_service.generate_monthly_report(month)
    return render_template("stats.html", report=report, current_month=month)


@app.route("/person/<person_id>")
def person_detail(person_id):
    month = request.args.get("month", datetime.now().strftime("%Y-%m"))
    person = db.people.get(person_id)
    stats = report_service.get_personal_monthly_stats(person_id, month)
    return render_template("person_detail.html", person=person, stats=stats, month=month)


@app.route("/settings", methods=["GET", "POST"])
def settings_page():
    if request.method == "POST":
        db.config.activity_name = request.form.get("activity_name", "")
        db.config.min_duration = int(request.form.get("min_duration", 5))
        db.config.auto_checkout_time = request.form.get("auto_checkout_time", "23:59")
        db.save_config()
    return render_template("settings.html", config=db.config)


@app.route("/api/person", methods=["POST"])
def api_add_person():
    name = request.form.get("name", "")
    department = request.form.get("department", "")
    contact = request.form.get("contact", "")
    success, msg, _ = person_service.add_person(name, department, contact)
    return jsonify({"success": success, "message": msg})

@app.route("/api/person/<person_id>", methods=["POST"])
def api_update_person(person_id):
    data = request.form.to_dict()
    success, msg = person_service.update_person(person_id, **data)
    return jsonify({"success": success, "message": msg})

@app.route("/api/person/<person_id>/toggle", methods=["POST"])
def api_toggle_person(person_id):
    success, msg = person_service.toggle_active(person_id)
    return jsonify({"success": success, "message": msg})

@app.route("/api/person/<person_id>/delete", methods=["POST"])
def api_delete_person(person_id):
    success, msg = person_service.delete_person(person_id)
    return jsonify({"success": success, "message": msg})

@app.route("/api/person/<person_id>")
def api_get_person(person_id):
    person = db.people.get(person_id)
    if person:
        return jsonify({
            "id": person.id,
            "name": person.name,
            "department": person.department,
            "contact": person.contact,
            "is_active": person.is_active
        })
    return jsonify({"error": "Not found"}), 404

@app.route("/export/monthly/<month>")
def export_monthly(month):
    filepath = f"./exports/{month}_report.csv"
    os.makedirs("./exports", exist_ok=True)
    success, msg = report_service.export_monthly_csv(month, filepath)
    if success:
        return send_file(filepath, as_attachment=True)
    return msg, 500


if __name__ == "__main__":
    os.makedirs("./templates", exist_ok=True)
    app.run(debug=True, host="0.0.0.0", port=8888)
