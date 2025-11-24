from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta, UTC
import os
from functools import wraps
from sqlalchemy.sql import func
from flask_mail import Mail, Message

app = Flask(__name__)
# Add date filter to Jinja2
@app.template_filter('date')
def date_filter(value, format='%Y-%m-%d'):
    if value is None:
        return ""
    if isinstance(value, str):
        try:
            value = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            return value
    return value.strftime(format)

# Add nl2br filter to Jinja2
@app.template_filter('nl2br')
def nl2br_filter(value):
    if not value:
        return ""
    return value.replace('\n', '<br>')

# Enhanced security configuration
app.config['SECRET_KEY'] = os.urandom(32)  # Generate a secure random key
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///crms.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=24)  # Set session lifetime
app.config['SESSION_COOKIE_SECURE'] = False  # Set to True in production with HTTPS
app.config['SESSION_COOKIE_HTTPONLY'] = True  # Prevent JavaScript access to cookies
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'  # CSRF protection

# Flask-Mail configuration (replace with your SMTP details)
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'your_email@gmail.com'      # Your email
app.config['MAIL_PASSWORD'] = 'your_email_password'        # Your email password or app password
app.config['MAIL_DEFAULT_SENDER'] = 'your_email@gmail.com' # Your email

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please log in to access this page.'
login_manager.login_message_category = 'info'
login_manager.session_protection = 'strong'  # Enhanced session protection

# Session configuration
@app.before_request
def before_request():
    session.permanent = True  # Use permanent session
    if current_user.is_authenticated:
        # Update last active timestamp
        current_user.last_active = datetime.now(UTC)
        db.session.commit()

# Context processor to inject current year into all templates
@app.context_processor
def inject_now():
    return {'now': datetime.now(UTC)}

# Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    first_name = db.Column(db.String(50))
    last_name = db.Column(db.String(50))
    phone = db.Column(db.String(20))
    user_type = db.Column(db.String(20))  # student, cdc, coordinator
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(UTC))
    last_active = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC))
    is_active = db.Column(db.Boolean, default=True)
    login_attempts = db.Column(db.Integer, default=0)
    locked_until = db.Column(db.DateTime(timezone=True))
    cdc_profile = db.relationship('CDCMember', backref='user', uselist=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method='pbkdf2:sha256:260000')

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def lock_account(self, duration_minutes=30):
        self.locked_until = datetime.now(UTC) + timedelta(minutes=duration_minutes)
        self.login_attempts = 0
        db.session.commit()

    def increment_login_attempts(self):
        self.login_attempts += 1
        if self.login_attempts >= 5:  # Lock after 5 failed attempts
            self.lock_account()
        db.session.commit()

    def is_locked(self):
        if self.locked_until and self.locked_until > datetime.now(UTC):
            return True
        if self.locked_until:  # Reset if lock has expired
            self.locked_until = None
            self.login_attempts = 0
            db.session.commit()
        return False

    def reset_login_attempts(self):
        self.login_attempts = 0
        self.locked_until = None
        db.session.commit()

class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    roll_number = db.Column(db.String(20), unique=True)
    branch = db.Column(db.String(50))
    semester = db.Column(db.Integer)
    cgpa = db.Column(db.Float)
    batch = db.Column(db.String(20))
    applications = db.relationship('JobApplication', backref='student', lazy=True)
    user = db.relationship('User', backref='student_profile', uselist=False)

