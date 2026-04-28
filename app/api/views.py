from datetime import datetime
from flask import jsonify, request, abort
from flask_login import login_required, current_user
from app import db
from app.api import api
from app.models import (
    Ticket, TicketStatus, TicketPriority, User, Role,
    Material, MaterialCategory, Evaluation, Archive,
    Permission, TicketLog
)
from functools import wraps


def api_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return jsonify({'error': 'Unauthorized', 'message': '请先登录'}), 401
        return f(*args, **kwargs)
    return decorated_function


def jsonify_ticket(ticket):
    return {
        'id': ticket.id,
        'ticket_no': ticket.ticket_no,
        'title': ticket.title,
        'description': ticket.description,
        'fault_type': ticket.fault_type,
        'fault_location': ticket.fault_location,
        'contact_name': ticket.contact_name,
        'contact_phone': ticket.contact_phone,
        'status': ticket.status,
        'priority': ticket.priority,
        'reporter_id': ticket.reporter_id,
        'reporter_name': ticket.reporter.name if ticket.reporter else None,
        'assigned_to_id': ticket.assigned_to_id,
        'assigned_to_name': ticket.assigned_to.name if ticket.assigned_to else None,
        'estimated_time': ticket.estimated_time,
        'actual_time': ticket.actual_time,
        'estimated_cost': ticket.estimated_cost,
        'actual_cost': ticket.actual_cost,
        'reported_at': ticket.reported_at.isoformat() if ticket.reported_at else None,
        'assigned_at': ticket.assigned_at.isoformat() if ticket.assigned_at else None,
        'started_at': ticket.started_at.isoformat() if ticket.started_at else None,
        'completed_at': ticket.completed_at.isoformat() if ticket.completed_at else None,
        'created_at': ticket.created_at.isoformat()
    }


def jsonify_material(material):
    return {
        'id': material.id,
        'name': material.name,
        'code': material.code,
        'spec': material.spec,
        'unit': material.unit,
        'category_id': material.category_id,
        'stock_quantity': material.stock_quantity,
        'min_stock': material.min_stock,
        'max_stock': material.max_stock,
        'unit_price': material.unit_price,
        'supplier': material.supplier,
        'manufacturer': material.manufacturer,
        'is_active': material.is_active
    }


@api.route('/tickets', methods=['GET'])
@api_required
def get_tickets():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    status = request.args.get('status')
    priority = request.args.get('priority')
    
    query = Ticket.query
    
    if status:
        query = query.filter_by(status=status)
    if priority:
        query = query.filter_by(priority=priority)
    
    if current_user.can(Permission.EXECUTE_REPAIR) and not current_user.is_administrator():
        query = query.filter_by(assigned_to_id=current_user.id)
    elif current_user.can(Permission.REPORT_FAULT) and not current_user.is_administrator() and not current_user.can(Permission.ASSIGN_TICKET):
        query = query.filter_by(reporter_id=current_user.id)
    
    pagination = query.order_by(Ticket.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'tickets': [jsonify_ticket(t) for t in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    })


@api.route('/tickets/<int:id>', methods=['GET'])
@api_required
def get_ticket(id):
    ticket = Ticket.query.get_or_404(id)
    
    if current_user.can(Permission.EXECUTE_REPAIR) and not current_user.is_administrator():
        if ticket.assigned_to_id != current_user.id:
            abort(403)
    elif current_user.can(Permission.REPORT_FAULT) and not current_user.is_administrator() and not current_user.can(Permission.ASSIGN_TICKET):
        if ticket.reporter_id != current_user.id:
            abort(403)
    
    return jsonify(jsonify_ticket(ticket))


