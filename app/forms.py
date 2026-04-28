from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField, TextAreaField, \
    SelectField, IntegerField, FloatField, DateField, DateTimeField
from wtforms.validators import DataRequired, Length, Email, EqualTo, Optional
from app.models import User, Role, TicketStatus, TicketPriority


class LoginForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(1, 64)])
    password = PasswordField('密码', validators=[DataRequired()])
    remember_me = BooleanField('记住我')
    submit = SubmitField('登录')


class RegistrationForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(1, 64)])
    email = StringField('邮箱', validators=[DataRequired(), Email()])
    password = PasswordField('密码', validators=[DataRequired()])
    password2 = PasswordField('确认密码', validators=[DataRequired(), EqualTo('password')])
    name = StringField('姓名', validators=[DataRequired(), Length(1, 64)])
    phone = StringField('电话', validators=[Optional(), Length(1, 20)])
    submit = SubmitField('注册')


class UserEditForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(1, 64)])
    email = StringField('邮箱', validators=[DataRequired(), Email()])
    name = StringField('姓名', validators=[DataRequired(), Length(1, 64)])
    phone = StringField('电话', validators=[Optional(), Length(1, 20)])
    department = StringField('部门', validators=[Optional(), Length(1, 128)])
    role_id = SelectField('角色', coerce=int, validators=[DataRequired()])
    is_active = BooleanField('激活状态')
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(UserEditForm, self).__init__(*args, **kwargs)
        self.role_id.choices = [(r.id, r.name) for r in Role.query.order_by(Role.name).all()]


class PasswordForm(FlaskForm):
    old_password = PasswordField('原密码', validators=[DataRequired()])
    new_password = PasswordField('新密码', validators=[DataRequired()])
    new_password2 = PasswordField('确认新密码', validators=[DataRequired(), EqualTo('new_password')])
    submit = SubmitField('修改密码')


class TicketForm(FlaskForm):
    title = StringField('标题', validators=[DataRequired(), Length(1, 256)])
    description = TextAreaField('故障描述', validators=[DataRequired()])
    fault_type = StringField('故障类型', validators=[Optional(), Length(1, 128)])
    fault_location = StringField('故障位置', validators=[Optional(), Length(1, 256)])
    contact_name = StringField('联系人', validators=[Optional(), Length(1, 64)])
    contact_phone = StringField('联系电话', validators=[Optional(), Length(1, 20)])
    priority = SelectField('优先级', validators=[DataRequired()],
                          choices=[(TicketPriority.LOW, '低'),
                                   (TicketPriority.MEDIUM, '中'),
                                   (TicketPriority.HIGH, '高'),
                                   (TicketPriority.URGENT, '紧急')])
    submit = SubmitField('提交')


class TicketAssignForm(FlaskForm):
    assigned_to_id = SelectField('指派维修人员', coerce=int, validators=[DataRequired()])
    estimated_time = IntegerField('预计工时(分钟)', validators=[Optional()])
    estimated_cost = FloatField('预计费用', validators=[Optional()])
    remark = TextAreaField('备注', validators=[Optional()])
    submit = SubmitField('派单')
    
    def __init__(self, *args, **kwargs):
        super(TicketAssignForm, self).__init__(*args, **kwargs)
        from app.models import User, Role
        repair_role = Role.query.filter_by(name='维修人员').first()
        if repair_role:
            users = User.query.filter_by(role_id=repair_role.id, is_active=True).order_by(User.name).all()
        else:
            users = User.query.filter_by(is_active=True).order_by(User.name).all()
        self.assigned_to_id.choices = [(u.id, f'{u.name} ({u.department or ""})') for u in users]


class RepairRecordForm(FlaskForm):
    fault_analysis = TextAreaField('故障分析', validators=[Optional()])
    solution = TextAreaField('解决方案', validators=[Optional()])
    repair_process = TextAreaField('维修过程', validators=[Optional()])
    actual_time = IntegerField('实际工时(分钟)', validators=[Optional()])
    actual_cost = FloatField('实际费用', validators=[Optional()])
    remark = TextAreaField('备注', validators=[Optional()])
    submit = SubmitField('保存')


class MaterialUsageForm(FlaskForm):
    material_id = SelectField('耗材', coerce=int, validators=[DataRequired()])
    quantity = FloatField('数量', validators=[DataRequired()])
    remark = TextAreaField('备注', validators=[Optional()])
    submit = SubmitField('领用')
    
    def __init__(self, *args, **kwargs):
        super(MaterialUsageForm, self).__init__(*args, **kwargs)
        from app.models import Material
        materials = Material.query.filter_by(is_active=True).order_by(Material.name).all()
        self.material_id.choices = [(m.id, f'{m.name} ({m.spec or ""} - 库存:{m.stock_quantity})') for m in materials]


class EvaluationForm(FlaskForm):
    response_speed = SelectField('响应速度', coerce=int,
                                 choices=[(5, '非常好'), (4, '好'), (3, '一般'), (2, '差'), (1, '非常差')])
    service_attitude = SelectField('服务态度', coerce=int,
                                   choices=[(5, '非常好'), (4, '好'), (3, '一般'), (2, '差'), (1, '非常差')])
    repair_quality = SelectField('维修质量', coerce=int,
                                 choices=[(5, '非常好'), (4, '好'), (3, '一般'), (2, '差'), (1, '非常差')])
    overall_rating = SelectField('总体评价', coerce=int,
                                 choices=[(5, '非常好'), (4, '好'), (3, '一般'), (2, '差'), (1, '非常差')])
    comment = TextAreaField('评价内容', validators=[Optional()])
    suggestions = TextAreaField('建议', validators=[Optional()])
    is_anonymous = BooleanField('匿名评价')
    submit = SubmitField('提交评价')


class MaterialForm(FlaskForm):
    name = StringField('名称', validators=[DataRequired(), Length(1, 256)])
    code = StringField('编码', validators=[DataRequired(), Length(1, 64)])
    spec = StringField('规格', validators=[Optional(), Length(1, 256)])
    unit = StringField('单位', validators=[Optional(), Length(1, 32)])
    category_id = SelectField('分类', coerce=int, validators=[Optional()])
    unit_price = FloatField('单价', validators=[Optional()])
    min_stock = FloatField('最低库存', validators=[Optional()])
    max_stock = FloatField('最高库存', validators=[Optional()])
    supplier = StringField('供应商', validators=[Optional(), Length(1, 256)])
    manufacturer = StringField('制造商', validators=[Optional(), Length(1, 256)])
    is_active = BooleanField('启用状态', default=True)
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(MaterialForm, self).__init__(*args, **kwargs)
        from app.models import MaterialCategory
        categories = MaterialCategory.query.order_by(MaterialCategory.name).all()
        self.category_id.choices = [(0, '无分类')] + [(c.id, c.name) for c in categories]


class MaterialCategoryForm(FlaskForm):
    name = StringField('分类名称', validators=[DataRequired(), Length(1, 128)])
    code = StringField('分类编码', validators=[Optional(), Length(1, 32)])
    description = StringField('描述', validators=[Optional(), Length(1, 512)])
    parent_id = SelectField('上级分类', coerce=int, validators=[Optional()])
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(MaterialCategoryForm, self).__init__(*args, **kwargs)
        from app.models import MaterialCategory
        categories = MaterialCategory.query.order_by(MaterialCategory.name).all()
        self.parent_id.choices = [(0, '无上级')] + [(c.id, c.name) for c in categories]


class InventoryForm(FlaskForm):
    quantity = FloatField('数量', validators=[DataRequired()])
    remark = TextAreaField('备注', validators=[Optional()])
    submit = SubmitField('入库')
