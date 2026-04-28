import os
from app import create_app, db
from app.models import User, Role, Permission, Ticket, Material, RepairRecord, Evaluation, Archive

app = create_app(os.getenv('FLASK_CONFIG') or 'default')


@app.shell_context_processor
def make_shell_context():
    return dict(db=db, User=User, Role=Role, Permission=Permission,
                Ticket=Ticket, Material=Material, RepairRecord=RepairRecord,
                Evaluation=Evaluation, Archive=Archive)


@app.cli.command()
def initdb():
    """Initialize the database."""
    db.create_all()
    
    if Role.query.count() == 0:
        roles = [
            {'name': '管理员', 'description': '系统管理员，拥有所有权限'},
            {'name': '物业经理', 'description': '物业经理，管理工单和人员'},
            {'name': '维修人员', 'description': '维修人员，执行维修任务'},
            {'name': '业主', 'description': '业主，上报故障和评价服务'}
        ]
        
        for role_data in roles:
            role = Role(name=role_data['name'], description=role_data['description'])
            db.session.add(role)
        
        db.session.commit()
        print('数据库初始化完成！已创建基础角色。')
    else:
        print('数据库已存在，无需初始化。')


@app.cli.command()
def create_admin():
    """Create admin user."""
    from werkzeug.security import generate_password_hash
    
    admin_role = Role.query.filter_by(name='管理员').first()
    if not admin_role:
        print('请先运行 initdb 命令初始化数据库。')
        return
    
    admin = User.query.filter_by(username='admin').first()
    if admin:
        print('管理员账户已存在。')
        return
    
    admin = User(
        username='admin',
        email='admin@property.com',
        password_hash=generate_password_hash('admin123'),
        name='系统管理员',
        phone='13800138000',
        role_id=admin_role.id,
        is_active=True
    )
    
    db.session.add(admin)
    db.session.commit()
    print('管理员账户创建成功！')
    print('用户名: admin')
    print('密码: admin123')


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
