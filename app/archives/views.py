from datetime import datetime
from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from app import db
from app.archives import archives
from app.models import Archive, Permission, Ticket, User


@archives.route('/')
@login_required
def index():
    if not current_user.can(Permission.VIEW_ARCHIVES) and not current_user.is_administrator():
        flash('您没有权限查看档案。', 'danger')
        return redirect(url_for('main.index'))
    
    page = request.args.get('page', 1, type=int)
    keyword = request.args.get('keyword', '')
    rating = request.args.get('rating', 0, type=int)
    
    query = Archive.query
    
    if keyword:
        query = query.filter(
            db.or_(
                Archive.title.contains(keyword),
                Archive.archive_no.contains(keyword),
                Archive.fault_type.contains(keyword)
            )
        )
    
    if rating > 0:
        query = query.filter_by(rating=rating)
    
    pagination = query.order_by(Archive.archived_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    archive_list = pagination.items
    
    return render_template('archive/list.html',
                         archives=archive_list,
                         pagination=pagination,
                         keyword=keyword,
                         rating=rating)


@archives.route('/<int:id>')
@login_required
def detail(id):
    if not current_user.can(Permission.VIEW_ARCHIVES) and not current_user.is_administrator():
        flash('您没有权限查看档案。', 'danger')
        return redirect(url_for('main.index'))
    
    archive = Archive.query.get_or_404(id)
    
    ticket = None
    if archive.ticket_id:
        ticket = Ticket.query.get(archive.ticket_id)
    
    return render_template('archive/detail.html',
                         archive=archive,
                         ticket=ticket)


@archives.route('/search')
@login_required
def search():
    if not current_user.can(Permission.VIEW_ARCHIVES) and not current_user.is_administrator():
        flash('您没有权限查看档案。', 'danger')
        return redirect(url_for('main.index'))
    
    return redirect(url_for('archives.index', **request.args))


@archives.route('/stats')
@login_required
def stats():
    if not current_user.can(Permission.VIEW_ARCHIVES) and not current_user.is_administrator():
        flash('您没有权限查看档案统计。', 'danger')
        return redirect(url_for('main.index'))
    
    total_archives = Archive.query.count()
    
    from sqlalchemy import func
    
    rating_stats = db.session.query(
        Archive.rating,
        func.count(Archive.id)
    ).filter(Archive.rating.isnot(None)).group_by(Archive.rating).all()
    
    fault_type_stats = db.session.query(
        Archive.fault_type,
        func.count(Archive.id)
    ).filter(Archive.fault_type.isnot(None)).group_by(Archive.fault_type).all()
    
    total_cost = db.session.query(func.sum(Archive.total_cost)).scalar() or 0
    
    return render_template('archive/stats.html',
                         total_archives=total_archives,
                         rating_stats=rating_stats,
                         fault_type_stats=fault_type_stats,
                         total_cost=total_cost)