class CDCMember(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    employee_id = db.Column(db.String(20), unique=True)
    department = db.Column(db.String(50))
    designation = db.Column(db.String(50))

class Coordinator(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    employee_id = db.Column(db.String(20), unique=True)
    department = db.Column(db.String(50))
    experience = db.Column(db.Integer)

class Job(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_name = db.Column(db.String(100))
    job_title = db.Column(db.String(100))
    job_type = db.Column(db.String(50))
    location = db.Column(db.String(100))
    package = db.Column(db.Float)
    positions = db.Column(db.Integer)
    description = db.Column(db.Text)
    requirements = db.Column(db.Text)
    min_cgpa = db.Column(db.Float)
    deadline = db.Column(db.DateTime(timezone=True), nullable=False)  # Make deadline required and timezone-aware
    skills = db.Column(db.String(200))
    selection_process = db.Column(db.Text)
    allow_backlog = db.Column(db.Integer, default=0)
    posted_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(UTC))
    applications = db.relationship('JobApplication', backref='job', lazy=True)

class JobApplication(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey('job.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    status = db.Column(db.String(20), default='pending')  # pending, shortlisted, rejected, selected
    applied_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(UTC))
    resume_path = db.Column(db.String(200))
    cover_letter = db.Column(db.Text)
    interviews = db.relationship('Interview', backref='application', lazy=True)

class Interview(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('job_application.id'), nullable=False)
    datetime = db.Column(db.DateTime(timezone=True), nullable=False)
    mode = db.Column(db.String(20))  # online or offline
    location = db.Column(db.String(200))  # meeting link or physical location
    notes = db.Column(db.Text)
    status = db.Column(db.String(20), default='scheduled')  # scheduled, completed, cancelled
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(UTC))

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    type = db.Column(db.String(20))  # info, alert, reminder, opportunity
    recipients = db.Column(db.String(20))  # all, eligible, placed, unplaced
    sent_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    sent_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(UTC))
    status = db.Column(db.String(20), default='sent')  # sent, delivered, read

    @property
    def type_badge(self):
        badge_map = {
            'info': 'info',
            'alert': 'danger',
            'reminder': 'warning',
            'opportunity': 'success'
        }
        return badge_map.get(self.type, 'secondary')

    @property
    def status_badge(self):
        badge_map = {
            'sent': 'primary',
            'delivered': 'info',
            'read': 'success'
        }
        return badge_map.get(self.status, 'secondary')

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# Role-based access control
def role_required(roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('login'))
            
            if not current_user.is_active:
                logout_user()
                flash('Your account is deactivated.', 'error')
                return render_template('login.html')
                
            if current_user.user_type not in roles:
                flash('You do not have access to this page.', 'error')
                return redirect(url_for('dashboard'))
            
            if current_user.user_type == 'cdc':
                cdc_member = CDCMember.query.filter_by(user_id=current_user.id).first()
                if not cdc_member:
                    flash('CDC profile not found. Contact support.', 'error')
                    logout_user()
                    return render_template('login.html')
            
            current_user.last_active = datetime.now(UTC)
            db.session.commit()
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        # Redirect to respective dashboards
        if current_user.user_type == 'cdc':
            cdc_member = CDCMember.query.filter_by(user_id=current_user.id).first()
            if not cdc_member:
                flash('CDC member profile not found. Please contact support.', 'error')
                logout_user()
                return render_template('login.html')  # Render login page instead of redirecting
            return redirect(url_for('cdc_dashboard'))

        elif current_user.user_type == 'student':
            return redirect(url_for('student_dashboard'))

        elif current_user.user_type == 'coordinator':
            return redirect(url_for('coordinator_dashboard'))

        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user_type = request.form.get('user_type')
        remember = request.form.get('remember', False) == 'on'

        user = User.query.filter_by(email=email).first()

        if user:
            if not user.is_active:
                flash('Your account is deactivated. Please contact support.', 'error')
                return render_template('login.html')

            if user.check_password(password):
                if user.user_type != user_type:
                    flash('Incorrect user type selected.', 'error')
                    return render_template('login.html')

                # For CDC members, verify profile
                if user.user_type == 'cdc':
                    cdc_member = CDCMember.query.filter_by(user_id=user.id).first()
                    if not cdc_member:
                        flash('CDC profile not found. Contact support.', 'error')
                        return render_template('login.html')

                login_user(user, remember=remember)
                session.permanent = True
                app.permanent_session_lifetime = timedelta(hours=24)

                next_page = request.args.get('next')
                if next_page and next_page.startswith('/'):
                    return redirect(next_page)

                # Redirect based on user type
                if user.user_type == 'cdc':
                    return redirect(url_for('cdc_dashboard'))
                elif user.user_type == 'student':
                    return redirect(url_for('student_dashboard'))
                elif user.user_type == 'coordinator':
                    return redirect(url_for('coordinator_dashboard'))
                return redirect(url_for('dashboard'))
            else:
                flash('Invalid password.', 'error')

        else:
            flash('No account found with this email.', 'error')

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    # Clear session data
    session.clear()
    logout_user()
    flash('You have been successfully logged out.', 'success')
    return redirect(url_for('login'))

@app.route('/signup/student', methods=['GET', 'POST'])
def student_signup():
    if request.method == 'POST':
        try:
            # Create user
            user = User(
                email=request.form['email'],
                first_name=request.form['firstName'],
                last_name=request.form['lastName'],
                phone=request.form['phone'],
                user_type='student'
            )
            user.set_password(request.form['password'])
            db.session.add(user)
            db.session.flush()

            # Create student
            student = Student(
                user_id=user.id,
                roll_number=request.form['rollNumber'],
                branch=request.form['branch'],
                semester=int(request.form['semester']),
                cgpa=float(request.form['cgpa']),
                batch=request.form['batch']
            )
            db.session.add(student)
            db.session.commit()

            return jsonify({'success': True, 'redirect_url': url_for('login')})
        except Exception as e:
            db.session.rollback()
            return jsonify({'success': False, 'message': str(e)})

    return render_template('student-signup.html', current_year=datetime.now(UTC).year)

@app.route('/signup/cdc', methods=['GET', 'POST'])
def cdc_signup():
    if request.method == 'POST':
        try:
            # Check if email already exists
            if User.query.filter_by(email=request.form['email']).first():
                return jsonify({'success': False, 'message': 'Email already registered'})

            # Create user
            user = User(
                email=request.form['email'],
                first_name=request.form['firstName'],
                last_name=request.form['lastName'],
                phone=request.form['phone'],
                user_type='cdc',
                is_active=True
            )
            user.set_password(request.form['password'])
            db.session.add(user)
            db.session.flush()  # Get the user ID

            # Create CDC member
            cdc_member = CDCMember(
                user_id=user.id,
                employee_id=request.form['employeeId'],
                department=request.form['department'],
                designation=request.form['designation']
            )
            db.session.add(cdc_member)
            db.session.commit()

            # Instead of logging in, redirect to login page
            return jsonify({
                'success': True, 
                'message': 'Registration successful! Please login.',
                'redirect_url': url_for('login')
            })
        except Exception as e:
            db.session.rollback()
            return jsonify({'success': False, 'message': str(e)})

    return render_template('cdc-signup.html')

@app.route('/signup/coordinator', methods=['GET', 'POST'])
def coordinator_signup():
    if request.method == 'POST':
        try:
            # Create user
            user = User(
                email=request.form['email'],
                first_name=request.form['firstName'],
                last_name=request.form['lastName'],
                phone=request.form['phone'],
                user_type='coordinator'
            )
            user.set_password(request.form['password'])
            db.session.add(user)
            db.session.flush()

            # Create coordinator
            coordinator = Coordinator(
                user_id=user.id,
                employee_id=request.form['employeeId'],
                department=request.form['department'],
                experience=int(request.form['experience'])
            )
            db.session.add(coordinator)
            db.session.commit()

            return jsonify({'success': True, 'redirect_url': url_for('login')})
        except Exception as e:
            db.session.rollback()
            return jsonify({'success': False, 'message': str(e)})

    return render_template('coordinator-signup.html')

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.user_type == 'student':
        return redirect(url_for('student_dashboard'))
    elif current_user.user_type == 'cdc':
        return redirect(url_for('cdc_dashboard'))
    elif current_user.user_type == 'coordinator':
        return redirect(url_for('coordinator_dashboard'))

    flash('Invalid user type. Please contact support.', 'error')
    return redirect(url_for('logout'))  # Instead of looping back to login

@app.route('/jobs/available')
def available_jobs():
    page = request.args.get('page', 1, type=int)
    per_page = 9  # Number of jobs per page

    # Get filter parameters
    search = request.args.get('search', '')
    job_type = request.args.get('jobType', '')
    location = request.args.get('location', '')
    package_range = request.args.get('package', '')

    # Base query
    query = Job.query

    # Apply filters
    if search:
        query = query.filter(
            db.or_(
                Job.job_title.ilike(f'%{search}%'),
                Job.company_name.ilike(f'%{search}%'),
                Job.description.ilike(f'%{search}%')
            )
        )
    if job_type:
        query = query.filter(Job.job_type == job_type)
    if location:
        query = query.filter(Job.location == location)
    if package_range:
        min_package, max_package = map(float, package_range.split('-'))
        query = query.filter(Job.package.between(min_package, max_package))

    # Get paginated results
    jobs = query.order_by(Job.created_at.desc()).paginate(page=page, per_page=per_page)

    # Get unique locations for filter dropdown
    locations = db.session.query(Job.location).distinct().all()
    locations = [loc[0] for loc in locations]

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        # Return JSON for AJAX requests
        return jsonify({
            'jobs': [job.to_dict() for job in jobs.items],
            'current_page': jobs.page,
            'total_pages': jobs.pages
        })

    return render_template('available_jobs.html',
                         jobs=jobs.items,
                         current_page=jobs.page,
                         total_pages=jobs.pages,
                         locations=locations)

@app.route('/jobs/post', methods=['GET', 'POST'])
@login_required
@role_required(['cdc', 'coordinator'])
def post_job():
    if request.method == 'POST':
        try:
            # Convert deadline to timezone-aware datetime
            deadline = datetime.strptime(request.form['deadline'], '%Y-%m-%d')
            deadline = deadline.replace(tzinfo=UTC)  # Make it timezone-aware
            
            job = Job(
                company_name=request.form['companyName'],
                job_title=request.form['jobTitle'],
                job_type=request.form['jobType'],
                location=request.form['location'],
                package=float(request.form['package']),
                positions=int(request.form['positions']),
                description=request.form['description'],
                requirements=request.form['requirements'],
                min_cgpa=float(request.form['minCGPA']),
                deadline=deadline,
                skills=request.form['skills'],
                selection_process=request.form['selectionProcess'],
                allow_backlog=request.form.get('backlogCount', type=int),
                posted_by=current_user.id
            )
            db.session.add(job)
            db.session.commit()

            # Redirect based on user type
            if current_user.user_type == 'cdc':
                return jsonify({'success': True, 'redirect_url': url_for('cdc_dashboard')})
            else:
                return jsonify({'success': True, 'redirect_url': url_for('available_jobs')})
        except Exception as e:
            db.session.rollback()
            return jsonify({'success': False, 'message': str(e)})

    return render_template('post-job.html')

@app.route('/jobs/<int:job_id>')
def job_details(job_id):
    job = Job.query.get_or_404(job_id)
    now = datetime.now(UTC)  # Get current time in UTC
    
    # Check if user has already applied (if they're a student)
    has_applied = False
    if current_user.is_authenticated and current_user.user_type == 'student':
        student = Student.query.filter_by(user_id=current_user.id).first()
        if student:
            has_applied = JobApplication.query.filter_by(
                job_id=job.id,
                student_id=student.id
            ).first() is not None
    
    return render_template('job_details.html', 
                         job=job, 
                         now=now,
                         has_applied=has_applied,
                         UTC=UTC)  # Pass UTC to template

@app.route('/jobs/<int:job_id>/apply', methods=['POST'])
@login_required
@role_required(['student'])
def apply_job(job_id):
    job = Job.query.get_or_404(job_id)
    student = Student.query.filter_by(user_id=current_user.id).first()

    # Check if already applied
    existing_application = JobApplication.query.filter_by(
        job_id=job.id, student_id=student.id
    ).first()
    if existing_application:
        return jsonify({'success': False, 'message': 'You have already applied for this job'})

    # Check eligibility
    if student.cgpa < job.min_cgpa:
        return jsonify({'success': False, 'message': 'Your CGPA does not meet the minimum requirement'})

    try:
        # Handle resume upload
        resume = request.files['resume']
        if resume:
            # Ensure upload directory exists
            upload_dir = os.path.join('static', 'uploads', 'resumes')
            if not os.path.exists(upload_dir):
                os.makedirs(upload_dir)
            
            filename = f"resume_{student.id}_{job.id}_{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}.pdf"
            resume_path = os.path.join('uploads', 'resumes', filename)  # Store relative path
            resume.save(os.path.join('static', resume_path))
        else:
            resume_path = None

        application = JobApplication(
            job_id=job.id,
            student_id=student.id,
            cover_letter=request.form.get('coverLetter'),
            resume_path=resume_path
        )
        db.session.add(application)
        db.session.commit()

        return jsonify({'success': True, 'message': 'Application submitted successfully'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@app.route('/applications/<int:application_id>')
@login_required
def application_details(application_id):
    application = JobApplication.query.get_or_404(application_id)
    
    # Check if user has permission to view this application
    if current_user.user_type == 'student':
        if application.student.user_id != current_user.id:
            flash('You do not have permission to view this application', 'error')
            return redirect(url_for('dashboard'))
    
    return render_template('application.html', application=application)

@app.route('/applications/<int:application_id>/update-status', methods=['POST'])
@login_required
@role_required(['cdc', 'coordinator'])
def update_application_status(application_id):
    application = JobApplication.query.get_or_404(application_id)
    new_status = request.form.get('status')
    notes = request.form.get('notes')

    try:
        application.status = new_status
        db.session.commit()
        return jsonify({'success': True, 'message': 'Application status updated successfully'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@app.route('/student/profile/update', methods=['POST'])
@login_required
@role_required(['student'])
def update_student_profile():
    try:
        student = Student.query.filter_by(user_id=current_user.id).first()
        
        # Only update semester and CGPA
        student.semester = int(request.form.get('semester'))
        student.cgpa = float(request.form.get('cgpa'))
        
        db.session.commit()
        return jsonify({'success': True, 'message': 'Profile updated successfully'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@app.route('/student/dashboard')
@login_required
@role_required(['student'])
def student_dashboard():
    try:
        # Get student details
        student = Student.query.filter_by(user_id=current_user.id).first()
        if not student:
            flash('Student profile not found.', 'error')
            return redirect(url_for('dashboard'))
        
        # Get current time in UTC
        now = datetime.now(UTC)
        
        # Get student's applications
        applications = JobApplication.query.filter_by(student_id=student.id).order_by(JobApplication.applied_at.desc()).all()
        
        # Get available jobs (not expired)
        available_jobs = Job.query.filter(
            Job.deadline >= now
        ).order_by(Job.created_at.desc()).all()
        
        # Get upcoming interviews
        upcoming_interviews = Interview.query.join(JobApplication).filter(
            JobApplication.student_id == student.id,
            Interview.datetime >= now,
            Interview.status == 'scheduled'
        ).order_by(Interview.datetime).all()
        
        return render_template('student_dashboard.html',
                             student=student,
                             applications=applications,
                             available_jobs=available_jobs,
                             upcoming_interviews=upcoming_interviews,
                             now=now)
    except Exception as e:
        flash(f'Error loading dashboard: {str(e)}', 'error')
        return redirect(url_for('login'))

@app.route('/cdc/dashboard')
@login_required
@role_required(['cdc'])
def cdc_dashboard():
    try:
        # Get CDC member details
        cdc_member = CDCMember.query.filter_by(user_id=current_user.id).first()
        if not cdc_member:
            flash('CDC member profile not found. Please contact support.', 'error')
            logout_user()
            return render_template('login.html')
        
        # Get current time in UTC
        now = datetime.now(UTC)
        
        # Get active jobs (not expired) - ensure deadline is timezone-aware
        active_jobs = Job.query.filter(
            Job.deadline >= now
        ).order_by(Job.created_at.desc()).all()
        
        # Get all applications with timezone-aware applied_at
        applications = JobApplication.query.order_by(JobApplication.applied_at.desc()).all()
        
        # Filter applications by status
        pending_applications = [app for app in applications if app.status == 'pending']
        shortlisted_applications = [app for app in applications if app.status == 'shortlisted']
        
        # Get upcoming interviews - ensure datetime is timezone-aware
        upcoming_interviews = Interview.query.filter(
            Interview.datetime >= now,
            Interview.status == 'scheduled'
        ).order_by(Interview.datetime).all()
        
        # Debug print statements
        print(f"CDC Member: {cdc_member}")
        print(f"Active Jobs: {len(active_jobs)}")
        print(f"Applications: {len(applications)}")
        print(f"Upcoming Interviews: {len(upcoming_interviews)}")
        
        return render_template('cdc_dashboard.html',
                             current_user=current_user,
                             cdc_member=cdc_member,
                             active_jobs=active_jobs,
                             applications=applications,
                             pending_applications=pending_applications,
                             shortlisted_applications=shortlisted_applications,
                             upcoming_interviews=upcoming_interviews,
                             now=now)
    except Exception as e:
        print(f'Error loading dashboard: {str(e)}')  # Debug logging
        flash(f'Error loading dashboard: {str(e)}', 'error')
        return render_template('login.html')

@app.route('/jobs/<int:job_id>/delete', methods=['POST'])
@login_required
@role_required(['cdc', 'coordinator'])
def delete_job(job_id):
    job = Job.query.get_or_404(job_id)
    try:
        db.session.delete(job)
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@app.route('/interviews/schedule', methods=['POST'])
@login_required
@role_required(['cdc', 'coordinator'])
def schedule_interview():
    try:
        # Get form data
        application_id = request.form.get('applicationId')
        interview_date = request.form.get('interviewDate')
        interview_time = request.form.get('interviewTime')
        mode = request.form.get('interviewMode')
        location = request.form.get('interviewLocation')
        notes = request.form.get('interviewNotes')
        
        # Combine date and time and make it timezone-aware
        interview_datetime = datetime.strptime(
            f"{interview_date} {interview_time}",
            "%Y-%m-%d %H:%M"
        ).replace(tzinfo=UTC)  # Make it timezone-aware
        
        # Create interview
        interview = Interview(
            application_id=application_id,
            datetime=interview_datetime,
            mode=mode,
            location=location,
            notes=notes
        )
        
        # Update application status to 'interview_scheduled'
        application = JobApplication.query.get(application_id)
        application.status = 'shortlisted'
        
        db.session.add(interview)
        db.session.commit()
        
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@app.route('/interviews/<int:interview_id>/cancel', methods=['POST'])
@login_required
@role_required(['cdc', 'coordinator'])
def cancel_interview(interview_id):
    interview = Interview.query.get_or_404(interview_id)
    try:
        interview.status = 'cancelled'
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@app.route('/applications/filter', methods=['GET'])
@login_required
@role_required(['cdc', 'coordinator'])
def filter_applications():
    status = request.args.get('status', 'all')
    
    query = JobApplication.query
    
    if status != 'all':
        query = query.filter(JobApplication.status == status)
    
    applications = query.order_by(JobApplication.applied_at.desc()).all()
    
    return jsonify({
        'success': True,
        'applications': [application.to_dict() for application in applications]
    })

@app.route('/coordinator/dashboard')
@login_required
@role_required(['coordinator'])
def coordinator_dashboard():
    coordinator = Coordinator.query.filter_by(user_id=current_user.id).first()
    if not coordinator:
        flash('Coordinator profile not found.', 'error')
        return redirect(url_for('dashboard'))
    
    # Get department students
    department_students = Student.query.filter_by(branch=coordinator.department).all()
    
    # Get applications for department students
    student_ids = [student.id for student in department_students]
    applications = JobApplication.query.filter(JobApplication.student_id.in_(student_ids)).all()
    
    # Get pending applications
    pending_applications = [app for app in applications if app.status == 'pending']
    
    # Get today's interviews for department students
    now = datetime.now(UTC)
    today = now.date()
    today_interviews = Interview.query.join(JobApplication).filter(
        JobApplication.student_id.in_(student_ids),
        func.date(Interview.datetime) == today,
        Interview.status == 'scheduled'
    ).all()
    
    # Get notifications
    notifications = Notification.query.filter_by(recipients='all').order_by(Notification.sent_at.desc()).all()
    
    # Calculate student statistics
    applied_students = set(app.student_id for app in applications)
    non_applied_students = [student for student in department_students if student.id not in applied_students]
    
    # Get application counts per student
    student_application_counts = {}
    for student in department_students:
        count = JobApplication.query.filter_by(student_id=student.id).count()
        student_application_counts[student.id] = count
    
    return render_template('coordinator_dashboard.html',
                         coordinator=coordinator,
                         department_students=department_students,
                         applications=applications,
                         pending_applications=pending_applications,
                         today_interviews=today_interviews,
                         notifications=notifications,
                         now=now,
                         non_applied_students=non_applied_students,
                         student_application_counts=student_application_counts)

@app.route('/coordinator/notifications/send', methods=['POST'])
@login_required
@role_required(['coordinator'])
def send_notification():
    try:
        notification = Notification(
            title=request.form['title'],
            message=request.form['message'],
            type=request.form['type'],
            recipients=request.form['recipients'],
            sent_by=current_user.id
        )
        db.session.add(notification)
        db.session.commit()

        # Send email to students
        if notification.recipients == 'all':
            students = User.query.filter_by(user_type='student').all()
        else:
            # Add more recipient logic as needed
            students = User.query.filter_by(user_type='student').all()

        for student in students:
            msg = Message(
                subject=f"Notification: {notification.title}",
                recipients=[student.email],
                body=notification.message
            )
            mail.send(msg)

        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@app.route('/coordinator/notifications/<int:notification_id>')
@login_required
@role_required(['coordinator'])
def view_notification(notification_id):
    notification = Notification.query.get_or_404(notification_id)
    
    # Check if coordinator has permission to view this notification
    coordinator = Coordinator.query.filter_by(user_id=current_user.id).first()
    if notification.sent_by != current_user.id:
        flash('You do not have permission to view this notification', 'error')
        return redirect(url_for('coordinator_dashboard'))
    
    return render_template('notification_details.html', notification=notification)

@app.route('/coordinator/interviews/schedule/<int:application_id>')
@login_required
@role_required(['coordinator'])
def schedule_interview_form(application_id):
    application = JobApplication.query.get_or_404(application_id)
    
    # Check if coordinator has permission to schedule interview
    coordinator = Coordinator.query.filter_by(user_id=current_user.id).first()
    if application.student.branch != coordinator.department:
        flash('You do not have permission to schedule interviews for this student', 'error')
        return redirect(url_for('coordinator_dashboard'))
    
    return render_template('schedule_interview.html', application=application)

@app.route('/coordinator/interviews/<int:interview_id>')
@login_required
@role_required(['coordinator'])
def view_interview(interview_id):
    interview = Interview.query.get_or_404(interview_id)
    
    # Check if coordinator has permission to view this interview
    coordinator = Coordinator.query.filter_by(user_id=current_user.id).first()
    if interview.application.student.branch != coordinator.department:
        flash('You do not have permission to view this interview', 'error')
        return redirect(url_for('coordinator_dashboard'))
    
    return render_template('interview_details.html', interview=interview)

@app.route('/coordinator/interviews/<int:interview_id>/update-status', methods=['POST'])
@login_required
@role_required(['coordinator'])
def update_interview_status(interview_id):
    interview = Interview.query.get_or_404(interview_id)
    
    # Check if coordinator has permission to update this interview
    coordinator = Coordinator.query.filter_by(user_id=current_user.id).first()
    if interview.application.student.branch != coordinator.department:
        return jsonify({
            'success': False,
            'message': 'You do not have permission to update this interview'
        })
    
    try:
        interview.status = request.form['status']
        if request.form.get('feedback'):
            interview.notes = request.form['feedback']
        
        # If interview is completed, update application status
        if interview.status == 'completed':
            interview.application.status = 'interviewed'
        elif interview.status == 'no_show':
            interview.application.status = 'no_show'
        
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@app.route('/jobs/<int:job_id>/edit', methods=['GET', 'POST'])
@login_required
@role_required(['cdc', 'coordinator'])  # Adjust roles as necessary
def edit_job(job_id):
    job = Job.query.get_or_404(job_id)
    if request.method == 'POST':
        # Handle form submission and update job details
        job.title = request.form['title']
        job.description = request.form['description']
        # Add other fields as necessary
        db.session.commit()
        flash('Job updated successfully!', 'success')
        return redirect(url_for('job_details', job_id=job.id))
    
    return render_template('edit_job.html', job=job)

# Add this context processor to ensure all templates have access to UTC
@app.context_processor
def inject_utc():
    return {'UTC': UTC}

# Add this template filter to format datetime with timezone
@app.template_filter('format_datetime')
def format_datetime(value, format='%Y-%m-%d %H:%M'):
    if value is None:
        return ""
    if isinstance(value, str):
        try:
            value = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.strftime(format)

# Add this template filter to check if datetime is in the past
@app.template_filter('is_past')
def is_past(value):
    if value is None:
        return True
    if isinstance(value, str):
        try:
            value = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            return True
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value < datetime.now(UTC)

# Add this template filter to get time until
@app.template_filter('time_until')
def time_until(value):
    if value is None:
        return ""
    if isinstance(value, str):
        try:
            value = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    delta = value - datetime.now(UTC)
    if delta.days > 0:
        return f"{delta.days} days"
    elif delta.seconds >= 3600:
        hours = delta.seconds // 3600
        return f"{hours} hours"
    elif delta.seconds >= 60:
        minutes = delta.seconds // 60
        return f"{minutes} minutes"
    else:
        return "Less than a minute"

if __name__ == '__main__':
    with app.app_context():
        # Create all tables if they don't exist
        db.create_all()
        
        # Create uploads directory structure
        upload_dirs = [
            os.path.join('static', 'uploads'),
            os.path.join('static', 'uploads', 'resumes')
        ]
        for directory in upload_dirs:
            if not os.path.exists(directory):
                os.makedirs(directory)
                print(f"Created directory: {directory}")
                
        print("Database initialized")
    app.run(debug=True) 