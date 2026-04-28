from datetime import datetime
from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from app import db
from app.tickets import tickets
from app.forms import TicketForm, TicketAssignForm, RepairRecordForm, MaterialUsageForm, EvaluationForm
from app.models import (
    Ticket, TicketStatus, TicketPriority, TicketLog, 
    User, Role, RepairRecord, MaterialUsage, Material, 
    InventoryRecord, Evaluation, Archive, Permission
)


def log_ticket(ticket_id, action, from_status=None, to_status=None, remark='', commit=True):
    log = TicketLog(
        ticket_id=ticket_id,
        action=action,
        from_status=from_status,
        to_status=to_status,
        operator_id=current_user.id if current_user.is_authenticated else None,
        operator_name=current_user.name if current_user.is_authenticated else '',
        remark=remark
    )
    db.session.add(log)
    if commit:
        db.session.commit()


def generate_ticket_no():
    now = datetime.now()
    date_str = now.strftime('%Y%m%d')
    count = Ticket.query.filter(
        Ticket.ticket_no.like(f'T{date_str}%')
    ).count() + 1
    return f'T{date_str}{count:04d}'


def is_ticket_archived(ticket_id):
    return Archive.query.filter_by(ticket_id=ticket_id).first() is not None


def calculate_labor_cost(ticket):
    if not ticket.actual_time:
        repair_record = RepairRecord.query.filter_by(ticket_id=ticket.id, is_complete=True).order_by(RepairRecord.id.desc()).first()
        if repair_record and repair_record.duration:
            ticket.actual_time = repair_record.duration
    
    if ticket.actual_time and ticket.actual_time > 0:
        hourly_rate = 50.0
        return round(ticket.actual_time / 60.0 * hourly_rate, 2)
    return 0.0


def create_archive(ticket, evaluation=None, is_manual=False, archived_by=None):
    if is_ticket_archived(ticket.id):
        return None, '该工单已存在档案记录'
    
    materials = MaterialUsage.query.filter_by(ticket_id=ticket.id).all()
    materials_list = []
    material_cost = 0.0
    
    for m in materials:
        mat = Material.query.get(m.material_id)
        if mat:
            materials_list.append(f'{mat.name} (规格:{mat.spec or "无"}) x {m.quantity}')
            material_cost += m.total_price or (m.quantity * mat.unit_price)
    
    material_cost = round(material_cost, 2)
    labor_cost = calculate_labor_cost(ticket)
    total_cost = round(material_cost + labor_cost, 2)
    
    repair_record = RepairRecord.query.filter_by(ticket_id=ticket.id, is_complete=True).order_by(RepairRecord.id.desc()).first()
    
    assigned_user = User.query.get(ticket.assigned_to_id)
    
    if not evaluation:
        evaluation = Evaluation.query.filter_by(ticket_id=ticket.id).order_by(Evaluation.id.desc()).first()
    
    archive = Archive(
        ticket_id=ticket.id,
        archive_no=f'A{ticket.ticket_no}',
        title=ticket.title,
        summary=ticket.description,
        
        fault_type=ticket.fault_type,
        fault_location=ticket.fault_location,
        fault_analysis=repair_record.fault_analysis if repair_record else None,
        solution=repair_record.solution if repair_record else ticket.description,
        repair_process=repair_record.repair_process if repair_record else None,
        materials_used='; '.join(materials_list) if materials_list else None,
        material_cost=material_cost,
        labor_cost=labor_cost,
        total_cost=total_cost,
        
        reporter_name=ticket.contact_name or (ticket.reporter.name if ticket.reporter else None),
        reporter_phone=ticket.contact_phone,
        technician_name=assigned_user.name if assigned_user else None,
        technician_department=assigned_user.department if assigned_user else None,
        
        reported_at=ticket.reported_at,
        assigned_at=ticket.assigned_at,
        started_at=ticket.started_at,
        completed_at=ticket.completed_at,
        accepted_at=ticket.accepted_at,
        closed_at=ticket.closed_at,
        
        estimated_time=ticket.estimated_time,
        actual_time=ticket.actual_time,
        
        priority=ticket.priority,
        
        rating=evaluation.overall_rating if evaluation else None,
        evaluation_comment=evaluation.comment if evaluation else None,
        evaluation_suggestions=evaluation.suggestions if evaluation else None,
        
        is_archived_automatically=not is_manual,
        archived_at=datetime.utcnow(),
        archived_by_id=archived_by or (current_user.id if current_user.is_authenticated else None)
    )
    
    db.session.add(archive)
    return archive, None


