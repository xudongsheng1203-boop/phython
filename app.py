from datetime import date
from pathlib import Path
from flask import Flask, flash, redirect, render_template, request, url_for
from werkzeug.utils import secure_filename
from config import Config
from excel_importer import import_projects_from_excel
from models import db, Deliverable, FollowUp, Payment, Project, RenewalRecord, RiskItem
from utils import (
    DELIVERABLE_TYPES, FOLLOWUP_STATUSES, FOLLOWUP_TYPES, PROJECT_STATUSES, RISK_LEVELS,
    RISK_TYPES, clean_text, days_until, format_amount, format_date, is_expiring_project,
    is_unpaid_project, parse_date, parse_float, payment_status as calc_payment_status,
    renewal_status,
)

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)

app.jinja_env.filters["date"] = format_date
app.jinja_env.filters["amount"] = format_amount


def init_db():
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    with app.app_context():
        db.create_all()


def populate_project_from_form(project):
    for field in ["project_code", "company_name", "region", "project_type", "customer_need", "group_name", "salesperson", "project_owner", "payment_status", "payment_month", "is_renewed", "renewal_period", "expected_conversion_project", "first_year_communication", "first_renewal_cycle", "project_status"]:
        setattr(project, field, clean_text(request.form.get(field)))
    for field in ["payment_date", "contract_start_date", "contract_end_date"]:
        setattr(project, field, parse_date(request.form.get(field)))
    for field in ["contract_amount", "annual_payment_amount", "renewal_amount", "expected_renewal_rate", "estimated_man_days"]:
        setattr(project, field, parse_float(request.form.get(field)))
    project.sequence_no = int(request.form.get("sequence_no") or 0) or None
    project.payment_year = int(request.form.get("payment_year") or 0) or None
    if not project.project_status:
        project.project_status = "进行中"


def get_project_or_404(project_id):
    return Project.query.get_or_404(project_id)


@app.route("/")
def dashboard():
    today = date.today()
    projects = Project.query.order_by(Project.created_at.desc()).all()
    high_risks = RiskItem.query.filter(RiskItem.risk_level.in_(["高", "重大"]), RiskItem.is_closed.is_(False)).all()
    pending_followups = FollowUp.query.filter(FollowUp.is_done.is_(False)).all()
    expiring_projects = [p for p in projects if is_expiring_project(p, today)]
    unpaid_projects = [p for p in projects if is_unpaid_project(p)]
    stats = {
        "project_total": len(projects),
        "paid_count": len(projects) - len(unpaid_projects),
        "unpaid_count": len(unpaid_projects),
        "contract_amount_this_year": sum(p.contract_amount or 0 for p in projects if p.payment_year == today.year),
        "received_amount_this_year": sum(p.annual_payment_amount or 0 for p in projects if p.payment_year == today.year),
        "renewal_count": len([p for p in projects if clean_text(p.is_renewed) == "是"]),
        "expiring_count": len(expiring_projects),
        "high_risk_count": len(high_risks),
        "pending_followup_count": len(pending_followups),
    }
    return render_template("dashboard.html", stats=stats, recent_projects=projects[:8], expiring_projects=expiring_projects[:8], unpaid_projects=unpaid_projects[:8], high_risks=high_risks[:8], recent_followups=FollowUp.query.order_by(FollowUp.followup_date.desc().nullslast(), FollowUp.created_at.desc()).limit(8).all(), today=today)


@app.route("/projects")
def project_list():
    today = date.today()
    query = Project.query
    filters = {key: clean_text(request.args.get(key)) for key in ["q", "region", "project_type", "salesperson", "project_owner", "payment_status", "is_renewed", "expiring", "project_status"]}
    if filters["q"]:
        query = query.filter(Project.company_name.contains(filters["q"]))
    for field in ["region", "project_type", "salesperson", "project_owner", "payment_status", "is_renewed", "project_status"]:
        if filters[field]:
            query = query.filter(getattr(Project, field) == filters[field])
    projects = query.order_by(Project.created_at.desc()).all()
    if filters["expiring"] == "1":
        projects = [p for p in projects if is_expiring_project(p, today)]
    options = {"regions": [x[0] for x in db.session.query(Project.region).distinct() if x[0]], "types": [x[0] for x in db.session.query(Project.project_type).distinct() if x[0]], "sales": [x[0] for x in db.session.query(Project.salesperson).distinct() if x[0]], "owners": [x[0] for x in db.session.query(Project.project_owner).distinct() if x[0]]}
    return render_template("projects/list.html", projects=projects, filters=filters, options=options, statuses=PROJECT_STATUSES, today=today)


