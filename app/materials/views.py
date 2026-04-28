from datetime import datetime
from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from app import db
from app.materials import materials
from app.forms import MaterialForm, MaterialCategoryForm, InventoryForm
from app.models import (
    Material, MaterialCategory, InventoryRecord, 
    Permission, Ticket, MaterialUsage
)


@materials.route('/')
@login_required
def index():
    page = request.args.get('page', 1, type=int)
    category_id = request.args.get('category', 0, type=int)
    
    query = Material.query.filter_by(is_active=True)
    
    if category_id > 0:
        query = query.filter_by(category_id=category_id)
    
    pagination = query.order_by(Material.name).paginate(
        page=page, per_page=20, error_out=False
    )
    material_list = pagination.items
    
    categories = MaterialCategory.query.order_by(MaterialCategory.name).all()
    
    return render_template('material/list.html',
                         materials=material_list,
                         pagination=pagination,
                         categories=categories,
                         current_category=category_id)


@materials.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    if not current_user.can(Permission.MANAGE_MATERIALS) and not current_user.is_administrator():
        flash('您没有权限管理耗材。', 'danger')
        return redirect(url_for('materials.index'))
    
    form = MaterialForm()
    if form.validate_on_submit():
        category_id = form.category_id.data if form.category_id.data > 0 else None
        
        material = Material(
            name=form.name.data,
            code=form.code.data,
            spec=form.spec.data,
            unit=form.unit.data,
            category_id=category_id,
            unit_price=form.unit_price.data,
            min_stock=form.min_stock.data,
            max_stock=form.max_stock.data,
            supplier=form.supplier.data,
            manufacturer=form.manufacturer.data,
            is_active=form.is_active.data
        )
        db.session.add(material)
        db.session.commit()
        
        flash('耗材创建成功。', 'success')
        return redirect(url_for('materials.detail', id=material.id))
    
    return render_template('material/create.html', form=form)


@materials.route('/<int:id>')
@login_required
def detail(id):
    material = Material.query.get_or_404(id)
    
    inventory_records = InventoryRecord.query.filter_by(
        material_id=id
    ).order_by(InventoryRecord.created_at.desc()).limit(50).all()
    
    usages = MaterialUsage.query.filter_by(
        material_id=id
    ).order_by(MaterialUsage.created_at.desc()).limit(50).all()
    
    return render_template('material/detail.html',
                         material=material,
                         inventory_records=inventory_records,
                         usages=usages)


@materials.route('/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit(id):
    if not current_user.can(Permission.MANAGE_MATERIALS) and not current_user.is_administrator():
        flash('您没有权限管理耗材。', 'danger')
        return redirect(url_for('materials.index'))
    
    material = Material.query.get_or_404(id)
    form = MaterialForm(obj=material)
    
    if form.validate_on_submit():
        material.name = form.name.data
        material.code = form.code.data
        material.spec = form.spec.data
        material.unit = form.unit.data
        material.category_id = form.category_id.data if form.category_id.data > 0 else None
        material.unit_price = form.unit_price.data
        material.min_stock = form.min_stock.data
        material.max_stock = form.max_stock.data
        material.supplier = form.supplier.data
        material.manufacturer = form.manufacturer.data
        material.is_active = form.is_active.data
        
        db.session.commit()
        flash('耗材信息已更新。', 'success')
        return redirect(url_for('materials.detail', id=material.id))
    
    return render_template('material/edit.html', form=form, material=material)


@materials.route('/<int:id>/stock-in', methods=['GET', 'POST'])
@login_required
def stock_in(id):
    if not current_user.can(Permission.MANAGE_MATERIALS) and not current_user.is_administrator():
        flash('您没有权限管理耗材库存。', 'danger')
        return redirect(url_for('materials.index'))
    
    material = Material.query.get_or_404(id)
    form = InventoryForm()
    
    if form.validate_on_submit():
        before_qty = material.stock_quantity
        material.stock_quantity += form.quantity.data
        
        record = InventoryRecord(
            material_id=material.id,
            type='入库',
            quantity=form.quantity.data,
            before_quantity=before_qty,
            after_quantity=material.stock_quantity,
            operator_id=current_user.id,
            remark=form.remark.data
        )
        db.session.add(record)
        db.session.commit()
        
        flash('入库成功。', 'success')
        return redirect(url_for('materials.detail', id=material.id))
    
    return render_template('material/stock_in.html', form=form, material=material)


@materials.route('/categories')
@login_required
def categories():
    if not current_user.can(Permission.MANAGE_MATERIALS) and not current_user.is_administrator():
        flash('您没有权限查看分类。', 'danger')
        return redirect(url_for('materials.index'))
    
    categories = MaterialCategory.query.order_by(MaterialCategory.name).all()
    return render_template('material/categories.html', categories=categories)


@materials.route('/categories/create', methods=['GET', 'POST'])
@login_required
def create_category():
    if not current_user.can(Permission.MANAGE_MATERIALS) and not current_user.is_administrator():
        flash('您没有权限管理分类。', 'danger')
        return redirect(url_for('materials.index'))
    
    form = MaterialCategoryForm()
    if form.validate_on_submit():
        parent_id = form.parent_id.data if form.parent_id.data > 0 else None
        
        category = MaterialCategory(
            name=form.name.data,
            code=form.code.data,
            description=form.description.data,
            parent_id=parent_id
        )
        db.session.add(category)
        db.session.commit()
        
        flash('分类创建成功。', 'success')
        return redirect(url_for('materials.categories'))
    
    return render_template('material/create_category.html', form=form)


@materials.route('/low-stock')
@login_required
def low_stock():
    materials = Material.query.filter(
        Material.is_active == True,
        Material.stock_quantity <= Material.min_stock
    ).order_by(Material.stock_quantity).all()
    
    return render_template('material/low_stock.html', materials=materials)
