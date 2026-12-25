from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy import text
from datetime import datetime
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-this-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///evidence_tracker.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'txt', 'doc', 'docx'}

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please log in to access this page.'

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)


# Database Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Evidence(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    evidence_id = db.Column(db.String(50), unique=True, nullable=True)  # Official Evidence ID
    name = db.Column(db.String(200), nullable=False)
    type = db.Column(db.String(50), nullable=False)  # photo, document, text_note
    description = db.Column(db.Text)
    case_number = db.Column(db.String(100))
    date_collected = db.Column(db.Date, nullable=False)
    file_path = db.Column(db.String(500))
    classification = db.Column(db.String(20), default='CONFIDENTIAL')  # CLASSIFIED, CONFIDENTIAL, UNCLASSIFIED
    status = db.Column(db.String(20), default='ACTIVE')  # ACTIVE, ARCHIVED, PENDING
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = db.relationship('User', backref=db.backref('evidence', lazy=True))
    
    @staticmethod
    def generate_evidence_id():
        """Generate official evidence ID: EV-YYYY-XXXXX"""
        from datetime import datetime
        year = datetime.now().year
        # Get count of evidence for this year
        count = Evidence.query.filter(Evidence.evidence_id.like(f'EV-{year}-%')).count()
        return f'EV-{year}-{str(count + 1).zfill(5)}'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']


def ensure_database_schema():
    """Repair older SQLite databases missing columns added in newer app versions."""
    inspector = db.inspect(db.engine)
    tables = inspector.get_table_names()

    if 'evidence' not in tables:
        db.create_all()
        return

    columns = {column['name'] for column in inspector.get_columns('evidence')}
    required_columns = {
        'evidence_id': 'VARCHAR(50)',
        'name': 'VARCHAR(200)',
        'type': 'VARCHAR(50)',
        'description': 'TEXT',
        'case_number': 'VARCHAR(100)',
        'date_collected': 'DATE',
        'file_path': 'VARCHAR(500)',
        'classification': 'VARCHAR(20)',
        'status': 'VARCHAR(20)',
        'created_by': 'INTEGER',
        'created_at': 'DATETIME',
        'updated_at': 'DATETIME',
    }

    with db.engine.begin() as connection:
        for column_name, column_type in required_columns.items():
            if column_name not in columns:
                connection.execute(text(f'ALTER TABLE evidence ADD COLUMN {column_name} {column_type}'))

        connection.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS ix_evidence_evidence_id ON evidence (evidence_id)'))


# Routes
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password', 'error')
    
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if password != confirm_password:
            flash('Passwords do not match', 'error')
            return render_template('register.html')
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists', 'error')
            return render_template('register.html')
        
        if User.query.filter_by(email=email).first():
            flash('Email already exists', 'error')
            return render_template('register.html')
        
        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out', 'info')
    return redirect(url_for('login'))


@app.route('/dashboard')
@login_required
def dashboard():
    # Get statistics
    total_evidence = Evidence.query.filter_by(created_by=current_user.id).count()
    
    # Count by type
    photos = Evidence.query.filter_by(created_by=current_user.id, type='photo').count()
    documents = Evidence.query.filter_by(created_by=current_user.id, type='document').count()
    text_notes = Evidence.query.filter_by(created_by=current_user.id, type='text_note').count()
    
    # Recent evidence (last 10)
    recent_evidence = Evidence.query.filter_by(created_by=current_user.id)\
        .order_by(Evidence.created_at.desc()).limit(10).all()
    
    # Evidence by case
    cases_data = db.session.query(Evidence.case_number, db.func.count(Evidence.id))\
        .filter_by(created_by=current_user.id)\
        .group_by(Evidence.case_number).all()
    
    return render_template('dashboard.html',
                         total_evidence=total_evidence,
                         photos=photos,
                         documents=documents,
                         text_notes=text_notes,
                         recent_evidence=recent_evidence,
                         cases_data=cases_data)


@app.route('/evidence')
@login_required
def evidence_list():
    # Get filter parameters
    search = request.args.get('search', '')
    evidence_type = request.args.get('type', '')
    case_number = request.args.get('case', '')
    sort_by = request.args.get('sort', 'date_desc')
    
    query = Evidence.query.filter_by(created_by=current_user.id)
    
    # Apply filters
    if search:
        query = query.filter(
            db.or_(
                Evidence.name.contains(search),
                Evidence.description.contains(search),
                Evidence.case_number.contains(search)
            )
        )
    
    if evidence_type:
        query = query.filter_by(type=evidence_type)
    
    if case_number:
        query = query.filter_by(case_number=case_number)
    
    # Apply sorting
    if sort_by == 'date_desc':
        query = query.order_by(Evidence.date_collected.desc())
    elif sort_by == 'date_asc':
        query = query.order_by(Evidence.date_collected.asc())
    elif sort_by == 'name':
        query = query.order_by(Evidence.name.asc())
    elif sort_by == 'case':
        query = query.order_by(Evidence.case_number.asc())
    
    evidence_items = query.all()
    
    # Get unique case numbers for filter dropdown
    case_numbers = db.session.query(Evidence.case_number)\
        .filter_by(created_by=current_user.id)\
        .distinct().all()
    case_numbers = [c[0] for c in case_numbers if c[0]]
    
    return render_template('evidence_list.html',
                         evidence_items=evidence_items,
                         search=search,
                         evidence_type=evidence_type,
                         case_number=case_number,
                         sort_by=sort_by,
                         case_numbers=case_numbers)


