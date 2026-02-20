import os
import uuid
from datetime import datetime, timezone
from functools import wraps

from flask import (Flask, request, jsonify, send_from_directory,
                   session, abort)
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# ---------------------------------------------------------------------------
# App / Config
# ---------------------------------------------------------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
ALLOWED_EXTENSIONS = {'pdf', 'ppt', 'pptx', 'doc', 'docx', 'jpg', 'jpeg', 'png'}

app = Flask(__name__, static_folder=None)
app.config['SECRET_KEY'] = 'dhi-erp-secret-2024'
app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{os.path.join(BASE_DIR, "erp.db")}'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 64 * 1024 * 1024  # 64 MB

CORS(app, supports_credentials=True)
db = SQLAlchemy(app)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class Campus(db.Model):
    __tablename__ = 'campuses'
    id   = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    code = db.Column(db.String(10), unique=True, nullable=False)

class User(db.Model):
    __tablename__ = 'users'
    id            = db.Column(db.Integer, primary_key=True)
    name          = db.Column(db.String(120), nullable=False)
    email         = db.Column(db.String(180), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role          = db.Column(db.String(20), nullable=False)   # admin | faculty | student
    campus_id     = db.Column(db.Integer, db.ForeignKey('campuses.id'), nullable=True)
    usn           = db.Column(db.String(30), unique=True, nullable=True)  # students only
    semester      = db.Column(db.String(10), nullable=True)               # students only
    is_active     = db.Column(db.Boolean, default=True)
    created_at    = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    campus = db.relationship('Campus', backref='users')

class Registration(db.Model):
    __tablename__ = 'registrations'
    id           = db.Column(db.Integer, primary_key=True)
    student_name = db.Column(db.String(120), nullable=False)
    email        = db.Column(db.String(180), unique=True, nullable=False)
    usn          = db.Column(db.String(30), unique=True, nullable=False)
    semester     = db.Column(db.String(10), nullable=False)
    campus_id    = db.Column(db.Integer, db.ForeignKey('campuses.id'), nullable=False)
    status       = db.Column(db.String(20), default='pending')  # pending|approved|rejected
    temp_password= db.Column(db.String(256), nullable=True)
    requested_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    campus = db.relationship('Campus', backref='registrations')

class Document(db.Model):
    __tablename__ = 'documents'
    id               = db.Column(db.Integer, primary_key=True)
    original_name    = db.Column(db.String(256), nullable=False)
    stored_name      = db.Column(db.String(256), nullable=False)
    file_type        = db.Column(db.String(20), nullable=False)
    title            = db.Column(db.String(256), nullable=False)
    description      = db.Column(db.Text, nullable=True)
    uploader_id      = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    uploaded_by_role = db.Column(db.String(20), nullable=False)
    status           = db.Column(db.String(20), default='pending')  # pending|approved|rejected
    reviewed_by      = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    uploaded_at      = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    reviewed_at      = db.Column(db.DateTime, nullable=True)

    uploader = db.relationship('User', foreign_keys=[uploader_id], backref='documents')
    reviewer = db.relationship('User', foreign_keys=[reviewed_by])

class Notice(db.Model):
    __tablename__ = 'notices'
    id         = db.Column(db.Integer, primary_key=True)
    title      = db.Column(db.String(256), nullable=False)
    content    = db.Column(db.Text, nullable=False)
    posted_by  = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    is_urgent  = db.Column(db.Boolean, default=False)
    audience   = db.Column(db.String(20), default='all')  # all|faculty|students
    notice_type= db.Column(db.String(30), default='notice') # notice|circular
    posted_at  = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    author = db.relationship('User', backref='notices')

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if 'user_id' not in session:
                return jsonify({'error': 'Unauthorized'}), 401
            user = db.session.get(User, session['user_id'])
            if not user or not user.is_active:
                return jsonify({'error': 'Account inactive'}), 403
            if role and user.role != role:
                return jsonify({'error': 'Forbidden'}), 403
            return f(user, *args, **kwargs)
        return wrapper
    return decorator

def doc_to_dict(doc):
    return {
        'id': doc.id,
        'title': doc.title,
        'description': doc.description,
        'original_name': doc.original_name,
        'file_type': doc.file_type,
        'status': doc.status,
        'uploaded_by_role': doc.uploaded_by_role,
        'uploader_name': doc.uploader.name if doc.uploader else '',
        'uploader_usn': doc.uploader.usn if doc.uploader else '',
        'uploaded_at': doc.uploaded_at.isoformat(),
        'reviewed_at': doc.reviewed_at.isoformat() if doc.reviewed_at else None,
        'download_url': f'/api/files/{doc.stored_name}'
    }

def notice_to_dict(n):
    return {
        'id': n.id,
        'title': n.title,
        'content': n.content,
        'is_urgent': n.is_urgent,
        'audience': n.audience,
        'notice_type': n.notice_type,
        'posted_by_name': n.author.name if n.author else '',
        'posted_at': n.posted_at.isoformat()
    }

# ---------------------------------------------------------------------------
# Static file serving for frontends
# ---------------------------------------------------------------------------
@app.route('/')
def root():
    return send_from_directory(BASE_DIR, 'index.html')

@app.route('/faculty/')
@app.route('/faculty')
def faculty_index():
    return send_from_directory(os.path.join(BASE_DIR, 'faculty'), 'index.html')

@app.route('/faculty/<path:path>')
def faculty_static(path):
    return send_from_directory(os.path.join(BASE_DIR, 'faculty'), path)

@app.route('/admin/')
@app.route('/admin')
def admin_index():
    return send_from_directory(os.path.join(BASE_DIR, 'admin'), 'index.html')

@app.route('/admin/<path:path>')
def admin_static(path):
    return send_from_directory(os.path.join(BASE_DIR, 'admin'), path)

@app.route('/api/files/<filename>')
def serve_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

# ---------------------------------------------------------------------------
# Auth Routes
# ---------------------------------------------------------------------------
@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    email    = data.get('email', '').strip().lower()
    password = data.get('password', '')
    user = User.query.filter_by(email=email).first()
    if not user or not check_password_hash(user.password_hash, password):
        return jsonify({'error': 'Invalid email or password'}), 401
    if not user.is_active:
        return jsonify({'error': 'Account has been deactivated'}), 403
    session['user_id'] = user.id
    session.permanent = True
    return jsonify({
        'id': user.id, 'name': user.name, 'email': user.email,
        'role': user.role, 'usn': user.usn, 'semester': user.semester
    })

@app.route('/api/auth/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': 'Logged out'})