@api.route('/tickets', methods=['POST'])
@api_required
def create_ticket():
    if not current_user.can(Permission.REPORT_FAULT) and not current_user.is_administrator():
        return jsonify({'error': 'Forbidden', 'message': '您没有权限上报故障'}), 403
    
    data = request.get_json()
    
    if not data or 'title' not in data or 'description' not in data:
        return jsonify({'error': 'Bad Request', 'message': '缺少必要字段'}), 400
    
    from app.tickets.views import generate_ticket_no
    
    ticket = Ticket(
        ticket_no=generate_ticket_no(),
        title=data['title'],
        description=data['description'],
        fault_type=data.get('fault_type'),
        fault_location=data.get('fault_location'),
        contact_name=data.get('contact_name') or current_user.name,
        contact_phone=data.get('contact_phone') or current_user.phone,
        priority=data.get('priority', TicketPriority.MEDIUM),
        status=TicketStatus.PENDING,
        reporter_id=current_user.id,
        reported_at=datetime.utcnow()
    )
    
    db.session.add(ticket)
    db.session.flush()
    
    log = TicketLog(
        ticket_id=ticket.id,
        action='工单创建',
        to_status=TicketStatus.PENDING,
        operator_id=current_user.id,
        operator_name=current_user.name,
        remark='通过API创建工单'
    )
    db.session.add(log)
    db.session.commit()
    
    return jsonify({
        'message': '工单创建成功',
        'ticket': jsonify_ticket(ticket)
    }), 201


@api.route('/tickets/<int:id>/status', methods=['PUT'])
@api_required
def update_ticket_status(id):
    ticket = Ticket.query.get_or_404(id)
    data = request.get_json()
    
    if not data or 'status' not in data:
        return jsonify({'error': 'Bad Request', 'message': '缺少状态字段'}), 400
    
    new_status = data['status']
    valid_statuses = [
        TicketStatus.DRAFT, TicketStatus.PENDING, TicketStatus.ASSIGNED,
        TicketStatus.IN_PROGRESS, TicketStatus.PENDING_MATERIAL,
        TicketStatus.COMPLETED, TicketStatus.ACCEPTED, TicketStatus.CLOSED,
        TicketStatus.CANCELLED
    ]
    
    if new_status not in valid_statuses:
        return jsonify({'error': 'Bad Request', 'message': '无效的状态值'}), 400
    
    old_status = ticket.status
    
    if not current_user.is_administrator():
        has_permission = False
        
        if new_status == TicketStatus.ASSIGNED:
            if current_user.can(Permission.ASSIGN_TICKET):
                has_permission = True
                ticket.assigned_at = datetime.utcnow()
        elif new_status in [TicketStatus.IN_PROGRESS, TicketStatus.PENDING_MATERIAL, TicketStatus.COMPLETED]:
            if current_user.can(Permission.EXECUTE_REPAIR) and ticket.assigned_to_id == current_user.id:
                has_permission = True
                if new_status == TicketStatus.IN_PROGRESS:
                    ticket.started_at = datetime.utcnow()
                elif new_status == TicketStatus.COMPLETED:
                    ticket.completed_at = datetime.utcnow()
        elif new_status == TicketStatus.ACCEPTED:
            if current_user.can(Permission.ACCEPT_TASK):
                has_permission = True
                ticket.accepted_at = datetime.utcnow()
        elif new_status == TicketStatus.CLOSED:
            if current_user.can(Permission.ASSIGN_TICKET):
                has_permission = True
                ticket.closed_at = datetime.utcnow()
        elif new_status == TicketStatus.CANCELLED:
            if ticket.reporter_id == current_user.id and old_status in [TicketStatus.DRAFT, TicketStatus.PENDING]:
                has_permission = True
        
        if not has_permission:
            return jsonify({'error': 'Forbidden', 'message': '您没有权限更新此工单状态'}), 403
    
    ticket.status = new_status
    
    log = TicketLog(
        ticket_id=ticket.id,
        action='状态变更',
        from_status=old_status,
        to_status=new_status,
        operator_id=current_user.id,
        operator_name=current_user.name,
        remark='通过API更新状态'
    )
    db.session.add(log)
    db.session.commit()
    
    return jsonify({
        'message': '状态更新成功',
        'old_status': old_status,
        'new_status': new_status
    })