@app.route('/evidence/add', methods=['GET', 'POST'])
@login_required
def add_evidence():
    if request.method == 'POST':
        name = request.form.get('name')
        evidence_type = request.form.get('type')
        description = request.form.get('description')
        case_number = request.form.get('case_number')
        date_collected = request.form.get('date_collected')
        file = request.files.get('file')
        
        if not name or not evidence_type or not date_collected:
            flash('Name, type, and date collected are required', 'error')
            return render_template('add_evidence.html')
        
        # Handle file upload
        file_path = None
        if file and file.filename and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            # Add timestamp to avoid conflicts
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{timestamp}_{filename}"
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
        
        try:
            date_obj = datetime.strptime(date_collected, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid date format', 'error')
            return render_template('add_evidence.html')
        
        evidence = Evidence(
            name=name,
            type=evidence_type,
            description=description,
            case_number=case_number,
            date_collected=date_obj,
            file_path=file_path,
            classification=request.form.get('classification', 'CONFIDENTIAL'),
            status=request.form.get('status', 'ACTIVE'),
            created_by=current_user.id
        )
        
        # Generate official evidence ID
        while True:
            evidence_id = Evidence.generate_evidence_id()
            # Ensure uniqueness
            if not Evidence.query.filter_by(evidence_id=evidence_id).first():
                evidence.evidence_id = evidence_id
                break
        
        db.session.add(evidence)
        db.session.commit()
        
        flash('Evidence added successfully', 'success')
        return redirect(url_for('evidence_list'))
    
    return render_template('add_evidence.html')


@app.route('/evidence/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_evidence(id):
    evidence = Evidence.query.get_or_404(id)
    
    # Ensure user owns this evidence
    if evidence.created_by != current_user.id:
        flash('You do not have permission to edit this evidence', 'error')
        return redirect(url_for('evidence_list'))
    
    if request.method == 'POST':
        evidence.name = request.form.get('name')
        evidence.type = request.form.get('type')
        evidence.description = request.form.get('description')
        evidence.case_number = request.form.get('case_number')
        evidence.classification = request.form.get('classification', 'CONFIDENTIAL')
        evidence.status = request.form.get('status', 'ACTIVE')
        date_collected = request.form.get('date_collected')
        file = request.files.get('file')
        
        try:
            evidence.date_collected = datetime.strptime(date_collected, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid date format', 'error')
            return render_template('edit_evidence.html', evidence=evidence)
        
        # Handle new file upload
        if file and file.filename and allowed_file(file.filename):
            # Delete old file if exists
            if evidence.file_path and os.path.exists(evidence.file_path):
                os.remove(evidence.file_path)
            
            filename = secure_filename(file.filename)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{timestamp}_{filename}"
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            evidence.file_path = file_path
        
        evidence.updated_at = datetime.utcnow()
        db.session.commit()
        
        flash('Evidence updated successfully', 'success')
        return redirect(url_for('evidence_list'))
    
    return render_template('edit_evidence.html', evidence=evidence)


@app.route('/evidence/<int:id>/delete', methods=['POST'])
@login_required
def delete_evidence(id):
    evidence = Evidence.query.get_or_404(id)
    
    # Ensure user owns this evidence
    if evidence.created_by != current_user.id:
        flash('You do not have permission to delete this evidence', 'error')
        return redirect(url_for('evidence_list'))
    
    # Delete associated file
    if evidence.file_path and os.path.exists(evidence.file_path):
        os.remove(evidence.file_path)
    
    db.session.delete(evidence)
    db.session.commit()
    
    flash('Evidence deleted successfully', 'success')
    return redirect(url_for('evidence_list'))


@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/api/stats')
@login_required
def api_stats():
    """API endpoint for dashboard charts"""
    # Evidence count by type
    type_counts = db.session.query(Evidence.type, db.func.count(Evidence.id))\
        .filter_by(created_by=current_user.id)\
        .group_by(Evidence.type).all()
    
    type_data = {type: count for type, count in type_counts}
    
    # Evidence count by case (top 10)
    case_counts = db.session.query(Evidence.case_number, db.func.count(Evidence.id))\
        .filter_by(created_by=current_user.id)\
        .group_by(Evidence.case_number)\
        .order_by(db.func.count(Evidence.id).desc())\
        .limit(10).all()
    
    case_data = {case or 'Unassigned': count for case, count in case_counts}
    
    return jsonify({
        'types': type_data,
        'cases': case_data
    })


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        ensure_database_schema()

        # Create a default admin user if no users exist
        if User.query.count() == 0:
            admin = User(username='admin', email='admin@example.com')
            admin.set_password('admin')
            db.session.add(admin)
            db.session.commit()
            print("Default admin user created: username='admin', password='admin'")

    app.run(debug=True)

