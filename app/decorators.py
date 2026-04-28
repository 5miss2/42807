from functools import wraps
from flask import abort, flash, redirect, url_for
from flask_login import current_user
from app.models import Permission


def permission_required(permission):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                flash('请先登录。', 'warning')
                return redirect(url_for('auth.login'))
            if not current_user.can(permission):
                flash('您没有权限执行此操作。', 'danger')
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def admin_required(f):
    return permission_required(Permission.ADMINISTER)(f)
