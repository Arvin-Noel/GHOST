import os
import uuid
import json
from datetime import datetime, date, timezone, timedelta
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

class Department(db.Model):
    __tablename__ = 'departments'
    id        = db.Column(db.Integer, primary_key=True)
    name      = db.Column(db.String(120), nullable=False)
    code      = db.Column(db.String(20), nullable=False)
    campus_id = db.Column(db.Integer, db.ForeignKey('campuses.id'), nullable=False)
    campus    = db.relationship('Campus', backref='departments')

class CampusCode(db.Model):
    """Pre-seeded admission codes. Students must supply a valid one to register."""
    __tablename__ = 'campus_codes'
    id            = db.Column(db.Integer, primary_key=True)
    code          = db.Column(db.String(40), unique=True, nullable=False)
    campus_id     = db.Column(db.Integer, db.ForeignKey('campuses.id'), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=False)
    batch_year    = db.Column(db.String(10), nullable=True)
    campus        = db.relationship('Campus', backref='campus_codes')
    department    = db.relationship('Department', backref='campus_codes')

class User(db.Model):
    __tablename__ = 'users'
    id            = db.Column(db.Integer, primary_key=True)
    name          = db.Column(db.String(120), nullable=False)
    email         = db.Column(db.String(180), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role          = db.Column(db.String(20), nullable=False)   # admin | faculty | student
    campus_id     = db.Column(db.Integer, db.ForeignKey('campuses.id'), nullable=True)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)
    usn           = db.Column(db.String(30), unique=True, nullable=True)  # students only
    semester      = db.Column(db.String(10), nullable=True)
    phone         = db.Column(db.String(20), nullable=True)
    is_active     = db.Column(db.Boolean, default=True)
    created_at    = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    campus     = db.relationship('Campus', backref='users')
    department = db.relationship('Department', backref='users')

class Registration(db.Model):
    __tablename__ = 'registrations'
    id            = db.Column(db.Integer, primary_key=True)
    student_name  = db.Column(db.String(120), nullable=False)
    email         = db.Column(db.String(180), unique=True, nullable=False)
    usn           = db.Column(db.String(30), unique=True, nullable=True)   # set by admin on approval
    semester      = db.Column(db.String(10), nullable=False)
    campus_id     = db.Column(db.Integer, db.ForeignKey('campuses.id'), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)
    campus_code   = db.Column(db.String(40), nullable=True)   # code student entered
    status        = db.Column(db.String(20), default='pending')  # pending|approved|rejected
    temp_password = db.Column(db.String(256), nullable=True)
    requested_at  = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    campus     = db.relationship('Campus', backref='registrations')
    department = db.relationship('Department', backref='registrations')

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
    assignment_id    = db.Column(db.Integer, db.ForeignKey('assignments.id'), nullable=True)
    status           = db.Column(db.String(20), default='pending')
    reviewed_by      = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    uploaded_at      = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    reviewed_at      = db.Column(db.DateTime, nullable=True)

    uploader = db.relationship('User', foreign_keys=[uploader_id], backref='documents')
    reviewer = db.relationship('User', foreign_keys=[reviewed_by])

class Notice(db.Model):
    __tablename__ = 'notices'
    id          = db.Column(db.Integer, primary_key=True)
    title       = db.Column(db.String(256), nullable=False)
    content     = db.Column(db.Text, nullable=False)
    posted_by   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    is_urgent   = db.Column(db.Boolean, default=False)
    audience    = db.Column(db.String(20), default='all')   # all|faculty|students
    notice_type = db.Column(db.String(30), default='notice')  # notice|circular
    posted_at   = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    author      = db.relationship('User', backref='notices')

class Assignment(db.Model):
    __tablename__ = 'assignments'
    id          = db.Column(db.Integer, primary_key=True)
    faculty_id  = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    subject     = db.Column(db.String(120), nullable=False)
    title       = db.Column(db.String(256), nullable=False)
    description = db.Column(db.Text, nullable=True)
    semester    = db.Column(db.String(10), nullable=False)
    due_date    = db.Column(db.Date, nullable=True)
    created_at  = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    faculty     = db.relationship('User', backref='assignments')

class Attendance(db.Model):
    __tablename__ = 'attendance'
    id         = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    subject    = db.Column(db.String(120), nullable=False)
    date       = db.Column(db.Date, nullable=False)
    is_present = db.Column(db.Boolean, default=True)
    semester   = db.Column(db.String(10), nullable=False)
    student    = db.relationship('User', backref='attendance')

class SemesterResult(db.Model):
    __tablename__ = 'semester_results'
    id             = db.Column(db.Integer, primary_key=True)
    student_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    semester       = db.Column(db.String(10), nullable=False)
    subject        = db.Column(db.String(120), nullable=False)
    internal_marks = db.Column(db.Float, default=0)
    external_marks = db.Column(db.Float, default=0)
    total_marks    = db.Column(db.Float, default=0)
    max_marks      = db.Column(db.Float, default=100)
    grade          = db.Column(db.String(5), nullable=True)
    student        = db.relationship('User', backref='results')