@tickets.route('/')
@login_required
def index():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', '')
    priority = request.args.get('priority', '')
    
    query = Ticket.query
    
    if status:
        query = query.filter_by(status=status)
    if priority:
        query = query.filter_by(priority=priority)
    
    if current_user.role and current_user.role.name == '维修人员':
        query = query.filter_by(assigned_to_id=current_user.id)
    elif current_user.role and current_user.role.name == '业主':
        query = query.filter_by(reporter_id=current_user.id)
    
    pagination = query.order_by(Ticket.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    ticket_list = pagination.items
    
    return render_template('ticket/list.html',
                         tickets=ticket_list,
                         pagination=pagination,
                         current_status=status,
                         current_priority=priority,
                         TicketStatus=TicketStatus,
                         TicketPriority=TicketPriority)


@tickets.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    form = TicketForm()
    if form.validate_on_submit():
        ticket = Ticket(
            ticket_no=generate_ticket_no(),
            title=form.title.data,
            description=form.description.data,
            fault_type=form.fault_type.data,
            fault_location=form.fault_location.data,
            contact_name=form.contact_name.data or current_user.name,
            contact_phone=form.contact_phone.data or current_user.phone,
            priority=form.priority.data,
            status=TicketStatus.PENDING,
            reporter_id=current_user.id,
            reported_at=datetime.utcnow()
        )
        db.session.add(ticket)
        db.session.flush()
        
        log_ticket(ticket.id, '故障上报', to_status=TicketStatus.PENDING, 
                   remark=f'{current_user.name} 上报故障: {ticket.title}', commit=False)
        
        db.session.commit()
        
        flash('故障上报成功！工单号：' + ticket.ticket_no, 'success')
        return redirect(url_for('tickets.detail', id=ticket.id))
    
    return render_template('ticket/create.html', form=form)


@tickets.route('/<int:id>')
@login_required
def detail(id):
    ticket = Ticket.query.get_or_404(id)
    logs = TicketLog.query.filter_by(ticket_id=id).order_by(TicketLog.created_at.desc()).all()
    repair_records = RepairRecord.query.filter_by(ticket_id=id).order_by(RepairRecord.created_at.desc()).all()
    material_usages = MaterialUsage.query.filter_by(ticket_id=id).order_by(MaterialUsage.created_at.desc()).all()
    evaluations = Evaluation.query.filter_by(ticket_id=id).order_by(Evaluation.created_at.desc()).all()
    
    can_assign = current_user.can(Permission.ASSIGN_TICKET) or current_user.is_administrator()
    can_execute = (current_user.id == ticket.assigned_to_id) or current_user.is_administrator()
    can_evaluate = (current_user.id == ticket.reporter_id) and (ticket.status == TicketStatus.COMPLETED)
    can_archive = (ticket.status in [TicketStatus.COMPLETED, TicketStatus.ACCEPTED, TicketStatus.CLOSED]) and \
                  (can_assign or current_user.is_administrator())
    
    is_archived_val = is_ticket_archived(ticket.id)
    can_manual_archive = can_archive and not is_archived_val
    
    return render_template('ticket/detail.html',
                         ticket=ticket,
                         logs=logs,
                         repair_records=repair_records,
                         material_usages=material_usages,
                         evaluations=evaluations,
                         can_assign=can_assign,
                         can_execute=can_execute,
                         can_evaluate=can_evaluate,
                         can_manual_archive=can_manual_archive,
                         is_archived=is_archived_val,
                         TicketStatus=TicketStatus)


@tickets.route('/<int:id>/assign', methods=['GET', 'POST'])
@login_required
def assign(id):
    ticket = Ticket.query.get_or_404(id)
    
    if ticket.status not in [TicketStatus.PENDING, TicketStatus.DRAFT]:
        flash('该工单状态不允许派单。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    form = TicketAssignForm()
    if form.validate_on_submit():
        old_status = ticket.status
        ticket.assigned_to_id = form.assigned_to_id.data
        ticket.estimated_time = form.estimated_time.data
        ticket.estimated_cost = form.estimated_cost.data
        ticket.status = TicketStatus.ASSIGNED
        ticket.assigned_at = datetime.utcnow()
        
        db.session.flush()
        
        assigned_user = User.query.get(form.assigned_to_id.data)
        log_ticket(ticket.id, '工单派单', 
                   from_status=old_status,
                   to_status=TicketStatus.ASSIGNED,
                   remark=f'派单给: {assigned_user.name if assigned_user else "未知"}',
                   commit=False)
        
        db.session.commit()
        
        flash('工单已派发。', 'success')
        return redirect(url_for('tickets.detail', id=id))
    
    return render_template('ticket/assign.html', form=form, ticket=ticket)


@tickets.route('/<int:id>/start')
@login_required
def start(id):
    ticket = Ticket.query.get_or_404(id)
    
    if ticket.status != TicketStatus.ASSIGNED:
        flash('该工单状态不允许开始维修。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    if ticket.assigned_to_id != current_user.id and not current_user.is_administrator():
        flash('您没有权限处理此工单。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    old_status = ticket.status
    ticket.status = TicketStatus.IN_PROGRESS
    ticket.started_at = datetime.utcnow()
    
    repair_record = RepairRecord(
        ticket_id=ticket.id,
        technician_id=current_user.id,
        start_time=datetime.utcnow()
    )
    db.session.add(repair_record)
    db.session.flush()
    
    log_ticket(ticket.id, '开始维修', 
               from_status=old_status,
               to_status=TicketStatus.IN_PROGRESS,
               remark=f'{current_user.name} 开始维修',
               commit=False)
    
    db.session.commit()
    
    flash('已开始维修。', 'success')
    return redirect(url_for('tickets.detail', id=id))


@tickets.route('/<int:id>/record', methods=['GET', 'POST'])
@login_required
def record(id):
    ticket = Ticket.query.get_or_404(id)
    
    if ticket.status != TicketStatus.IN_PROGRESS:
        flash('该工单不在维修中状态。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    repair_record = RepairRecord.query.filter_by(ticket_id=id).order_by(RepairRecord.id.desc()).first()
    
    form = RepairRecordForm(obj=repair_record)
    if form.validate_on_submit():
        if not repair_record:
            repair_record = RepairRecord(
                ticket_id=ticket.id,
                technician_id=current_user.id
            )
            db.session.add(repair_record)
        
        repair_record.fault_analysis = form.fault_analysis.data
        repair_record.solution = form.solution.data
        repair_record.repair_process = form.repair_process.data
        
        db.session.flush()
        
        log_ticket(ticket.id, '更新维修记录', remark=f'{current_user.name} 更新维修记录', commit=False)
        db.session.commit()
        
        flash('维修记录已更新。', 'success')
        return redirect(url_for('tickets.detail', id=id))
    
    return render_template('ticket/record.html', form=form, ticket=ticket)


@tickets.route('/<int:id>/material', methods=['GET', 'POST'])
@login_required
def material(id):
    ticket = Ticket.query.get_or_404(id)
    
    if ticket.status not in [TicketStatus.IN_PROGRESS, TicketStatus.PENDING_MATERIAL]:
        flash('该工单状态不允许领用耗材。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    form = MaterialUsageForm()
    if form.validate_on_submit():
        mat_obj = Material.query.get(form.material_id.data)
        if not mat_obj:
            flash('耗材不存在。', 'danger')
            return redirect(url_for('tickets.material', id=id))
        
        if mat_obj.stock_quantity < form.quantity.data:
            flash('库存不足。当前库存：' + str(mat_obj.stock_quantity), 'danger')
            return redirect(url_for('tickets.material', id=id))
        
        total_price = form.quantity.data * mat_obj.unit_price
        
        usage = MaterialUsage(
            ticket_id=ticket.id,
            material_id=mat_obj.id,
            quantity=form.quantity.data,
            unit_price=mat_obj.unit_price,
            total_price=total_price,
            used_by_id=current_user.id,
            remark=form.remark.data
        )
        db.session.add(usage)
        
        before_qty = mat_obj.stock_quantity
        mat_obj.stock_quantity -= form.quantity.data
        
        inventory = InventoryRecord(
            material_id=mat_obj.id,
            type='出库',
            quantity=form.quantity.data,
            before_quantity=before_qty,
            after_quantity=mat_obj.stock_quantity,
            operator_id=current_user.id,
            remark=form.remark.data or f'工单 {ticket.ticket_no} 领用',
            reference_no=ticket.ticket_no
        )
        db.session.add(inventory)
        
        old_status = ticket.status
        ticket.status = TicketStatus.IN_PROGRESS
        
        db.session.flush()
        
        log_ticket(ticket.id, '耗材领用',
                   from_status=old_status,
                   to_status=TicketStatus.IN_PROGRESS,
                   remark=f'领用 {mat_obj.name} x {form.quantity.data}',
                   commit=False)
        
        db.session.commit()
        
        flash('耗材领用成功。', 'success')
        return redirect(url_for('tickets.detail', id=id))
    
    usages = MaterialUsage.query.filter_by(ticket_id=id).order_by(MaterialUsage.created_at.desc()).all()
    return render_template('ticket/material.html', form=form, ticket=ticket, usages=usages)


@tickets.route('/<int:id>/complete')
@login_required
def complete(id):
    ticket = Ticket.query.get_or_404(id)
    
    if ticket.status != TicketStatus.IN_PROGRESS:
        flash('该工单状态不允许完成。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    if ticket.assigned_to_id != current_user.id and not current_user.is_administrator():
        flash('您没有权限处理此工单。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    repair_record = RepairRecord.query.filter_by(ticket_id=id).order_by(RepairRecord.id.desc()).first()
    
    old_status = ticket.status
    ticket.status = TicketStatus.COMPLETED
    ticket.completed_at = datetime.utcnow()
    
    if repair_record:
        repair_record.end_time = datetime.utcnow()
        repair_record.is_complete = True
        if repair_record.start_time:
            duration = (repair_record.end_time - repair_record.start_time).total_seconds() / 60
            repair_record.duration = int(duration)
            ticket.actual_time = ticket.actual_time or int(duration)
    
    db.session.flush()
    
    log_ticket(ticket.id, '完成维修',
               from_status=old_status,
               to_status=TicketStatus.COMPLETED,
               remark=f'{current_user.name} 完成维修',
               commit=False)
    
    db.session.commit()
    
    flash('维修已完成，等待验收。', 'success')
    return redirect(url_for('tickets.detail', id=id))


@tickets.route('/<int:id>/accept')
@login_required
def accept(id):
    ticket = Ticket.query.get_or_404(id)
    
    if ticket.status != TicketStatus.COMPLETED:
        flash('该工单状态不允许验收。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    old_status = ticket.status
    ticket.status = TicketStatus.ACCEPTED
    ticket.accepted_at = datetime.utcnow()
    
    archive_created = False
    archive_obj = None
    if not is_ticket_archived(ticket.id):
        archive_obj, error = create_archive(ticket, is_manual=False, archived_by=current_user.id)
        if archive_obj:
            archive_created = True
    
    db.session.flush()
    
    if archive_created and archive_obj:
        log_ticket(ticket.id, '验收通过并自动归档',
                   from_status=old_status,
                   to_status=TicketStatus.ACCEPTED,
                   remark=f'{current_user.name} 验收通过，已自动生成档案 (档案号: {archive_obj.archive_no})',
                   commit=False)
    else:
        log_ticket(ticket.id, '验收通过',
                   from_status=old_status,
                   to_status=TicketStatus.ACCEPTED,
                   remark=f'{current_user.name} 验收通过',
                   commit=False)
    
    db.session.commit()
    
    if archive_created:
        flash('验收通过，已自动生成维修档案。', 'success')
    else:
        flash('验收通过。', 'success')
    return redirect(url_for('tickets.detail', id=id))


@tickets.route('/<int:id>/evaluate', methods=['GET', 'POST'])
@login_required
def evaluate(id):
    ticket = Ticket.query.get_or_404(id)
    
    if ticket.status not in [TicketStatus.COMPLETED, TicketStatus.ACCEPTED]:
        flash('该工单状态不允许评价。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    existing_evaluation = Evaluation.query.filter_by(ticket_id=id, evaluator_id=current_user.id).first()
    if existing_evaluation:
        flash('您已对该工单进行评价。', 'warning')
        return redirect(url_for('tickets.detail', id=id))
    
    form = EvaluationForm()
    if form.validate_on_submit():
        evaluation = Evaluation(
            ticket_id=ticket.id,
            evaluator_id=current_user.id,
            response_speed=form.response_speed.data,
            service_attitude=form.service_attitude.data,
            repair_quality=form.repair_quality.data,
            overall_rating=form.overall_rating.data,
            comment=form.comment.data,
            suggestions=form.suggestions.data,
            is_anonymous=form.is_anonymous.data
        )
        db.session.add(evaluation)
        
        old_status = ticket.status
        ticket.status = TicketStatus.CLOSED
        ticket.closed_at = datetime.utcnow()
        
        archive_created = False
        archive_obj = None
        if not is_ticket_archived(ticket.id):
            archive_obj, error = create_archive(ticket, evaluation, is_manual=False, archived_by=current_user.id)
            if archive_obj:
                archive_created = True
        
        db.session.flush()
        
        if archive_created and archive_obj:
            log_ticket(ticket.id, '服务评价并自动归档',
                       from_status=old_status,
                       to_status=TicketStatus.CLOSED,
                       remark=f'{current_user.name} 完成评价，已自动生成档案并关闭工单',
                       commit=False)
        else:
            log_ticket(ticket.id, '服务评价',
                       from_status=old_status,
                       to_status=TicketStatus.CLOSED,
                       remark=f'{current_user.name} 完成评价并关闭工单',
                       commit=False)
        
        db.session.commit()
        
        if archive_created:
            flash('评价已提交，已自动生成维修档案，工单已关闭。', 'success')
        else:
            flash('评价已提交，工单已关闭。', 'success')
        return redirect(url_for('tickets.detail', id=id))
    
    return render_template('ticket/evaluate.html', form=form, ticket=ticket)


@tickets.route('/<int:id>/archive', methods=['POST'])
@login_required
def manual_archive(id):
    ticket = Ticket.query.get_or_404(id)
    
    if ticket.status not in [TicketStatus.COMPLETED, TicketStatus.ACCEPTED, TicketStatus.CLOSED]:
        flash('该工单状态不允许归档。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    if is_ticket_archived(ticket.id):
        flash('该工单已存在档案记录。', 'warning')
        return redirect(url_for('tickets.detail', id=id))
    
    archive_obj, error = create_archive(ticket, is_manual=True, archived_by=current_user.id)
    
    if archive_obj:
        db.session.flush()
        log_ticket(ticket.id, '手动归档',
                   remark=f'{current_user.name} 手动创建档案 (档案号: {archive_obj.archive_no})',
                   commit=False)
        db.session.commit()
        flash(f'手动归档成功！档案号：{archive_obj.archive_no}', 'success')
    else:
        flash(f'归档失败：{error or "未知错误"}', 'danger')
    
    return redirect(url_for('tickets.detail', id=id))


@tickets.route('/<int:id>/cancel')
@login_required
def cancel(id):
    ticket = Ticket.query.get_or_404(id)
    
    if ticket.status in [TicketStatus.IN_PROGRESS, TicketStatus.COMPLETED, 
                         TicketStatus.ACCEPTED, TicketStatus.CLOSED]:
        flash('该工单状态不允许取消。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    if ticket.reporter_id != current_user.id and not current_user.is_administrator():
        flash('您没有权限取消此工单。', 'danger')
        return redirect(url_for('tickets.detail', id=id))
    
    old_status = ticket.status
    ticket.status = TicketStatus.CANCELLED
    
    db.session.flush()
    log_ticket(ticket.id, '取消工单',
               from_status=old_status,
               to_status=TicketStatus.CANCELLED,
               remark=f'{current_user.name} 取消工单',
               commit=False)
    db.session.commit()
    
    flash('工单已取消。', 'success')
    return redirect(url_for('tickets.index'))