@api.route('/materials', methods=['GET'])
@api_required
def get_materials():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    category_id = request.args.get('category', 0, type=int)
    keyword = request.args.get('keyword')
    
    query = Material.query.filter_by(is_active=True)
    
    if category_id > 0:
        query = query.filter_by(category_id=category_id)
    if keyword:
        query = query.filter(
            db.or_(
                Material.name.contains(keyword),
                Material.code.contains(keyword)
            )
        )
    
    pagination = query.order_by(Material.name).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'materials': [jsonify_material(m) for m in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    })


@api.route('/materials/<int:id>', methods=['GET'])
@api_required
def get_material(id):
    material = Material.query.get_or_404(id)
    return jsonify(jsonify_material(material))


@api.route('/users/current', methods=['GET'])
@api_required
def get_current_user():
    return jsonify({
        'id': current_user.id,
        'username': current_user.username,
        'name': current_user.name,
        'email': current_user.email,
        'phone': current_user.phone,
        'department': current_user.department,
        'role': current_user.role.name if current_user.role else None,
        'permissions': {
            'report_fault': current_user.can(Permission.REPORT_FAULT),
            'assign_ticket': current_user.can(Permission.ASSIGN_TICKET),
            'execute_repair': current_user.can(Permission.EXECUTE_REPAIR),
            'manage_materials': current_user.can(Permission.MANAGE_MATERIALS),
            'view_archives': current_user.can(Permission.VIEW_ARCHIVES),
            'is_admin': current_user.is_administrator()
        }
    })


@api.route('/stats/dashboard', methods=['GET'])
@api_required
def dashboard_stats():
    from datetime import datetime, timedelta
    from sqlalchemy import func
    
    total_tickets = Ticket.query.count()
    pending_tickets = Ticket.query.filter_by(status=TicketStatus.PENDING).count()
    in_progress_tickets = Ticket.query.filter_by(status=TicketStatus.IN_PROGRESS).count()
    completed_tickets = Ticket.query.filter_by(status=TicketStatus.COMPLETED).count()
    closed_tickets = Ticket.query.filter_by(status=TicketStatus.CLOSED).count()
    
    today = datetime.utcnow().date()
    today_start = datetime.combine(today, datetime.min.time())
    today_end = datetime.combine(today, datetime.max.time())
    
    today_tickets = Ticket.query.filter(
        Ticket.reported_at >= today_start,
        Ticket.reported_at <= today_end
    ).count()
    
    week_start = today - timedelta(days=today.weekday())
    week_start = datetime.combine(week_start, datetime.min.time())
    
    week_tickets = Ticket.query.filter(
        Ticket.reported_at >= week_start,
        Ticket.reported_at <= today_end
    ).count()
    
    low_stock_materials = Material.query.filter(
        Material.is_active == True,
        Material.stock_quantity <= Material.min_stock
    ).count()
    
    return jsonify({
        'tickets': {
            'total': total_tickets,
            'pending': pending_tickets,
            'in_progress': in_progress_tickets,
            'completed': completed_tickets,
            'closed': closed_tickets,
            'today': today_tickets,
            'this_week': week_tickets
        },
        'materials': {
            'low_stock': low_stock_materials
        }
    })


@api.route('/tickets/statuses', methods=['GET'])
@api_required
def get_statuses():
    return jsonify({
        'statuses': [
            {'value': TicketStatus.DRAFT, 'label': '草稿'},
            {'value': TicketStatus.PENDING, 'label': '待处理'},
            {'value': TicketStatus.ASSIGNED, 'label': '已派单'},
            {'value': TicketStatus.IN_PROGRESS, 'label': '处理中'},
            {'value': TicketStatus.PENDING_MATERIAL, 'label': '待耗材'},
            {'value': TicketStatus.COMPLETED, 'label': '已完成'},
            {'value': TicketStatus.ACCEPTED, 'label': '已验收'},
            {'value': TicketStatus.CLOSED, 'label': '已关闭'},
            {'value': TicketStatus.CANCELLED, 'label': '已取消'}
        ],
        'priorities': [
            {'value': TicketPriority.LOW, 'label': '低'},
            {'value': TicketPriority.MEDIUM, 'label': '中'},
            {'value': TicketPriority.HIGH, 'label': '高'},
            {'value': TicketPriority.URGENT, 'label': '紧急'}
        ]
    })