@app.route("/projects/new", methods=["GET", "POST"])
def project_new():
    project = Project()
    if request.method == "POST":
        populate_project_from_form(project)
        if not project.company_name:
            flash("企业名称为必填项。", "danger")
        else:
            db.session.add(project)
            db.session.commit()
            flash("项目已新增。", "success")
            return redirect(url_for("project_detail", project_id=project.id))
    return render_template("projects/form.html", project=project, statuses=PROJECT_STATUSES, title="新增项目")


@app.route("/projects/<int:project_id>")
def project_detail(project_id):
    project = get_project_or_404(project_id)
    return render_template("projects/detail.html", project=project, days_left=days_until(project.contract_end_date), renewal_state=renewal_status(project))


@app.route("/projects/<int:project_id>/edit", methods=["GET", "POST"])
def project_edit(project_id):
    project = get_project_or_404(project_id)
    if request.method == "POST":
        populate_project_from_form(project)
        if not project.company_name:
            flash("企业名称为必填项。", "danger")
        else:
            db.session.commit()
            flash("项目已更新。", "success")
            return redirect(url_for("project_detail", project_id=project.id))
    return render_template("projects/form.html", project=project, statuses=PROJECT_STATUSES, title="编辑项目")


@app.route("/projects/<int:project_id>/delete", methods=["POST"])
def project_delete(project_id):
    project = get_project_or_404(project_id)
    db.session.delete(project)
    db.session.commit()
    flash("项目已删除。", "success")
    return redirect(url_for("project_list"))


@app.route("/followups")
def followup_list():
    query = FollowUp.query.join(Project)
    owner = clean_text(request.args.get("owner")); status = clean_text(request.args.get("status")); due_before = parse_date(request.args.get("due_before"))
    if owner: query = query.filter(FollowUp.owner == owner)
    if status: query = query.filter(FollowUp.current_status == status)
    if due_before: query = query.filter(FollowUp.due_date <= due_before)
    return render_template("followups/list.html", followups=query.order_by(FollowUp.followup_date.desc().nullslast(), FollowUp.created_at.desc()).all(), statuses=FOLLOWUP_STATUSES, today=date.today())


def populate_followup_from_form(followup):
    for field in ["followup_type", "content", "current_status", "next_action", "owner", "remark"]:
        setattr(followup, field, clean_text(request.form.get(field)))
    followup.followup_date = parse_date(request.form.get("followup_date")) or date.today()
    followup.due_date = parse_date(request.form.get("due_date"))
    followup.is_done = request.form.get("is_done") == "on"
    followup.done_date = parse_date(request.form.get("done_date")) or (date.today() if followup.is_done else None)


@app.route("/projects/<int:project_id>/followups/new", methods=["GET", "POST"])
def followup_new(project_id):
    project = get_project_or_404(project_id)
    followup = FollowUp(project=project, followup_date=date.today(), current_status="待处理")
    if request.method == "POST":
        populate_followup_from_form(followup)
        db.session.add(followup); db.session.commit(); flash("跟进记录已新增。", "success")
        return redirect(url_for("project_detail", project_id=project.id))
    return render_template("followups/form.html", followup=followup, project=project, types=FOLLOWUP_TYPES, statuses=FOLLOWUP_STATUSES, title="新增跟进记录")


@app.route("/followups/<int:followup_id>/edit", methods=["GET", "POST"])
def followup_edit(followup_id):
    followup = FollowUp.query.get_or_404(followup_id)
    if request.method == "POST":
        populate_followup_from_form(followup); db.session.commit(); flash("跟进记录已更新。", "success")
        return redirect(url_for("followup_list"))
    return render_template("followups/form.html", followup=followup, project=followup.project, types=FOLLOWUP_TYPES, statuses=FOLLOWUP_STATUSES, title="编辑跟进记录")


@app.route("/followups/<int:followup_id>/done", methods=["POST"])
def followup_done(followup_id):
    followup = FollowUp.query.get_or_404(followup_id); followup.is_done = True; followup.current_status = "已完成"; followup.done_date = date.today(); db.session.commit(); flash("跟进记录已标记完成。", "success")
    return redirect(request.referrer or url_for("followup_list"))


@app.route("/risks")
def risk_list():
    query = RiskItem.query.join(Project)
    for field, column in [("risk_level", RiskItem.risk_level), ("risk_type", RiskItem.risk_type), ("owner", RiskItem.owner)]:
        value = clean_text(request.args.get(field))
        if value: query = query.filter(column == value)
    return render_template("risks/list.html", risks=query.order_by(RiskItem.created_at.desc()).all(), levels=RISK_LEVELS, types=RISK_TYPES, today=date.today())


