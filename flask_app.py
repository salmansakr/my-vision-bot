"""
=============================================================================
  مـتـجـر الألعاب العربي - Arabic Mobile Game Marketplace
  A production-ready Flask application for PythonAnywhere deployment
  
  Features:
  - Full RTL Arabic UI with Bootstrap-RTL
  - User auth, game uploads, reviews, admin panel
  - Dynamic carousels: Featured, Most Downloaded, Top Rated, New Arrivals
  - Game approval workflow, report system, developer dashboard
  - CSRF protection, password hashing, upload limits
=============================================================================
"""

# ── Standard Library ──────────────────────────────────────────────────────────
import os
import secrets
from datetime import datetime, timedelta
from functools import wraps

# ── Third-party (pip install flask flask-sqlalchemy flask-login flask-wtf werkzeug)
from flask import (Flask, render_template_string, redirect, url_for,
                   flash, request, jsonify, abort)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (LoginManager, UserMixin, login_user, logout_user,
                         login_required, current_user)
from flask_wtf import FlaskForm
from flask_wtf.csrf import CSRFProtect
from wtforms import (StringField, PasswordField, TextAreaField,
                     SelectField, IntegerField, FloatField)
from wtforms.validators import DataRequired, Length, NumberRange, URL, Optional
from werkzeug.security import generate_password_hash, check_password_hash

# ══════════════════════════════════════════════════════════════════════════════
#  App & Config
# ══════════════════════════════════════════════════════════════════════════════

app = Flask(__name__)
app.config['SECRET_KEY']          = os.environ.get('SECRET_KEY', secrets.token_hex(32))
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///gamestore.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['WTF_CSRF_TIME_LIMIT'] = 3600  # 1 hour

db      = SQLAlchemy(app)
csrf    = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = 'يرجى تسجيل الدخول للوصول إلى هذه الصفحة.'
login_manager.login_message_category = 'warning'

# ══════════════════════════════════════════════════════════════════════════════
#  Models
# ══════════════════════════════════════════════════════════════════════════════

class User(db.Model, UserMixin):
    __tablename__ = 'users'
    id                   = db.Column(db.Integer, primary_key=True)
    username             = db.Column(db.String(64), unique=True, nullable=False)
    password_hash        = db.Column(db.String(256), nullable=False)
    is_admin             = db.Column(db.Boolean, default=False)
    is_banned            = db.Column(db.Boolean, default=False)
    monthly_upload_count = db.Column(db.Integer, default=0)
    last_upload_month    = db.Column(db.Integer, default=0)   # stores month int
    last_upload_year     = db.Column(db.Integer, default=0)
    created_at           = db.Column(db.DateTime, default=datetime.utcnow)

    games   = db.relationship('Game',   backref='developer', lazy='dynamic')
    reviews = db.relationship('Review', backref='author',    lazy='dynamic')
    reports = db.relationship('Report', backref='reporter',  lazy='dynamic')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def can_upload(self):
        """Returns True if developer hasn't hit the 2-upload/month limit."""
        now = datetime.utcnow()
        if self.last_upload_month != now.month or self.last_upload_year != now.year:
            return True
        return self.monthly_upload_count < 2

    def increment_upload(self):
        now = datetime.utcnow()
        if self.last_upload_month != now.month or self.last_upload_year != now.year:
            self.monthly_upload_count = 1
            self.last_upload_month    = now.month
            self.last_upload_year     = now.year
        else:
            self.monthly_upload_count += 1


class Game(db.Model):
    __tablename__ = 'games'
    id             = db.Column(db.Integer, primary_key=True)
    title          = db.Column(db.String(120), nullable=False)
    description    = db.Column(db.Text, nullable=False)
    category       = db.Column(db.String(60), nullable=False)
    external_link  = db.Column(db.String(512), nullable=False)
    icon_color     = db.Column(db.String(7), default='#6C63FF')  # placeholder icon bg
    developer_id   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    download_count = db.Column(db.Integer, default=0)
    rating_avg     = db.Column(db.Float, default=0.0)
    status         = db.Column(db.String(20), default='Pending')   # Pending/Approved/Suspended
    is_featured    = db.Column(db.Boolean, default=False)
    is_reported    = db.Column(db.Boolean, default=False)
    report_count   = db.Column(db.Integer, default=0)
    upload_date    = db.Column(db.DateTime, default=datetime.utcnow)

    reviews = db.relationship('Review', backref='game', lazy='dynamic',
                              cascade='all, delete-orphan')
    reports = db.relationship('Report', backref='game', lazy='dynamic',
                              cascade='all, delete-orphan')

    def update_rating(self):
        reviews = self.reviews.all()
        if reviews:
            self.rating_avg = sum(r.rating for r in reviews) / len(reviews)
        else:
            self.rating_avg = 0.0

    @property
    def status_label(self):
        labels = {'Pending': 'قيد المراجعة', 'Approved': 'مُعتمدة', 'Suspended': 'موقوفة'}
        return labels.get(self.status, self.status)

    @property
    def star_display(self):
        return '★' * round(self.rating_avg) + '☆' * (5 - round(self.rating_avg))