@app.route('/api/auth/me', methods=['GET'])
def me():
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
    user = db.session.get(User, session['user_id'])
    if not user:
        return jsonify({'error': 'User not found'}), 404
    return jsonify({
        'id': user.id, 'name': user.name, 'email': user.email,
        'role': user.role, 'usn': user.usn, 'semester': user.semester,
        'is_active': user.is_active
    })

@app.route('/api/auth/register', methods=['POST'])
def register_student():
    """Students submit a registration request — pending admin approval."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    name      = data.get('name', '').strip()
    email     = data.get('email', '').strip().lower()
    usn       = data.get('usn', '').strip().upper()
    semester  = data.get('semester', '').strip()
    campus_id = data.get('campus_id')
    password  = data.get('password', '')

    if not all([name, email, usn, semester, campus_id, password]):
        return jsonify({'error': 'All fields are required'}), 400

    # Check campus validity
    campus = db.session.get(Campus, campus_id)
    if not campus:
        return jsonify({'error': 'Invalid campus selected'}), 400

    # Duplicate checks
    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'An account with this email already exists'}), 409
    if User.query.filter_by(usn=usn).first():
        return jsonify({'error': 'An account with this USN already exists'}), 409
    if Registration.query.filter_by(email=email).first():
        return jsonify({'error': 'A registration request with this email is already pending'}), 409
    if Registration.query.filter_by(usn=usn).first():
        return jsonify({'error': 'A registration request with this USN is already pending'}), 409

    hashed_pw = generate_password_hash(password)
    reg = Registration(
        student_name=name, email=email, usn=usn,
        semester=semester, campus_id=campus_id, temp_password=hashed_pw
    )
    db.session.add(reg)
    db.session.commit()
    return jsonify({'message': 'Registration submitted. Awaiting admin approval.'}), 201

# ---------------------------------------------------------------------------
# Faculty Routes
# ---------------------------------------------------------------------------
@app.route('/api/faculty/upload', methods=['POST'])
@login_required(role='faculty')
def faculty_upload(current_user):
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    file  = request.files['file']
    title = request.form.get('title', '').strip()
    desc  = request.form.get('description', '').strip()
    if not file or file.filename == '':
        return jsonify({'error': 'Empty filename'}), 400
    if not allowed_file(file.filename):
        return jsonify({'error': 'File type not allowed'}), 400
    if not title:
        return jsonify({'error': 'Title is required'}), 400

    ext         = file.filename.rsplit('.', 1)[1].lower()
    stored_name = f"{uuid.uuid4().hex}.{ext}"
    file.save(os.path.join(UPLOAD_FOLDER, stored_name))

    doc = Document(
        original_name=secure_filename(file.filename),
        stored_name=stored_name,
        file_type=ext,
        title=title,
        description=desc,
        uploader_id=current_user.id,
        uploaded_by_role='faculty',
        status='approved'  # Faculty uploads are auto-approved (they post directly)
    )
    db.session.add(doc)
    db.session.commit()
    return jsonify({'message': 'Document uploaded successfully', 'document': doc_to_dict(doc)}), 201

@app.route('/api/faculty/my-uploads', methods=['GET'])
@login_required(role='faculty')
def faculty_my_uploads(current_user):
    docs = Document.query.filter_by(uploader_id=current_user.id).order_by(Document.uploaded_at.desc()).all()
    return jsonify([doc_to_dict(d) for d in docs])

@app.route('/api/faculty/student-uploads', methods=['GET'])
@login_required(role='faculty')
def faculty_student_uploads(current_user):
    docs = Document.query.filter_by(uploaded_by_role='student').order_by(Document.uploaded_at.desc()).all()
    return jsonify([doc_to_dict(d) for d in docs])

@app.route('/api/faculty/review/<int:doc_id>', methods=['POST'])
@login_required(role='faculty')
def faculty_review(current_user, doc_id):
    doc = db.session.get(Document, doc_id)
    if not doc:
        return jsonify({'error': 'Document not found'}), 404
    if doc.uploaded_by_role != 'student':
        return jsonify({'error': 'Can only review student uploads'}), 403

    action = request.get_json().get('action')  # 'approve' or 'reject'
    if action not in ('approve', 'reject'):
        return jsonify({'error': 'Invalid action'}), 400

    if action == 'approve':
        doc.status = 'approved'
    else:
        doc.status = 'rejected'
        # optionally delete the file
        try:
            os.remove(os.path.join(UPLOAD_FOLDER, doc.stored_name))
        except FileNotFoundError:
            pass

    doc.reviewed_by = current_user.id
    doc.reviewed_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({'message': f'Document {action}d', 'document': doc_to_dict(doc)})

@app.route('/api/faculty/notices', methods=['GET'])
@login_required(role='faculty')
def faculty_get_notices(current_user):
    notices = Notice.query.filter(Notice.audience.in_(['all', 'faculty'])) \
                          .order_by(Notice.posted_at.desc()).all()
    return jsonify([notice_to_dict(n) for n in notices])

@app.route('/api/faculty/notice', methods=['POST'])
@login_required(role='faculty')
def faculty_post_notice(current_user):
    data = request.get_json()
    title     = data.get('title', '').strip()
    content   = data.get('content', '').strip()
    is_urgent = bool(data.get('is_urgent', False))
    if not title or not content:
        return jsonify({'error': 'Title and content are required'}), 400
    notice = Notice(title=title, content=content, posted_by=current_user.id,
                    is_urgent=is_urgent, audience='all', notice_type='notice')
    db.session.add(notice)
    db.session.commit()
    return jsonify({'message': 'Notice posted', 'notice': notice_to_dict(notice)}), 201

@app.route('/api/search', methods=['GET'])
def search_documents():
    q = request.args.get('q', '').strip()
    role_filter = request.args.get('role', '')  # optional: faculty|student
    query = Document.query.filter_by(status='approved')
    if q:
        query = query.filter(
            db.or_(Document.title.ilike(f'%{q}%'),
                   Document.description.ilike(f'%{q}%'),
                   Document.original_name.ilike(f'%{q}%'))
        )
    if role_filter in ('faculty', 'student'):
        query = query.filter_by(uploaded_by_role=role_filter)
    docs = query.order_by(Document.uploaded_at.desc()).limit(50).all()
    return jsonify([doc_to_dict(d) for d in docs])

# ---------------------------------------------------------------------------
# Student Upload Route (students submit assignments)
# ---------------------------------------------------------------------------
@app.route('/api/student/upload', methods=['POST'])
@login_required(role='student')
def student_upload(current_user):
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    file  = request.files['file']
    title = request.form.get('title', '').strip()
    desc  = request.form.get('description', '').strip()
    if not file or file.filename == '':
        return jsonify({'error': 'Empty filename'}), 400
    if not allowed_file(file.filename):
        return jsonify({'error': 'File type not allowed'}), 400

    ext         = file.filename.rsplit('.', 1)[1].lower()
    stored_name = f"{uuid.uuid4().hex}.{ext}"
    file.save(os.path.join(UPLOAD_FOLDER, stored_name))

    doc = Document(
        original_name=secure_filename(file.filename),
        stored_name=stored_name,
        file_type=ext,
        title=title or file.filename,
        description=desc,
        uploader_id=current_user.id,
        uploaded_by_role='student',
        status='pending'
    )
    db.session.add(doc)
    db.session.commit()
    return jsonify({'message': 'Assignment submitted for review', 'document': doc_to_dict(doc)}), 201

# ---------------------------------------------------------------------------
# Admin Routes
# ---------------------------------------------------------------------------
def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Unauthorized'}), 401
        user = db.session.get(User, session['user_id'])
        if not user or user.role != 'admin' or not user.is_active:
            return jsonify({'error': 'Admin access required'}), 403
        return f(user, *args, **kwargs)
    return wrapper

@app.route('/api/admin/documents', methods=['GET'])
@admin_required
def admin_all_documents(current_user):
    role_filter   = request.args.get('role', '')
    status_filter = request.args.get('status', '')
    query = Document.query
    if role_filter in ('faculty', 'student'):
        query = query.filter_by(uploaded_by_role=role_filter)
    if status_filter in ('pending', 'approved', 'rejected'):
        query = query.filter_by(status=status_filter)
    docs = query.order_by(Document.uploaded_at.desc()).all()
    return jsonify([doc_to_dict(d) for d in docs])

@app.route('/api/admin/review/<int:doc_id>', methods=['POST'])
@admin_required
def admin_review_document(current_user, doc_id):
    doc = db.session.get(Document, doc_id)
    if not doc:
        return jsonify({'error': 'Document not found'}), 404
    action = request.get_json().get('action')
    if action not in ('approve', 'reject'):
        return jsonify({'error': 'Invalid action'}), 400
    doc.status      = 'approved' if action == 'approve' else 'rejected'
    doc.reviewed_by = current_user.id
    doc.reviewed_at = datetime.now(timezone.utc)
    if action == 'reject':
        try:
            os.remove(os.path.join(UPLOAD_FOLDER, doc.stored_name))
        except FileNotFoundError:
            pass
    db.session.commit()
    return jsonify({'message': f'Document {action}d', 'document': doc_to_dict(doc)})

@app.route('/api/admin/registrations', methods=['GET'])
@admin_required
def admin_registrations(current_user):
    status = request.args.get('status', 'pending')
    regs = Registration.query.filter_by(status=status).order_by(Registration.requested_at.desc()).all()
    result = []
    for r in regs:
        result.append({
            'id': r.id,
            'student_name': r.student_name,
            'email': r.email,
            'usn': r.usn,
            'semester': r.semester,
            'campus_id': r.campus_id,
            'campus_name': r.campus.name if r.campus else '',
            'status': r.status,
            'requested_at': r.requested_at.isoformat()
        })
    return jsonify(result)

@app.route('/api/admin/registration/<int:reg_id>/action', methods=['POST'])
@admin_required
def admin_registration_action(current_user, reg_id):
    reg = db.session.get(Registration, reg_id)
    if not reg:
        return jsonify({'error': 'Registration not found'}), 404
    if reg.status != 'pending':
        return jsonify({'error': 'Already processed'}), 400

    action = request.get_json().get('action')
    if action not in ('approve', 'reject'):
        return jsonify({'error': 'Invalid action'}), 400

    if action == 'reject':
        reg.status = 'rejected'
        db.session.commit()
        return jsonify({'message': 'Registration rejected'})

    # Approve — double-check for duplicates before creating account
    if User.query.filter_by(email=reg.email).first():
        reg.status = 'rejected'
        db.session.commit()
        return jsonify({'error': 'Email already in use — registration rejected'}), 409
    if User.query.filter_by(usn=reg.usn).first():
        reg.status = 'rejected'
        db.session.commit()
        return jsonify({'error': 'USN already in use — registration rejected'}), 409

    new_user = User(
        name=reg.student_name,
        email=reg.email,
        password_hash=reg.temp_password,
        role='student',
        campus_id=reg.campus_id,
        usn=reg.usn,
        semester=reg.semester,
        is_active=True
    )
    db.session.add(new_user)
    reg.status = 'approved'
    db.session.commit()
    return jsonify({'message': 'Registration approved. Student account created.', 'usn': reg.usn})

@app.route('/api/admin/notices', methods=['GET'])
@admin_required
def admin_get_notices(current_user):
    notices = Notice.query.order_by(Notice.posted_at.desc()).all()
    return jsonify([notice_to_dict(n) for n in notices])

@app.route('/api/admin/notice', methods=['POST'])
@admin_required
def admin_post_notice(current_user):
    data        = request.get_json()
    title       = data.get('title', '').strip()
    content     = data.get('content', '').strip()
    is_urgent   = bool(data.get('is_urgent', False))
    audience    = data.get('audience', 'all')
    notice_type = data.get('notice_type', 'notice')
    if not title or not content:
        return jsonify({'error': 'Title and content are required'}), 400
    if audience not in ('all', 'faculty', 'students'):
        audience = 'all'
    if notice_type not in ('notice', 'circular'):
        notice_type = 'notice'
    notice = Notice(title=title, content=content, posted_by=current_user.id,
                    is_urgent=is_urgent, audience=audience, notice_type=notice_type)
    db.session.add(notice)
    db.session.commit()
    return jsonify({'message': 'Notice posted', 'notice': notice_to_dict(notice)}), 201

@app.route('/api/admin/notice/<int:notice_id>', methods=['DELETE'])
@admin_required
def admin_delete_notice(current_user, notice_id):
    notice = db.session.get(Notice, notice_id)
    if not notice:
        return jsonify({'error': 'Notice not found'}), 404
    db.session.delete(notice)
    db.session.commit()
    return jsonify({'message': 'Notice deleted'})

@app.route('/api/admin/users', methods=['GET'])
@admin_required
def admin_get_users(current_user):
    role_filter = request.args.get('role', '')
    query = User.query
    if role_filter in ('faculty', 'student', 'admin'):
        query = query.filter_by(role=role_filter)
    users = query.order_by(User.created_at.desc()).all()
    result = []
    for u in users:
        result.append({
            'id': u.id, 'name': u.name, 'email': u.email,
            'role': u.role, 'usn': u.usn, 'semester': u.semester,
            'campus_name': u.campus.name if u.campus else '',
            'is_active': u.is_active,
            'created_at': u.created_at.isoformat()
        })
    return jsonify(result)

@app.route('/api/admin/user/<int:user_id>/deactivate', methods=['POST'])
@admin_required
def admin_deactivate_user(current_user, user_id):
    if user_id == current_user.id:
        return jsonify({'error': 'Cannot deactivate your own account'}), 400
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    user.is_active = False
    db.session.commit()
    return jsonify({'message': f'{user.name} has been deactivated'})

@app.route('/api/admin/user/<int:user_id>/activate', methods=['POST'])
@admin_required
def admin_activate_user(current_user, user_id):
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    user.is_active = True
    db.session.commit()
    return jsonify({'message': f'{user.name} has been activated'})

@app.route('/api/admin/campuses', methods=['GET'])
def get_campuses():
    campuses = Campus.query.all()
    return jsonify([{'id': c.id, 'name': c.name, 'code': c.code} for c in campuses])

# ---------------------------------------------------------------------------
# DB init + seed
# ---------------------------------------------------------------------------
def seed_db():
    if Campus.query.count() == 0:
        campuses = [
            Campus(name='Main Campus', code='MC'),
            Campus(name='North Campus', code='NC'),
            Campus(name='South Campus', code='SC'),
            Campus(name='East Campus', code='EC'),
            Campus(name='West Campus', code='WC'),
        ]
        db.session.add_all(campuses)
        db.session.commit()

    if not User.query.filter_by(email='admin@dhi.edu').first():
        admin = User(
            name='System Administrator',
            email='admin@dhi.edu',
            password_hash=generate_password_hash('admin123'),
            role='admin',
            is_active=True
        )
        db.session.add(admin)

    if not User.query.filter_by(email='faculty@dhi.edu').first():
        faculty = User(
            name='Dr. Arjun Sharma',
            email='faculty@dhi.edu',
            password_hash=generate_password_hash('faculty123'),
            role='faculty',
            campus_id=1,
            is_active=True
        )
        db.session.add(faculty)

    db.session.commit()

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed_db()
    app.run(debug=True, port=5000)