def populate_risk_from_form(risk):
    for field in ["risk_type", "risk_level", "description", "suggestion", "current_progress", "owner", "remark"]:
        setattr(risk, field, clean_text(request.form.get(field)))
    risk.due_date = parse_date(request.form.get("due_date"))
    risk.is_closed = request.form.get("is_closed") == "on"
    risk.closed_date = parse_date(request.form.get("closed_date")) or (date.today() if risk.is_closed else None)


@app.route("/projects/<int:project_id>/risks/new", methods=["GET", "POST"])
def risk_new(project_id):
    project = get_project_or_404(project_id)
    risk = RiskItem(project=project, risk_level="中")
    if request.method == "POST":
        populate_risk_from_form(risk); db.session.add(risk); db.session.commit(); flash("风险事项已新增。", "success")
        return redirect(url_for("project_detail", project_id=project.id))
    return render_template("risks/form.html", risk=risk, project=project, levels=RISK_LEVELS, types=RISK_TYPES, title="新增风险事项")


@app.route("/risks/<int:risk_id>/edit", methods=["GET", "POST"])
def risk_edit(risk_id):
    risk = RiskItem.query.get_or_404(risk_id)
    if request.method == "POST":
        populate_risk_from_form(risk); db.session.commit(); flash("风险事项已更新。", "success")
        return redirect(url_for("risk_list"))
    return render_template("risks/form.html", risk=risk, project=risk.project, levels=RISK_LEVELS, types=RISK_TYPES, title="编辑风险事项")


@app.route("/risks/<int:risk_id>/close", methods=["POST"])
def risk_close(risk_id):
    risk = RiskItem.query.get_or_404(risk_id); risk.is_closed = True; risk.closed_date = date.today(); db.session.commit(); flash("风险事项已关闭。", "success")
    return redirect(request.referrer or url_for("risk_list"))


@app.route("/renewals")
def renewal_list():
    rows = []
    for project in Project.query.order_by(Project.contract_end_date.asc().nullslast()).all():
        latest = RenewalRecord.query.filter_by(project_id=project.id).order_by(RenewalRecord.created_at.desc()).first()
        recent = FollowUp.query.filter_by(project_id=project.id).order_by(FollowUp.followup_date.desc().nullslast()).first()
        rows.append({"project": project, "days_left": days_until(project.contract_end_date), "status": renewal_status(project, latest), "recent_followup": recent.content if recent else ""})
    return render_template("renewals/list.html", rows=rows)


@app.route("/payments")
def payment_list():
    payments = Payment.query.join(Project).order_by(Payment.created_at.desc()).all()
    return render_template("payments/list.html", payments=payments, calc_payment_status=calc_payment_status)


@app.route("/deliverables")
def deliverable_list():
    return render_template("deliverables/list.html", deliverables=Deliverable.query.join(Project).order_by(Deliverable.delivery_date.desc().nullslast(), Deliverable.created_at.desc()).all())


@app.route("/projects/<int:project_id>/deliverables/new", methods=["GET", "POST"])
def deliverable_new(project_id):
    project = get_project_or_404(project_id)
    deliverable = Deliverable(project=project, delivery_date=date.today())
    if request.method == "POST":
        for field in ["name", "deliverable_type", "submitted_by", "file_path", "remark"]:
            setattr(deliverable, field, clean_text(request.form.get(field)))
        deliverable.delivery_date = parse_date(request.form.get("delivery_date"))
        deliverable.customer_confirmed = request.form.get("customer_confirmed") == "on"
        db.session.add(deliverable); db.session.commit(); flash("交付物已新增。", "success")
        return redirect(url_for("project_detail", project_id=project.id))
    return render_template("deliverables/form.html", deliverable=deliverable, project=project, types=DELIVERABLE_TYPES, title="新增交付物")


@app.route("/import", methods=["GET", "POST"])
def import_excel():
    result = None
    if request.method == "POST":
        file = request.files.get("excel_file")
        if not file or not file.filename:
            flash("请选择 .xlsx 文件。", "danger")
        elif not file.filename.lower().endswith(".xlsx"):
            flash("仅支持 .xlsx 文件。", "danger")
        else:
            filename = secure_filename(file.filename) or "import.xlsx"
            path = Path(app.config["UPLOAD_FOLDER"]) / filename
            file.save(path)
            result = import_projects_from_excel(path)
            flash(f"导入完成：成功 {result.success_count} 条，跳过重复 {result.duplicate_count} 条，失败 {result.failed_count} 条。", "success")
    return render_template("import.html", result=result)


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=False)