class ExamApplication(db.Model):
    __tablename__ = 'exam_applications'
    id          = db.Column(db.Integer, primary_key=True)
    student_id  = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    exam_type   = db.Column(db.String(40), nullable=False)  # CIE | SEE | Supplementary
    semester    = db.Column(db.String(10), nullable=False)
    subjects    = db.Column(db.Text, nullable=False)   # JSON array of subject names
    status      = db.Column(db.String(20), default='pending')  # pending|approved|rejected
    applied_at  = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    student     = db.relationship('User', backref='exam_applications')

class FeePayment(db.Model):
    __tablename__ = 'fee_payments'
    id          = db.Column(db.Integer, primary_key=True)
    student_id  = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    fee_type    = db.Column(db.String(80), nullable=False)  # Tuition|Exam|Library|Hostel
    amount      = db.Column(db.Float, nullable=False)
    status      = db.Column(db.String(20), default='pending')  # pending|paid
    due_date    = db.Column(db.Date, nullable=True)
    paid_at     = db.Column(db.DateTime, nullable=True)
    txn_ref     = db.Column(db.String(80), nullable=True)
    student     = db.relationship('User', backref='fees')

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def login_required(role=None):
    """role can be a string or a tuple/list of strings."""
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if 'user_id' not in session:
                return jsonify({'error': 'Unauthorized'}), 401
            user = db.session.get(User, session['user_id'])
            if not user or not user.is_active:
                return jsonify({'error': 'Account inactive'}), 403
            if role:
                allowed = (role,) if isinstance(role, str) else tuple(role)
                if user.role not in allowed:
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
        'assignment_id': doc.assignment_id,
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

def generate_usn(campus_code_obj):
    """Auto-generate a unique USN.
    Format: <CampusPrefix><YY><DeptCode><NNN>
    e.g. MC26CS001 (Main Campus, 2026, CS, roll 001)
    """
    year = datetime.now(timezone.utc).strftime('%y')   # e.g. '26'
    # Campus prefix — first 2 chars of campus code
    campus_prefix = (campus_code_obj.campus.code or 'XX')[:2].upper()
    dept_prefix   = (campus_code_obj.department.code or 'XX')[:2].upper()
    prefix = f"{campus_prefix}{year}{dept_prefix}"

    # Find the highest existing roll for this prefix
    existing = User.query.filter(
        User.usn.like(f"{prefix}%")
    ).order_by(User.usn.desc()).first()

    if existing and existing.usn and existing.usn.startswith(prefix):
        try:
            last_roll = int(existing.usn[len(prefix):])
        except ValueError:
            last_roll = 0
    else:
        last_roll = 0

    roll = last_roll + 1
    return f"{prefix}{roll:03d}"


def send_usn_email(name, email, usn, password):
    subject = "Your DHI ERP Account — USN and Login"
    body = (
        f"Hello {name},\n\n"
        f"Your student account has been created.\n\n"
        f"USN: {usn}\n"
        f"Password: {password}\n\n"
        f"Please log in at: http://localhost:5000/student/ using your USN as the identifier.\n\n"
        f"Regards,\nDHI ERP\n"
    )
    sent_ok = False
    try:
        # Use optional external sender module (uses SMTP when configured)
        from sender import send_email as sender_send_email
        sent_ok = bool(sender_send_email(subject, body, email, name))
    except Exception:
        sent_ok = False

    # Always append to local log for traceability
    log_path = os.path.join(BASE_DIR, 'email_log.txt')
    with open(log_path, 'a', encoding='utf-8') as f:
        f.write(f"\nSENT_OK={sent_ok} TO: {email}\nSUBJECT: {subject}\n{body}\n")
    return sent_ok

def assignment_to_dict(a):
    return {
        'id': a.id,
        'subject': a.subject,
        'title': a.title,
        'description': a.description,
        'semester': a.semester,
        'due_date': a.due_date.isoformat() if a.due_date else None,
        'faculty_name': a.faculty.name if a.faculty else '',
        'created_at': a.created_at.isoformat()
    }

# ---------------------------------------------------------------------------
# Static file serving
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

@app.route('/student/')
@app.route('/student')
def student_index():
    return send_from_directory(os.path.join(BASE_DIR, 'student'), 'index.html')

@app.route('/student/<path:path>')
def student_static(path):
    return send_from_directory(os.path.join(BASE_DIR, 'student'), path)

@app.route('/api/files/<filename>')
def serve_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