class Review(db.Model):
    __tablename__ = 'reviews'
    id         = db.Column(db.Integer, primary_key=True)
    game_id    = db.Column(db.Integer, db.ForeignKey('games.id'), nullable=False)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    rating     = db.Column(db.Integer, nullable=False)
    comment    = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Report(db.Model):
    __tablename__ = 'reports'
    id         = db.Column(db.Integer, primary_key=True)
    game_id    = db.Column(db.Integer, db.ForeignKey('games.id'), nullable=False)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    reason     = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ══════════════════════════════════════════════════════════════════════════════
#  Forms (Flask-WTF with CSRF)
# ══════════════════════════════════════════════════════════════════════════════

CATEGORIES = [
    ('أكشن',     'أكشن'),
    ('مغامرة',   'مغامرة'),
    ('ألغاز',    'ألغاز'),
    ('رياضة',    'رياضة'),
    ('سباق',     'سباق'),
    ('استراتيجية','استراتيجية'),
    ('تعليمي',   'تعليمي'),
    ('أخرى',     'أخرى'),
]

ICON_COLORS = ['#6C63FF','#FF6584','#43B89C','#F7971E','#0093E9',
               '#8EC5FC','#D4145A','#12C2E9','#FBB034','#00C853']

class RegisterForm(FlaskForm):
    username = StringField('اسم المستخدم', validators=[DataRequired(), Length(3, 64)])
    password = PasswordField('كلمة المرور', validators=[DataRequired(), Length(6)])

class LoginForm(FlaskForm):
    username = StringField('اسم المستخدم', validators=[DataRequired()])
    password = PasswordField('كلمة المرور', validators=[DataRequired()])

class GameForm(FlaskForm):
    title        = StringField('اسم اللعبة',    validators=[DataRequired(), Length(2, 120)])
    description  = TextAreaField('الوصف',        validators=[DataRequired(), Length(10)])
    category     = SelectField('الفئة',          choices=CATEGORIES, validators=[DataRequired()])
    external_link= StringField('رابط التحميل',   validators=[DataRequired(), URL()])
    icon_color   = SelectField('لون الأيقونة',   choices=[(c,c) for c in ICON_COLORS])

class ReviewForm(FlaskForm):
    rating  = SelectField('التقييم', choices=[(str(i), '★'*i) for i in range(1,6)],
                          validators=[DataRequired()])
    comment = TextAreaField('التعليق', validators=[Optional(), Length(max=500)])

class UpdateLinkForm(FlaskForm):
    external_link = StringField('رابط التحميل الجديد', validators=[DataRequired(), URL()])

class ReportForm(FlaskForm):
    reason = StringField('سبب البلاغ', validators=[DataRequired(), Length(5, 256)])

# ══════════════════════════════════════════════════════════════════════════════
#  Decorators
# ══════════════════════════════════════════════════════════════════════════════

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            abort(403)
        return f(*args, **kwargs)
    return decorated

