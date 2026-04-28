from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app import db, login_manager


class Role(db.Model):
    __tablename__ = 'roles'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    description = db.Column(db.String(256))
    permissions = db.Column(db.Integer, default=0)
    users = db.relationship('User', backref='role', lazy='dynamic')
    
    def has_permission(self, perm):
        return (self.permissions & perm) == perm
    
    def add_permission(self, perm):
        if not self.has_permission(perm):
            self.permissions += perm
    
    def remove_permission(self, perm):
        if self.has_permission(perm):
            self.permissions -= perm
    
    def reset_permissions(self):
        self.permissions = 0
    
    def __repr__(self):
        return f'<Role {self.name}>'


class Permission:
    REPORT_FAULT = 0x01
    CREATE_TICKET = 0x02
    ASSIGN_TICKET = 0x04
    EXECUTE_REPAIR = 0x08
    MANAGE_MATERIALS = 0x10
    ACCEPT_TASK = 0x20
    EVALUATE_SERVICE = 0x40
    VIEW_ARCHIVES = 0x80
    ADMINISTER = 0x8000


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(128), unique=True, index=True)
    password_hash = db.Column(db.String(256))
    name = db.Column(db.String(64), nullable=False)
    phone = db.Column(db.String(20), index=True)
    department = db.Column(db.String(128))
    role_id = db.Column(db.Integer, db.ForeignKey('roles.id'))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    tickets_reported = db.relationship('Ticket', foreign_keys='Ticket.reporter_id', backref='reporter', lazy='dynamic')
    tickets_assigned = db.relationship('Ticket', foreign_keys='Ticket.assigned_to_id', backref='assigned_to', lazy='dynamic')
    repairs_executed = db.relationship('RepairRecord', foreign_keys='RepairRecord.technician_id', backref='technician', lazy='dynamic')
    evaluations = db.relationship('Evaluation', foreign_keys='Evaluation.evaluator_id', backref='evaluator', lazy='dynamic')
    
    @property
    def password(self):
        raise AttributeError('password is not a readable attribute')
    
    @password.setter
    def password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def verify_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def can(self, perm):
        return self.role is not None and self.role.has_permission(perm)
    
    def is_administrator(self):
        return self.can(Permission.ADMINISTER)
    
    def __repr__(self):
        return f'<User {self.username}>'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


class TicketStatus:
    DRAFT = '草稿'
    PENDING = '待处理'
    ASSIGNED = '已派单'
    IN_PROGRESS = '处理中'
    PENDING_MATERIAL = '待耗材'
    COMPLETED = '已完成'
    ACCEPTED = '已验收'
    CLOSED = '已关闭'
    CANCELLED = '已取消'


class TicketPriority:
    LOW = '低'
    MEDIUM = '中'
    HIGH = '高'
    URGENT = '紧急'


class Ticket(db.Model):
    __tablename__ = 'tickets'
    id = db.Column(db.Integer, primary_key=True)
    ticket_no = db.Column(db.String(32), unique=True, nullable=False, index=True)
    title = db.Column(db.String(256), nullable=False)
    description = db.Column(db.Text, nullable=False)
    fault_type = db.Column(db.String(128))
    fault_location = db.Column(db.String(256))
    contact_name = db.Column(db.String(64))
    contact_phone = db.Column(db.String(20))
    
    status = db.Column(db.String(32), default=TicketStatus.DRAFT, nullable=False)
    priority = db.Column(db.String(16), default=TicketPriority.MEDIUM, nullable=False)
    
    reporter_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    assigned_to_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    
    estimated_time = db.Column(db.Integer)
    actual_time = db.Column(db.Integer)
    estimated_cost = db.Column(db.Float, default=0.0)
    actual_cost = db.Column(db.Float, default=0.0)
    
    reported_at = db.Column(db.DateTime, default=datetime.utcnow)
    assigned_at = db.Column(db.DateTime)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    accepted_at = db.Column(db.DateTime)
    closed_at = db.Column(db.DateTime)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    repair_records = db.relationship('RepairRecord', backref='ticket', lazy='dynamic')
    material_usages = db.relationship('MaterialUsage', backref='ticket', lazy='dynamic')
    evaluations = db.relationship('Evaluation', backref='ticket', lazy='dynamic')
    
    def __repr__(self):
        return f'<Ticket {self.ticket_no}>'


class MaterialCategory(db.Model):
    __tablename__ = 'material_categories'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False)
    code = db.Column(db.String(32), unique=True)
    description = db.Column(db.String(512))
    parent_id = db.Column(db.Integer, db.ForeignKey('material_categories.id'))
    
    materials = db.relationship('Material', backref='category', lazy='dynamic')
    children = db.relationship('MaterialCategory', backref=db.backref('parent', remote_side=[id]), lazy='dynamic')
    
    def __repr__(self):
        return f'<MaterialCategory {self.name}>'