# ---------------------------------------------------------------------------
# Public - Campuses / Departments / Campus-Code validation
# ---------------------------------------------------------------------------
@app.route('/api/campuses', methods=['GET'])
def get_campuses():
    campuses = Campus.query.all()
    return jsonify([{'id': c.id, 'name': c.name, 'code': c.code} for c in campuses])

@app.route('/api/departments', methods=['GET'])
def get_departments():
    campus_id = request.args.get('campus_id', type=int)
    query = Department.query
    if campus_id:
        query = query.filter_by(campus_id=campus_id)
    depts = query.all()
    return jsonify([{'id': d.id, 'name': d.name, 'code': d.code, 'campus_id': d.campus_id} for d in depts])

@app.route('/api/validate-campus-code', methods=['POST'])
def validate_campus_code():
    data = request.get_json() or {}
    code = data.get('code', '').strip().upper()
    if not code:
        return jsonify({'valid': False, 'error': 'No code provided'}), 400
    cc = CampusCode.query.filter_by(code=code).first()
    if not cc:
        return jsonify({'valid': False, 'error': 'Invalid campus code'}), 200
    return jsonify({
        'valid': True,
        'campus_id': cc.campus_id,
        'department_id': cc.department_id,
        'campus_name': cc.campus.name,
        'department_name': cc.department.name,
        'batch_year': cc.batch_year
    })

# ---------------------------------------------------------------------------
# Auth Routes
# ---------------------------------------------------------------------------
@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    identifier = data.get('identifier', data.get('email', '')).strip()
    password   = data.get('password', '')

    # Allow login with USN OR email
    user = User.query.filter(
        (User.usn == identifier.upper()) | (User.email == identifier.lower())
    ).first()

    if not user or not check_password_hash(user.password_hash, password):
        return jsonify({'error': 'Invalid USN/email or password'}), 401
    if not user.is_active:
        return jsonify({'error': 'Your account has been deactivated. Contact admin.'}), 403
    session['user_id'] = user.id
    session.permanent = False
    return jsonify({
        'id': user.id, 'name': user.name, 'email': user.email,
        'role': user.role, 'usn': user.usn, 'semester': user.semester,
        'phone': user.phone, 'is_active': user.is_active,
        'campus_id': user.campus_id, 'department_id': user.department_id,
        'campus_name': user.campus.name if user.campus_id and user.campus else '',
        'department_name': user.department.name if user.department_id and user.department else ''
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
        'phone': user.phone, 'is_active': user.is_active,
        'campus_id': user.campus_id, 'department_id': user.department_id,
        'campus_name': user.campus.name if user.campus_id and user.campus else '',
        'department_name': user.department.name if user.department_id and user.department else ''
    })

