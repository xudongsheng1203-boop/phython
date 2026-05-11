from datetime import datetime
from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)


class Project(db.Model, TimestampMixin):
    id = db.Column(db.Integer, primary_key=True)
    project_code = db.Column(db.String(100))
    sequence_no = db.Column(db.Integer)
    company_name = db.Column(db.String(255), nullable=False)
    region = db.Column(db.String(50))
    project_type = db.Column(db.String(100))
    customer_need = db.Column(db.Text)
    group_name = db.Column(db.String(50))
    salesperson = db.Column(db.String(100))
    project_owner = db.Column(db.String(100))
    payment_status = db.Column(db.String(50))
    payment_date = db.Column(db.Date)
    payment_year = db.Column(db.Integer)
    payment_month = db.Column(db.String(50))
    contract_amount = db.Column(db.Float)
    annual_payment_amount = db.Column(db.Float)
    is_renewed = db.Column(db.String(50))
    renewal_period = db.Column(db.String(100))
    renewal_amount = db.Column(db.Float)
    expected_renewal_rate = db.Column(db.Float)
    contract_start_date = db.Column(db.Date)
    contract_end_date = db.Column(db.Date)
    estimated_man_days = db.Column(db.Float)
    expected_conversion_project = db.Column(db.Text)
    first_year_communication = db.Column(db.Text)
    first_renewal_cycle = db.Column(db.Text)
    project_status = db.Column(db.String(50), default="进行中")

    followups = db.relationship("FollowUp", backref="project", cascade="all, delete-orphan", lazy=True)
    risks = db.relationship("RiskItem", backref="project", cascade="all, delete-orphan", lazy=True)
    payments = db.relationship("Payment", backref="project", cascade="all, delete-orphan", lazy=True)
    renewals = db.relationship("RenewalRecord", backref="project", cascade="all, delete-orphan", lazy=True)
    deliverables = db.relationship("Deliverable", backref="project", cascade="all, delete-orphan", lazy=True)


class FollowUp(db.Model, TimestampMixin):
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"))
    followup_date = db.Column(db.Date)
    followup_type = db.Column(db.String(100))
    content = db.Column(db.Text)
    current_status = db.Column(db.String(100))
    next_action = db.Column(db.Text)
    owner = db.Column(db.String(100))
    due_date = db.Column(db.Date)
    is_done = db.Column(db.Boolean, default=False)
    done_date = db.Column(db.Date)
    remark = db.Column(db.Text)


class RiskItem(db.Model, TimestampMixin):
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"))
    risk_type = db.Column(db.String(100))
    risk_level = db.Column(db.String(50))
    description = db.Column(db.Text)
    suggestion = db.Column(db.Text)
    current_progress = db.Column(db.Text)
    owner = db.Column(db.String(100))
    due_date = db.Column(db.Date)
    is_closed = db.Column(db.Boolean, default=False)
    closed_date = db.Column(db.Date)
    remark = db.Column(db.Text)


class Payment(db.Model, TimestampMixin):
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"))
    receivable_amount = db.Column(db.Float)
    received_amount = db.Column(db.Float)
    unpaid_amount = db.Column(db.Float)
    payment_date = db.Column(db.Date)
    payment_method = db.Column(db.String(100))
    invoice_status = db.Column(db.String(50))
    invoice_no = db.Column(db.String(100))
    remark = db.Column(db.Text)


class RenewalRecord(db.Model, TimestampMixin):
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"))
    renewal_status = db.Column(db.String(100))
    renewal_period = db.Column(db.String(100))
    renewal_amount = db.Column(db.Float)
    expected_renewal_rate = db.Column(db.Float)
    communication_content = db.Column(db.Text)
    owner = db.Column(db.String(100))
    next_action = db.Column(db.Text)
    due_date = db.Column(db.Date)
    remark = db.Column(db.Text)


class Deliverable(db.Model, TimestampMixin):
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"))
    name = db.Column(db.String(255))
    deliverable_type = db.Column(db.String(100))
    delivery_date = db.Column(db.Date)
    submitted_by = db.Column(db.String(100))
    customer_confirmed = db.Column(db.Boolean, default=False)
    file_path = db.Column(db.String(500))
    remark = db.Column(db.Text)
