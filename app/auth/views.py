from datetime import datetime
from flask import render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user
from app import db
from app.auth import auth
from app.forms import LoginForm, RegistrationForm, UserEditForm, PasswordForm
from app.models import User, Role


@auth.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user is None or not user.verify_password(form.password.data):
            flash('用户名或密码无效。', 'danger')
            return redirect(url_for('auth.login'))
        if not user.is_active:
            flash('账户已被禁用，请联系管理员。', 'danger')
            return redirect(url_for('auth.login'))
        
        login_user(user, remember=form.remember_me.data)
        next_page = request.args.get('next')
        if not next_page or not next_page.startswith('/'):
            next_page = url_for('main.index')
        return redirect(next_page)
    
    return render_template('auth/login.html', form=form)


@auth.route('/logout')
@login_required
def logout():
    logout_user()
    flash('您已成功退出登录。', 'info')
    return redirect(url_for('auth.login'))


@auth.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    
    form = RegistrationForm()
    if form.validate_on_submit():
        owner_role = Role.query.filter_by(name='业主').first()
        if not owner_role:
            owner_role = Role.query.first()
        
        user = User(
            username=form.username.data,
            email=form.email.data,
            name=form.name.data,
            phone=form.phone.data,
            role_id=owner_role.id if owner_role else None,
            is_active=True
        )
        user.password = form.password.data
        db.session.add(user)
        db.session.commit()
        flash('注册成功！请登录。', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('auth/register.html', form=form)


@auth.route('/profile')
@login_required
def profile():
    return render_template('auth/profile.html')


@auth.route('/profile/edit', methods=['GET', 'POST'])
@login_required
def edit_profile():
    form = UserEditForm(obj=current_user)
    form.role_id.choices = [(current_user.role_id, current_user.role.name if current_user.role else '无')]
    del form.role_id
    
    if form.validate_on_submit():
        current_user.email = form.email.data
        current_user.name = form.name.data
        current_user.phone = form.phone.data
        current_user.department = form.department.data
        db.session.commit()
        flash('个人信息已更新。', 'success')
        return redirect(url_for('auth.profile'))
    
    return render_template('auth/edit_profile.html', form=form)


@auth.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    form = PasswordForm()
    if form.validate_on_submit():
        if not current_user.verify_password(form.old_password.data):
            flash('原密码不正确。', 'danger')
            return redirect(url_for('auth.change_password'))
        
        current_user.password = form.new_password.data
        db.session.commit()
        flash('密码已修改。', 'success')
        return redirect(url_for('auth.profile'))
    
    return render_template('auth/change_password.html', form=form)