@app.route('/api/auth/register', methods=['POST'])
def register_student():
    """Student registers with their own USN — no admin approval, instant account."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    name     = data.get('name', '').strip()
    email    = data.get('email', '').strip().lower()
    usn      = data.get('usn', '').strip().upper()
    semester = data.get('semester', '').strip()
    password = data.get('password', '')

    if not all([name, email, usn, semester, password]):
        return jsonify({'error': 'All fields are required'}), 400
    if len(password) < 6:
        return jsonify({'error': 'Password must be at least 6 characters'}), 400

    # Duplicate checks
    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'An account with this email already exists'}), 409
    if User.query.filter_by(usn=usn).first():
        return jsonify({'error': 'This USN is already registered'}), 409

    # Create user account instantly — no admin approval needed
    new_user = User(
        name=name, email=email,
        password_hash=generate_password_hash(password),
        role='student',
        usn=usn, semester=semester,
        is_active=True
    )
    db.session.add(new_user)

    # Seed initial fee records
    today = date.today()
    db.session.flush()  # get new_user.id without committing
    for fee_type, amount, days in [
        ('Tuition Fee', 45000, 30),
        ('Exam Fee',    1500,  20),
        ('Library Fee', 800,   45),
    ]:
        db.session.add(FeePayment(
            student_id=new_user.id, fee_type=fee_type,
            amount=amount, due_date=today + timedelta(days=days)
        ))

    db.session.commit()

    # Confirm USN to student via email (real Gmail or fallback log)
    send_usn_email(name, email, usn)

    return jsonify({
        'message': f'Account created! Your USN is {usn}. Use it to log in.',
        'usn': usn
    }), 201

# ---------------------------------------------------------------------------
# Faculty Routes
# ---------------------------------------------------------------------------
@app.route('/api/faculty/upload', methods=['POST'])
@login_required(role=('faculty', 'admin'))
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
        stored_name=stored_name, file_type=ext,
        title=title, description=desc,
        uploader_id=current_user.id, uploaded_by_role='faculty', status='approved'
    )
    db.session.add(doc)
    db.session.commit()
    return jsonify({'message': 'Document uploaded successfully', 'document': doc_to_dict(doc)}), 201

@app.route('/api/faculty/my-uploads', methods=['GET'])
@login_required(role=('faculty', 'admin'))
def faculty_my_uploads(current_user):
    docs = Document.query.filter_by(uploaded_by_role='faculty').order_by(Document.uploaded_at.desc()).all()
    return jsonify([doc_to_dict(d) for d in docs])

@app.route('/api/faculty/student-uploads', methods=['GET'])
@login_required(role=('faculty', 'admin'))
def faculty_student_uploads(current_user):
    docs = Document.query.filter_by(uploaded_by_role='student').order_by(Document.uploaded_at.desc()).all()
    return jsonify([doc_to_dict(d) for d in docs])

@app.route('/api/faculty/review/<int:doc_id>', methods=['POST'])
@login_required(role=('faculty', 'admin'))
def faculty_review(current_user, doc_id):
    doc = db.session.get(Document, doc_id)
    if not doc:
        return jsonify({'error': 'Document not found'}), 404
    if doc.uploaded_by_role != 'student':
        return jsonify({'error': 'Can only review student uploads'}), 403
    action = request.get_json().get('action')
    if action not in ('approve', 'reject'):
        return jsonify({'error': 'Invalid action'}), 400
    if action == 'approve':
        doc.status = 'approved'
    else:
        doc.status = 'rejected'
        try:
            os.remove(os.path.join(UPLOAD_FOLDER, doc.stored_name))
        except FileNotFoundError:
            pass
    doc.reviewed_by = current_user.id
    doc.reviewed_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({'message': f'Document {action}d', 'document': doc_to_dict(doc)})

@app.route('/api/faculty/notices', methods=['GET'])
@login_required(role=('faculty', 'admin'))
def faculty_get_notices(current_user):
    notices = Notice.query.filter(Notice.audience.in_(['all', 'faculty'])) \
                          .order_by(Notice.posted_at.desc()).all()
    return jsonify([notice_to_dict(n) for n in notices])

@app.route('/api/faculty/notice', methods=['POST'])
@login_required(role=('faculty', 'admin'))
def faculty_post_notice(current_user):
    data      = request.get_json()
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

# Faculty — Assignments
@app.route('/api/faculty/assignments', methods=['GET'])
@login_required(role=('faculty', 'admin'))
def faculty_get_assignments(current_user):
    assignments = Assignment.query.order_by(Assignment.created_at.desc()).all()
    return jsonify([assignment_to_dict(a) for a in assignments])

@app.route('/api/faculty/assignment', methods=['POST'])
@login_required(role=('faculty', 'admin'))
def faculty_post_assignment(current_user):
    data     = request.get_json()
    subject  = data.get('subject', '').strip()
    title    = data.get('title', '').strip()
    desc     = data.get('description', '').strip()
    semester = data.get('semester', '').strip()
    due_str  = data.get('due_date', '')
    if not all([subject, title, semester]):
        return jsonify({'error': 'Subject, title and semester are required'}), 400
    due_date = None
    if due_str:
        try:
            due_date = date.fromisoformat(due_str)
        except ValueError:
            pass
    a = Assignment(faculty_id=current_user.id, subject=subject, title=title,
                   description=desc, semester=semester, due_date=due_date)
    db.session.add(a)
    db.session.commit()
    return jsonify({'message': 'Assignment posted', 'assignment': assignment_to_dict(a)}), 201

@app.route('/api/faculty/assignment/<int:assign_id>', methods=['DELETE'])
@login_required(role=('faculty', 'admin'))
def faculty_delete_assignment(current_user, assign_id):
    a = db.session.get(Assignment, assign_id)
    if not a:
        return jsonify({'error': 'Not found'}), 404
    db.session.delete(a)
    db.session.commit()
    return jsonify({'message': 'Assignment deleted'})

# General search
@app.route('/api/search', methods=['GET'])
def search_documents():
    q = request.args.get('q', '').strip()
    role_filter = request.args.get('role', '')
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
# Student Routes
# ---------------------------------------------------------------------------
@app.route('/api/student/profile', methods=['GET'])
@login_required(role='student')
def student_get_profile(current_user):
    return jsonify({
        'id': current_user.id, 'name': current_user.name,
        'email': current_user.email, 'usn': current_user.usn,
        'semester': current_user.semester, 'phone': current_user.phone,
        'campus_name': current_user.campus.name if current_user.campus else '',
        'department_name': current_user.department.name if current_user.department else ''
    })

@app.route('/api/student/profile', methods=['PATCH'])
@login_required(role='student')
def student_update_profile(current_user):
    data = request.get_json() or {}
    if 'name' in data and data['name'].strip():
        current_user.name = data['name'].strip()
    if 'phone' in data:
        current_user.phone = data['phone'].strip()
    db.session.commit()
    return jsonify({'message': 'Profile updated'})

@app.route('/api/student/change-password', methods=['POST'])
@login_required(role='student')
def student_change_password(current_user):
    data        = request.get_json() or {}
    old_pw      = data.get('old_password', '')
    new_pw      = data.get('new_password', '')
    if not check_password_hash(current_user.password_hash, old_pw):
        return jsonify({'error': 'Current password is incorrect'}), 400
    if len(new_pw) < 6:
        return jsonify({'error': 'New password must be at least 6 characters'}), 400
    current_user.password_hash = generate_password_hash(new_pw)
    db.session.commit()
    return jsonify({'message': 'Password changed successfully'})

@app.route('/api/student/notices', methods=['GET'])
@login_required(role='student')
def student_notices(current_user):
    notices = Notice.query.filter(Notice.audience.in_(['all', 'students'])) \
                          .order_by(Notice.is_urgent.desc(), Notice.posted_at.desc()).all()
    return jsonify([notice_to_dict(n) for n in notices])

@app.route('/api/student/attendance', methods=['GET'])
@login_required(role='student')
def student_attendance(current_user):
    semester = request.args.get('semester', current_user.semester or '')
    records  = Attendance.query.filter_by(student_id=current_user.id, semester=semester).all()
    # Aggregate by subject
    subjects = {}
    for r in records:
        s = subjects.setdefault(r.subject, {'subject': r.subject, 'total': 0, 'present': 0})
        s['total'] += 1
        if r.is_present:
            s['present'] += 1
    result = []
    for s in subjects.values():
        s['percentage'] = round((s['present'] / s['total']) * 100, 1) if s['total'] else 0
        result.append(s)
    return jsonify(result)

@app.route('/api/student/results', methods=['GET'])
@login_required(role='student')
def student_results(current_user):
    semester = request.args.get('semester', '')
    query    = SemesterResult.query.filter_by(student_id=current_user.id)
    if semester:
        query = query.filter_by(semester=semester)
    results = query.all()
    return jsonify([{
        'id': r.id, 'semester': r.semester, 'subject': r.subject,
        'internal_marks': r.internal_marks, 'external_marks': r.external_marks,
        'total_marks': r.total_marks, 'max_marks': r.max_marks, 'grade': r.grade
    } for r in results])

@app.route('/api/student/assignments', methods=['GET'])
@login_required(role='student')
def student_get_assignments(current_user):
    semester = current_user.semester or ''
    # Return assignments for student's semester (or 'all')
    assignments = Assignment.query.filter(
        db.or_(Assignment.semester == semester, Assignment.semester == 'all')
    ).order_by(Assignment.created_at.desc()).all()
    # For each assignment, check if this student has submitted
    result = []
    for a in assignments:
        sub = Document.query.filter_by(
            uploader_id=current_user.id, assignment_id=a.id
        ).first()
        d = assignment_to_dict(a)
        d['submitted'] = sub is not None
        d['submission_status'] = sub.status if sub else None
        d['submission_doc_id'] = sub.id if sub else None
        result.append(d)
    return jsonify(result)

@app.route('/api/student/upload', methods=['POST'])
@login_required(role='student')
def student_upload(current_user):
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    file          = request.files['file']
    title         = request.form.get('title', '').strip()
    desc          = request.form.get('description', '').strip()
    assignment_id = request.form.get('assignment_id', type=int)

    if not file or file.filename == '':
        return jsonify({'error': 'Empty filename'}), 400
    if not allowed_file(file.filename):
        return jsonify({'error': 'File type not allowed'}), 400

    # Validate assignment exists
    if assignment_id:
        assignment = db.session.get(Assignment, assignment_id)
        if not assignment:
            return jsonify({'error': 'Assignment not found'}), 404
        # Check for duplicate submission
        existing = Document.query.filter_by(
            uploader_id=current_user.id, assignment_id=assignment_id
        ).first()
        if existing:
            return jsonify({'error': 'You have already submitted this assignment'}), 409

    ext         = file.filename.rsplit('.', 1)[1].lower()
    stored_name = f"{uuid.uuid4().hex}.{ext}"
    file.save(os.path.join(UPLOAD_FOLDER, stored_name))

    doc = Document(
        original_name=secure_filename(file.filename),
        stored_name=stored_name, file_type=ext,
        title=title or file.filename, description=desc,
        uploader_id=current_user.id, uploaded_by_role='student',
        assignment_id=assignment_id, status='pending'
    )
    db.session.add(doc)
    db.session.commit()
    return jsonify({'message': 'Assignment submitted for review', 'document': doc_to_dict(doc)}), 201

@app.route('/api/student/my-uploads', methods=['GET'])
@login_required(role='student')
def student_my_uploads(current_user):
    docs = Document.query.filter_by(uploader_id=current_user.id).order_by(Document.uploaded_at.desc()).all()
    return jsonify([doc_to_dict(d) for d in docs])

@app.route('/api/student/exams', methods=['GET'])
@login_required(role='student')
def student_get_exams(current_user):
    apps = ExamApplication.query.filter_by(student_id=current_user.id) \
                                .order_by(ExamApplication.applied_at.desc()).all()
    return jsonify([{
        'id': a.id, 'exam_type': a.exam_type, 'semester': a.semester,
        'subjects': json.loads(a.subjects), 'status': a.status,
        'applied_at': a.applied_at.isoformat()
    } for a in apps])

@app.route('/api/student/exam/apply', methods=['POST'])
@login_required(role='student')
def student_exam_apply(current_user):
    data      = request.get_json() or {}
    exam_type = data.get('exam_type', '').strip()
    semester  = data.get('semester', current_user.semester or '').strip()
    subjects  = data.get('subjects', [])
    if not exam_type or not semester or not subjects:
        return jsonify({'error': 'exam_type, semester, and subjects are required'}), 400
    if exam_type not in ('CIE', 'SEE', 'Supplementary'):
        return jsonify({'error': 'Invalid exam type'}), 400
    # Prevent duplicate active applications
    existing = ExamApplication.query.filter_by(
        student_id=current_user.id, exam_type=exam_type,
        semester=semester, status='pending'
    ).first()
    if existing:
        return jsonify({'error': 'You already have a pending application for this exam'}), 409
    app_obj = ExamApplication(
        student_id=current_user.id, exam_type=exam_type,
        semester=semester, subjects=json.dumps(subjects)
    )
    db.session.add(app_obj)
    db.session.commit()
    return jsonify({'message': 'Exam application submitted successfully'}), 201

@app.route('/api/student/fees', methods=['GET'])
@login_required(role='student')
def student_get_fees(current_user):
    fees = FeePayment.query.filter_by(student_id=current_user.id) \
                           .order_by(FeePayment.due_date).all()
    return jsonify([{
        'id': f.id, 'fee_type': f.fee_type, 'amount': f.amount,
        'status': f.status,
        'due_date': f.due_date.isoformat() if f.due_date else None,
        'paid_at': f.paid_at.isoformat() if f.paid_at else None,
        'txn_ref': f.txn_ref
    } for f in fees])

@app.route('/api/student/fee/pay/<int:fee_id>', methods=['POST'])
@login_required(role='student')
def student_pay_fee(current_user, fee_id):
    fee = db.session.get(FeePayment, fee_id)
    if not fee:
        return jsonify({'error': 'Fee record not found'}), 404
    if fee.student_id != current_user.id:
        return jsonify({'error': 'Forbidden'}), 403
    if fee.status == 'paid':
        return jsonify({'error': 'Fee already paid'}), 400
    fee.status  = 'paid'
    fee.paid_at = datetime.now(timezone.utc)
    fee.txn_ref = f"TXN{uuid.uuid4().hex[:10].upper()}"
    db.session.commit()
    return jsonify({'message': 'Payment successful', 'txn_ref': fee.txn_ref})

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
    regs   = Registration.query.filter_by(status=status).order_by(Registration.requested_at.desc()).all()
    result = []
    for r in regs:
        result.append({
            'id': r.id, 'student_name': r.student_name,
            'email': r.email, 'usn': r.usn,
            'semester': r.semester,
            'campus_id': r.campus_id,
            'campus_name': r.campus.name if r.campus else '',
            'department_id': r.department_id,
            'department_name': r.department.name if r.department else '',
            'campus_code': r.campus_code,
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

    data   = request.get_json() or {}
    action = data.get('action')
    if action not in ('approve', 'reject'):
        return jsonify({'error': 'Invalid action'}), 400

    if action == 'reject':
        reg.status = 'rejected'
        db.session.commit()
        return jsonify({'message': 'Registration rejected'})

    # Approve — admin must supply the USN
    usn = data.get('usn', '').strip().upper()
    if not usn:
        return jsonify({'error': 'USN is required to approve a registration'}), 400

    if User.query.filter_by(email=reg.email).first():
        reg.status = 'rejected'
        db.session.commit()
        return jsonify({'error': 'Email already in use — registration rejected'}), 409
    if User.query.filter_by(usn=usn).first():
        return jsonify({'error': 'USN already assigned to another student'}), 409

    # Auto-generate default password: Student@<last4 of USN>
    default_password = f"Student@{usn[-4:]}"
    new_user = User(
        name=reg.student_name, email=reg.email,
        password_hash=generate_password_hash(default_password),
        role='student', campus_id=reg.campus_id, department_id=reg.department_id,
        usn=usn, semester=reg.semester, is_active=True
    )
    db.session.add(new_user)
    reg.usn    = usn
    reg.status = 'approved'

    # Seed initial fee records for the student
    today = date.today()
    fees_to_seed = [
        FeePayment(student_id=0, fee_type='Tuition Fee', amount=45000, due_date=today + timedelta(days=30)),
        FeePayment(student_id=0, fee_type='Exam Fee',    amount=1500,  due_date=today + timedelta(days=20)),
        FeePayment(student_id=0, fee_type='Library Fee', amount=800,   due_date=today + timedelta(days=45)),
    ]
    db.session.commit()  # commit to get new_user.id

    for fee in fees_to_seed:
        fee.student_id = new_user.id
        db.session.add(fee)
    db.session.commit()

    return jsonify({
        'message': f'Registration approved. Student account created.',
        'usn': usn,
        'default_password': default_password
    })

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
            'campus_name':     u.campus.name if u.campus else '',
            'department_name': u.department.name if u.department else '',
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

@app.route('/api/admin/user/<int:user_id>', methods=['DELETE'])
@admin_required
def admin_delete_user(current_user, user_id):
    """Hard-delete a student account (admin only)."""
    if user_id == current_user.id:
        return jsonify({'error': 'Cannot delete your own account'}), 400
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    if user.role == 'admin':
        return jsonify({'error': 'Cannot delete admin accounts'}), 403
    name = user.name
    # Cascade-delete related records
    Attendance.query.filter_by(student_id=user_id).delete()
    SemesterResult.query.filter_by(student_id=user_id).delete()
    ExamApplication.query.filter_by(student_id=user_id).delete()
    FeePayment.query.filter_by(student_id=user_id).delete()
    Document.query.filter_by(uploader_id=user_id).delete()
    db.session.delete(user)
    db.session.commit()
    return jsonify({'message': f'Student {name} has been permanently removed'})

# ---------------------------------------------------------------------------
# DB init + seed
# ---------------------------------------------------------------------------
def seed_db():
    # Campuses
    if Campus.query.count() == 0:
        campuses = [
            Campus(name='Main Campus',  code='MC'),
            Campus(name='North Campus', code='NC'),
            Campus(name='South Campus', code='SC'),
            Campus(name='East Campus',  code='EC'),
            Campus(name='West Campus',  code='WC'),
        ]
        db.session.add_all(campuses)
        db.session.commit()

    # Departments
    if Department.query.count() == 0:
        mc = Campus.query.filter_by(code='MC').first()
        nc = Campus.query.filter_by(code='NC').first()
        sc = Campus.query.filter_by(code='SC').first()
        depts = [
            Department(name='Computer Science & Engineering', code='CSE', campus_id=mc.id),
            Department(name='Electronics & Communication',   code='ECE', campus_id=mc.id),
            Department(name='Mechanical Engineering',        code='ME',  campus_id=sc.id),
            Department(name='Business Administration',       code='MBA', campus_id=nc.id),
            Department(name='Civil Engineering',             code='CE',  campus_id=nc.id),
        ]
        db.session.add_all(depts)
        db.session.commit()

    # Campus codes (admission codes students enter at registration)
    if CampusCode.query.count() == 0:
        cse = Department.query.filter_by(code='CSE').first()
        ece = Department.query.filter_by(code='ECE').first()
        me  = Department.query.filter_by(code='ME').first()
        mba = Department.query.filter_by(code='MBA').first()
        ce  = Department.query.filter_by(code='CE').first()
        codes = [
            CampusCode(code='MC-CSE-2024', campus_id=cse.campus_id, department_id=cse.id, batch_year='2024'),
            CampusCode(code='MC-ECE-2024', campus_id=ece.campus_id, department_id=ece.id, batch_year='2024'),
            CampusCode(code='SC-ME-2024',  campus_id=me.campus_id,  department_id=me.id,  batch_year='2024'),
            CampusCode(code='NC-MBA-2024', campus_id=mba.campus_id, department_id=mba.id, batch_year='2024'),
            CampusCode(code='NC-CE-2024',  campus_id=ce.campus_id,  department_id=ce.id,  batch_year='2024'),
            # Older batches
            CampusCode(code='MC-CSE-2023', campus_id=cse.campus_id, department_id=cse.id, batch_year='2023'),
            CampusCode(code='MC-ECE-2023', campus_id=ece.campus_id, department_id=ece.id, batch_year='2023'),
        ]
        db.session.add_all(codes)
        db.session.commit()

    # Admin user
    if not User.query.filter_by(email='admin@dhi.edu').first():
        db.session.add(User(
            name='System Administrator', email='admin@dhi.edu',
            password_hash=generate_password_hash('admin123'),
            role='admin', is_active=True
        ))

    # Faculty user
    cse = Department.query.filter_by(code='CSE').first()
    if not User.query.filter_by(email='faculty@dhi.edu').first():
        db.session.add(User(
            name='Dr. Arjun Sharma', email='faculty@dhi.edu',
            password_hash=generate_password_hash('faculty123'),
            role='faculty', campus_id=cse.campus_id if cse else 1,
            department_id=cse.id if cse else None, is_active=True
        ))

    db.session.commit()

    # Demo student
    faculty = User.query.filter_by(email='faculty@dhi.edu').first()
    if not User.query.filter_by(email='student@dhi.edu').first():
        cse = Department.query.filter_by(code='CSE').first()
        stu = User(
            name='Riya Menon', email='student@dhi.edu',
            password_hash=generate_password_hash('student123'),
            role='student', campus_id=cse.campus_id if cse else 1,
            department_id=cse.id if cse else None,
            usn='1DS22CS042', semester='4', is_active=True
        )
        db.session.add(stu)
        db.session.commit()

        # Seed attendance
        subjects = ['Data Structures', 'Operating Systems', 'DBMS', 'Computer Networks', 'Maths IV']
        today = date.today()
        for subject in subjects:
            total = 30
            present_count = int(total * (0.75 if subject != 'Operating Systems' else 0.65))
            for i in range(total):
                att = Attendance(
                    student_id=stu.id, subject=subject,
                    date=today - timedelta(days=total - i),
                    is_present=(i < present_count), semester='4'
                )
                db.session.add(att)

        # Seed semester results (sem 3)
        grades_data = [
            ('Data Structures', 28, 62, 90, 100, 'A+'),
            ('Digital Electronics', 25, 55, 80, 100, 'A'),
            ('Maths III', 22, 48, 70, 100, 'B+'),
            ('Computer Architecture', 20, 45, 65, 100, 'B'),
            ('Python Programming', 30, 65, 95, 100, 'O'),
        ]
        for subj, internal, external, total, max_m, grade in grades_data:
            db.session.add(SemesterResult(
                student_id=stu.id, semester='3', subject=subj,
                internal_marks=internal, external_marks=external,
                total_marks=total, max_marks=max_m, grade=grade
            ))

        # Seed fees
        fees_data = [
            ('Tuition Fee', 45000, 'pending', today + timedelta(days=30)),
            ('Exam Fee',    1500,  'pending', today + timedelta(days=15)),
            ('Library Fee', 800,   'paid',    today - timedelta(days=10)),
            ('Lab Fee',     2500,  'paid',    today - timedelta(days=20)),
        ]
        for fee_type, amount, status, due_date in fees_data:
            fp = FeePayment(
                student_id=stu.id, fee_type=fee_type, amount=amount,
                status=status, due_date=due_date,
                paid_at=datetime.now(timezone.utc) if status == 'paid' else None,
                txn_ref=f"TXN{uuid.uuid4().hex[:8].upper()}" if status == 'paid' else None
            )
            db.session.add(fp)

        db.session.commit()

    # Seed sample assignments (posted by faculty)
    if faculty and Assignment.query.count() == 0:
        assign_data = [
            ('Data Structures',    'Binary Tree Implementation',   'Implement a binary search tree with insert, delete, and search operations in C/C++.', '4'),
            ('Operating Systems',  'Process Scheduling Report',    'Write a detailed report comparing FCFS, SJF, and Round Robin scheduling algorithms.', '4'),
            ('DBMS',               'ER Diagram Assignment',        'Design an ER diagram for a hospital management system and convert it to relational schema.', '4'),
            ('Computer Networks',  'Subnet Mask Calculator',       'Build a program that calculates subnet masks and host ranges given an IP and CIDR notation.', '4'),
        ]
        today = date.today()
        for subject, title, desc, semester in assign_data:
            db.session.add(Assignment(
                faculty_id=faculty.id, subject=subject, title=title,
                description=desc, semester=semester,
                due_date=today + timedelta(days=14)
            ))

    # Seed a sample notice
    admin_user = User.query.filter_by(email='admin@dhi.edu').first()
    if admin_user and Notice.query.count() == 0:
        db.session.add(Notice(
            title='Mid-Semester Exam Schedule Released',
            content='The mid-semester examinations for Semester 4 will be conducted from March 10–18, 2025. Students are advised to check their hall ticket from the exam portal.',
            posted_by=admin_user.id, is_urgent=True, audience='all', notice_type='notice'
        ))
        db.session.add(Notice(
            title='Department Circular: Lab Sessions Rescheduled',
            content='All CSE department lab sessions for the week of Feb 24 are rescheduled to March 2 due to faculty workshop. Refer to the updated timetable.',
            posted_by=admin_user.id, is_urgent=False, audience='all', notice_type='circular'
        ))
        db.session.add(Notice(
            title='Last date for Exam Application',
            content='Students who have not yet submitted their SEE exam application must do so before March 1, 2025. Late applications will not be accepted.',
            posted_by=admin_user.id, is_urgent=True, audience='all', notice_type='notice'
        ))

    db.session.commit()


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed_db()
    app.run(debug=True, port=5000)