class Material(db.Model):
    __tablename__ = 'materials'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(256), nullable=False)
    code = db.Column(db.String(64), unique=True, index=True)
    spec = db.Column(db.String(256))
    unit = db.Column(db.String(32))
    category_id = db.Column(db.Integer, db.ForeignKey('material_categories.id'))
    
    stock_quantity = db.Column(db.Float, default=0.0)
    min_stock = db.Column(db.Float, default=0.0)
    max_stock = db.Column(db.Float)
    unit_price = db.Column(db.Float, default=0.0)
    
    supplier = db.Column(db.String(256))
    manufacturer = db.Column(db.String(256))
    
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    usages = db.relationship('MaterialUsage', backref='material', lazy='dynamic')
    inventory_records = db.relationship('InventoryRecord', backref='material', lazy='dynamic')
    
    def __repr__(self):
        return f'<Material {self.name}>'


class MaterialUsage(db.Model):
    __tablename__ = 'material_usages'
    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey('tickets.id'))
    material_id = db.Column(db.Integer, db.ForeignKey('materials.id'))
    
    quantity = db.Column(db.Float, nullable=False)
    unit_price = db.Column(db.Float, default=0.0)
    total_price = db.Column(db.Float, default=0.0)
    
    used_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    used_at = db.Column(db.DateTime, default=datetime.utcnow)
    remark = db.Column(db.String(512))
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<MaterialUsage {self.id}>'


class InventoryRecord(db.Model):
    __tablename__ = 'inventory_records'
    id = db.Column(db.Integer, primary_key=True)
    material_id = db.Column(db.Integer, db.ForeignKey('materials.id'))
    
    type = db.Column(db.String(32))
    quantity = db.Column(db.Float, nullable=False)
    before_quantity = db.Column(db.Float)
    after_quantity = db.Column(db.Float)
    
    operator_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    remark = db.Column(db.String(512))
    reference_no = db.Column(db.String(64))
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<InventoryRecord {self.id}>'


class RepairRecord(db.Model):
    __tablename__ = 'repair_records'
    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey('tickets.id'))
    technician_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    
    fault_analysis = db.Column(db.Text)
    solution = db.Column(db.Text)
    repair_process = db.Column(db.Text)
    
    start_time = db.Column(db.DateTime)
    end_time = db.Column(db.DateTime)
    duration = db.Column(db.Integer)
    
    is_complete = db.Column(db.Boolean, default=False)
    remark = db.Column(db.String(1024))
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<RepairRecord {self.id}>'


class Evaluation(db.Model):
    __tablename__ = 'evaluations'
    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey('tickets.id'))
    evaluator_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    
    response_speed = db.Column(db.Integer)
    service_attitude = db.Column(db.Integer)
    repair_quality = db.Column(db.Integer)
    overall_rating = db.Column(db.Integer)
    
    comment = db.Column(db.Text)
    suggestions = db.Column(db.Text)
    
    is_anonymous = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Evaluation {self.id}>'


class Archive(db.Model):
    __tablename__ = 'archives'
    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey('tickets.id'), unique=True)
    
    archive_no = db.Column(db.String(64), unique=True, index=True, nullable=False)
    title = db.Column(db.String(256), nullable=False)
    summary = db.Column(db.Text)
    
    fault_type = db.Column(db.String(128))
    fault_location = db.Column(db.String(256))
    fault_analysis = db.Column(db.Text)
    solution = db.Column(db.Text)
    repair_process = db.Column(db.Text)
    materials_used = db.Column(db.Text)
    material_cost = db.Column(db.Float, default=0.0)
    labor_cost = db.Column(db.Float, default=0.0)
    total_cost = db.Column(db.Float, default=0.0)
    
    reporter_name = db.Column(db.String(64))
    reporter_phone = db.Column(db.String(20))
    technician_name = db.Column(db.String(64))
    technician_department = db.Column(db.String(128))
    
    reported_at = db.Column(db.DateTime)
    assigned_at = db.Column(db.DateTime)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    accepted_at = db.Column(db.DateTime)
    closed_at = db.Column(db.DateTime)
    
    estimated_time = db.Column(db.Integer)
    actual_time = db.Column(db.Integer)
    
    priority = db.Column(db.String(16))
    
    rating = db.Column(db.Integer)
    evaluation_comment = db.Column(db.Text)
    evaluation_suggestions = db.Column(db.Text)
    
    is_archived_automatically = db.Column(db.Boolean, default=False)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    archived_at = db.Column(db.DateTime, default=datetime.utcnow)
    archived_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    
    def __repr__(self):
        return f'<Archive {self.archive_no}>'


class TicketLog(db.Model):
    __tablename__ = 'ticket_logs'
    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey('tickets.id'))
    
    action = db.Column(db.String(128), nullable=False)
    from_status = db.Column(db.String(32))
    to_status = db.Column(db.String(32))
    
    operator_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    operator_name = db.Column(db.String(64))
    
    remark = db.Column(db.String(1024))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<TicketLog {self.id}>'