def not_banned(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if current_user.is_authenticated and current_user.is_banned:
            flash('حسابك محظور. يرجى التواصل مع الإدارة.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated

# ══════════════════════════════════════════════════════════════════════════════
#  Helpers
# ══════════════════════════════════════════════════════════════════════════════

def visible_games():
    """Base query: approved, not reported, not banned developer."""
    banned_ids = [u.id for u in User.query.filter_by(is_banned=True).all()]
    q = Game.query.filter_by(status='Approved', is_reported=False)
    if banned_ids:
        q = q.filter(~Game.developer_id.in_(banned_ids))
    return q

# ══════════════════════════════════════════════════════════════════════════════
#  Templates (all inline for single-file deployment)
# ══════════════════════════════════════════════════════════════════════════════

BASE_HTML = r"""
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{% block title %}متجر الألعاب{% endblock %} | لُعبة</title>

  <!-- Bootstrap RTL -->
  <link rel="stylesheet"
        href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.rtl.min.css">
  <!-- Bootstrap Icons -->
  <link rel="stylesheet"
        href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css">
  <!-- Google Fonts - Arabic -->
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Cairo:wght@300;400;600;700;900&display=swap"
        rel="stylesheet">

  <style>
    :root {
      --bg-dark:    #0D0D0F;
      --bg-card:    #1A1A1F;
      --bg-card2:   #22222A;
      --accent:     #6C63FF;
      --accent2:    #FF6584;
      --text-main:  #F0F0F5;
      --text-muted: #888899;
      --border:     rgba(255,255,255,0.07);
      --radius:     16px;
      --radius-sm:  10px;
      --glow:       0 0 24px rgba(108,99,255,0.25);
    }
    * { box-sizing: border-box; }
    body {
      background: var(--bg-dark);
      color: var(--text-main);
      font-family: 'Cairo', sans-serif;
      min-height: 100vh;
    }
    a { color: var(--accent); text-decoration: none; }
    a:hover { color: #9d97ff; }

    /* ─── Navbar ─── */
    .navbar {
      background: rgba(13,13,15,0.92) !important;
      backdrop-filter: blur(16px);
      border-bottom: 1px solid var(--border);
      padding: 12px 0;
    }
    .navbar-brand {
      font-weight: 900;
      font-size: 1.6rem;
      background: linear-gradient(135deg, var(--accent), var(--accent2));
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
    }
    .nav-link { color: var(--text-muted) !important; font-weight: 600; }
    .nav-link:hover, .nav-link.active { color: var(--text-main) !important; }
    .btn-nav-cta {
      background: linear-gradient(135deg, var(--accent), var(--accent2));
      color: #fff !important;
      border-radius: 24px;
      padding: 6px 20px;
      font-weight: 700;
    }
    .btn-nav-cta:hover { opacity: 0.88; color: #fff !important; }

    /* ─── Search ─── */
    .search-wrap {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 40px;
      padding: 4px 4px 4px 16px;
      display: flex;
      align-items: center;
      gap: 8px;
      max-width: 420px;
      margin: 0 auto;
    }
    .search-wrap input {
      background: transparent;
      border: none;
      color: var(--text-main);
      font-family: 'Cairo', sans-serif;
      font-size: 0.95rem;
      flex: 1;
      outline: none;
    }
    .search-wrap input::placeholder { color: var(--text-muted); }
    .search-wrap .bi { color: var(--text-muted); font-size: 1.1rem; }

    /* ─── Section headers ─── */
    .section-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 20px;
    }
    .section-title {
      font-size: 1.3rem;
      font-weight: 800;
      color: var(--text-main);
    }
    .section-title span {
      display: inline-block;
      width: 4px;
      height: 22px;
      background: linear-gradient(var(--accent), var(--accent2));
      border-radius: 4px;
      margin-left: 10px;
      vertical-align: middle;
    }

    /* ─── Horizontal scroll carousel ─── */
    .carousel-scroll {
      display: flex;
      gap: 16px;
      overflow-x: auto;
      padding-bottom: 12px;
      scroll-snap-type: x mandatory;
      -webkit-overflow-scrolling: touch;
    }
    .carousel-scroll::-webkit-scrollbar { height: 4px; }
    .carousel-scroll::-webkit-scrollbar-track { background: var(--bg-dark); }
    .carousel-scroll::-webkit-scrollbar-thumb { background: var(--accent); border-radius: 4px; }
    .carousel-scroll .game-card { flex: 0 0 200px; scroll-snap-align: start; }

    /* ─── Featured banner ─── */
    .featured-banner {
      position: relative;
      border-radius: var(--radius);
      overflow: hidden;
      flex: 0 0 300px;
      scroll-snap-align: start;
    }
    .featured-banner .banner-bg {
      width: 100%;
      height: 180px;
      display: flex;
      align-items: flex-end;
      padding: 16px;
      background: linear-gradient(135deg, v, #1a1a2e);
    }
    .featured-badge {
      background: linear-gradient(135deg, #FFD700, #FFA500);
      color: #000;
      font-size: 0.7rem;
      font-weight: 800;
      padding: 3px 10px;
      border-radius: 20px;
      position: absolute;
      top: 12px;
      right: 12px;
    }

    /* ─── Game Card ─── */
    .game-card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      overflow: hidden;
      transition: transform 0.2s, box-shadow 0.2s;
    }
    .game-card:hover {
      transform: translateY(-4px);
      box-shadow: var(--glow);
    }
    .game-icon {
      width: 100%;
      height: 110px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 2.8rem;
      font-weight: 900;
      color: rgba(255,255,255,0.9);
    }
    .game-card-body { padding: 12px; }
    .game-card-title {
      font-weight: 700;
      font-size: 0.95rem;
      margin-bottom: 2px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .game-card-dev {
      font-size: 0.75rem;
      color: var(--text-muted);
      margin-bottom: 6px;
    }
    .game-meta {
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 0.78rem;
    }
    .stars { color: #FFD700; letter-spacing: -1px; }
    .dl-count { color: var(--text-muted); }
    .btn-download {
      display: block;
      text-align: center;
      background: linear-gradient(135deg, var(--accent), #8b84ff);
      color: #fff !important;
      border-radius: 10px;
      padding: 7px;
      font-size: 0.82rem;
      font-weight: 700;
      margin-top: 10px;
      transition: opacity 0.2s;
    }
    .btn-download:hover { opacity: 0.85; color: #fff; }

    /* ─── Category pills ─── */
    .cat-pill {
      display: inline-block;
      padding: 4px 14px;
      border-radius: 20px;
      font-size: 0.78rem;
      font-weight: 700;
      background: var(--bg-card2);
      border: 1px solid var(--border);
      color: var(--text-muted);
      cursor: pointer;
      transition: all 0.2s;
    }
    .cat-pill.active, .cat-pill:hover {
      background: var(--accent);
      color: #fff;
      border-color: var(--accent);
    }

    /* ─── Grid view ─── */
    .games-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
      gap: 16px;
    }

    /* ─── Forms / Auth pages ─── */
    .auth-card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 40px 32px;
      max-width: 420px;
      margin: 60px auto;
    }
    .auth-card h2 { font-weight: 900; margin-bottom: 28px; }
    .form-control, .form-select {
      background: var(--bg-card2) !important;
      border: 1px solid var(--border) !important;
      color: var(--text-main) !important;
      border-radius: var(--radius-sm) !important;
      font-family: 'Cairo', sans-serif;
    }
    .form-control:focus, .form-select:focus {
      box-shadow: 0 0 0 3px rgba(108,99,255,0.3) !important;
      border-color: var(--accent) !important;
    }
    .form-label { font-weight: 600; font-size: 0.88rem; color: var(--text-muted); }
    .btn-primary-grad {
      background: linear-gradient(135deg, var(--accent), var(--accent2));
      color: #fff;
      border: none;
      border-radius: var(--radius-sm);
      padding: 10px 24px;
      font-weight: 800;
      font-family: 'Cairo', sans-serif;
      font-size: 1rem;
      width: 100%;
      transition: opacity 0.2s;
    }
    .btn-primary-grad:hover { opacity: 0.88; color: #fff; }

    /* ─── Status badges ─── */
    .badge-pending   { background: #856404; color: #fff; }
    .badge-approved  { background: #0a5c36; color: #fff; }
    .badge-suspended { background: #842029; color: #fff; }

    /* ─── Admin table ─── */
    .admin-table { font-size: 0.88rem; }
    .admin-table th { color: var(--text-muted); font-weight: 600; white-space: nowrap; }
    .admin-table td { vertical-align: middle; }
    table.table { color: var(--text-main) !important; }
    .table-dark { --bs-table-bg: var(--bg-card) !important; }

    /* ─── Developer dashboard ─── */
    .stat-box {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 24px;
      text-align: center;
    }
    .stat-box .stat-num {
      font-size: 2.2rem;
      font-weight: 900;
      background: linear-gradient(135deg, var(--accent), var(--accent2));
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
    }
    .stat-box .stat-label { color: var(--text-muted); font-size: 0.85rem; font-weight: 600; }

    /* ─── Alerts ─── */
    .alert { border-radius: var(--radius-sm); border: none; font-weight: 600; }

    /* ─── Footer ─── */
    footer {
      border-top: 1px solid var(--border);
      padding: 32px 0;
      text-align: center;
      color: var(--text-muted);
      font-size: 0.85rem;
      margin-top: 60px;
    }

    /* ─── Hero ─── */
    .hero {
      text-align: center;
      padding: 60px 20px 40px;
    }
    .hero h1 { font-weight: 900; font-size: clamp(1.8rem, 5vw, 3rem); }
    .hero p { color: var(--text-muted); font-size: 1.05rem; max-width: 520px; margin: 0 auto; }
    .hero-accent {
      background: linear-gradient(135deg, var(--accent), var(--accent2));
      -webkit-background-clip: text;
    