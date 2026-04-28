from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from app import db
from app.main import main
from app.models import Ticket, TicketStatus, User, Material, Evaluation
from datetime import datetime, timedelta
from sqlalchemy import func


@main.route('/')
@main.route('/index')
@login_required
def index():
    total_tickets = Ticket.query.count()
    pending_tickets = Ticket.query.filter_by(status=TicketStatus.PENDING).count()
    in_progress_tickets = Ticket.query.filter_by(status=TicketStatus.IN_PROGRESS).count()
    completed_tickets = Ticket.query.filter_by(status=TicketStatus.COMPLETED).count()
    closed_tickets = Ticket.query.filter_by(status=TicketStatus.CLOSED).count()
    
    recent_tickets = Ticket.query.order_by(Ticket.created_at.desc()).limit(10).all()
    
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
    ).all()
    
    stats = {
        'total': total_tickets,
        'pending': pending_tickets,
        'in_progress': in_progress_tickets,
        'completed': completed_tickets,
        'closed': closed_tickets,
        'today': today_tickets,
        'week': week_tickets
    }
    
    return render_template('index.html', 
                         stats=stats,
                         recent_tickets=recent_tickets,
                         low_stock_materials=low_stock_materials,
                         TicketStatus=TicketStatus)


@main.route('/dashboard')
@login_required
def dashboard():
    return redirect(url_for('main.index'))


@main.route('/users')
@login_required
def user_list():
    from app.decorators import admin_required
    if not current_user.is_administrator() and not current_user.can(0x02):
        flash('您没有权限查看用户列表。', 'danger')
        return redirect(url_for('main.index'))
    
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template('user/list.html', users=users)


@main.route('/user/<int:id>')
@login_required
def user_detail(id):
    user = User.query.get_or_404(id)
    
    if not current_user.is_administrator() and current_user.id != id:
        flash('您没有权限查看该用户信息。', 'danger')
        return redirect(url_for('main.index'))
    
    tickets = Ticket.query.filter(
        (Ticket.reporter_id == id) | (Ticket.assigned_to_id == id)
    ).order_by(Ticket.created_at.desc()).limit(20).all()
    
    return render_template('user/detail.html', user=user, tickets=tickets)
