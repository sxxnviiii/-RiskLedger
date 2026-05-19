"""
RiskLedger — Project Risk & Decision Log
==========================================
CRUD risk register with probability × impact heat matrix, decision journal
with outcome tracking, mitigation plans with owner/deadline, risk trend
analytics, and full audit trail.

Tech Stack: Flask + SQLAlchemy + Chart.js + Jinja2
Port: 5004 | Author: Saanvi (Tech PM Portfolio)
"""

import os, json
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'riskledger-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///riskledger.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'


# ═══════════════════════════════════════════════════════════════════════════════
# MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    def set_password(self, pw): self.password_hash = generate_password_hash(pw)
    def check_password(self, pw): return check_password_hash(self.password_hash, pw)


class Project(db.Model):
    __tablename__ = 'projects'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    code = db.Column(db.String(20))
    description = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    risks = db.relationship('Risk', backref='project', lazy=True, cascade='all, delete-orphan')
    decisions = db.relationship('Decision', backref='project', lazy=True, cascade='all, delete-orphan')

    @property
    def open_risks(self):
        return [r for r in self.risks if r.status in ('open', 'mitigating')]

    @property
    def critical_risks(self):
        return [r for r in self.risks if r.risk_score >= 15 and r.status != 'closed']

    @property
    def avg_risk_score(self):
        active = [r for r in self.risks if r.status != 'closed']
        if not active: return 0
        return round(sum(r.risk_score for r in active) / len(active), 1)


class Risk(db.Model):
    __tablename__ = 'risks'
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(50), default='technical')  # technical, schedule, budget, resource, scope, external, compliance
    probability = db.Column(db.Integer, default=3)  # 1-5
    impact = db.Column(db.Integer, default=3)  # 1-5
    status = db.Column(db.String(20), default='open')  # open, mitigating, accepted, transferred, closed
    priority = db.Column(db.String(10), default='medium')  # critical, high, medium, low
    owner = db.Column(db.String(100))
    trigger = db.Column(db.Text)  # What triggers this risk
    response_strategy = db.Column(db.String(20))  # avoid, mitigate, transfer, accept
    contingency_plan = db.Column(db.Text)
    residual_probability = db.Column(db.Integer)
    residual_impact = db.Column(db.Integer)
    identified_date = db.Column(db.Date, default=datetime.utcnow)
    review_date = db.Column(db.Date)
    closed_date = db.Column(db.Date)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    mitigations = db.relationship('Mitigation', backref='risk', lazy=True, cascade='all, delete-orphan')
    history = db.relationship('RiskHistory', backref='risk', lazy=True, cascade='all, delete-orphan')

    @property
    def risk_score(self):
        return self.probability * self.impact

    @property
    def residual_score(self):
        if self.residual_probability and self.residual_impact:
            return self.residual_probability * self.residual_impact
        return self.risk_score

    @property
    def severity(self):
        s = self.risk_score
        if s >= 20: return 'critical'
        if s >= 15: return 'high'
        if s >= 8: return 'medium'
        return 'low'

    @property
    def needs_review(self):
        if not self.review_date: return True
        return datetime.utcnow().date() >= self.review_date


class Mitigation(db.Model):
    __tablename__ = 'mitigations'
    id = db.Column(db.Integer, primary_key=True)
    risk_id = db.Column(db.Integer, db.ForeignKey('risks.id'), nullable=False)
    action = db.Column(db.Text, nullable=False)
    owner = db.Column(db.String(100))
    deadline = db.Column(db.Date)
    status = db.Column(db.String(20), default='pending')  # pending, in_progress, completed, cancelled
    effort = db.Column(db.String(20), default='medium')  # low, medium, high
    effectiveness = db.Column(db.String(20))  # high, medium, low, unknown
    completed_date = db.Column(db.Date)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def is_overdue(self):
        if self.status in ('completed', 'cancelled'): return False
        if not self.deadline: return False
        return datetime.utcnow().date() > self.deadline


class Decision(db.Model):
    __tablename__ = 'decisions'
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    context = db.Column(db.Text)  # Why was this decision needed
    options_considered = db.Column(db.Text)  # What options were evaluated
    decision_made = db.Column(db.Text)  # The actual decision
    rationale = db.Column(db.Text)  # Why this option was chosen
    impact = db.Column(db.Text)  # Expected impact
    decision_maker = db.Column(db.String(100))
    stakeholders_consulted = db.Column(db.Text)
    status = db.Column(db.String(20), default='proposed')  # proposed, approved, implemented, reversed, deferred
    outcome = db.Column(db.Text)  # Actual outcome (filled later)
    outcome_status = db.Column(db.String(20))  # positive, neutral, negative (post-implementation)
    category = db.Column(db.String(50), default='technical')
    urgency = db.Column(db.String(20), default='normal')  # critical, high, normal, low
    decision_date = db.Column(db.Date)
    review_date = db.Column(db.Date)
    linked_risk_id = db.Column(db.Integer, db.ForeignKey('risks.id'))
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    linked_risk = db.relationship('Risk', foreign_keys=[linked_risk_id])


class RiskHistory(db.Model):
    __tablename__ = 'risk_history'
    id = db.Column(db.Integer, primary_key=True)
    risk_id = db.Column(db.Integer, db.ForeignKey('risks.id'), nullable=False)
    field_changed = db.Column(db.String(50))
    old_value = db.Column(db.String(200))
    new_value = db.Column(db.String(200))
    changed_by = db.Column(db.String(80))
    changed_at = db.Column(db.DateTime, default=datetime.utcnow)
    note = db.Column(db.Text)


# ═══════════════════════════════════════════════════════════════════════════════
# AUTH
# ═══════════════════════════════════════════════════════════════════════════════

@login_manager.user_loader
def load_user(uid): return User.query.get(int(uid))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        u = User.query.filter_by(username=request.form['username']).first()
        if u and u.check_password(request.form['password']):
            login_user(u); return redirect(url_for('dashboard'))
        flash('Invalid credentials', 'error')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        if User.query.filter_by(username=request.form['username']).first():
            flash('Username taken', 'error'); return redirect(url_for('register'))
        u = User(username=request.form['username'], email=request.form['email'])
        u.set_password(request.form['password'])
        db.session.add(u); db.session.commit(); login_user(u)
        return redirect(url_for('dashboard'))
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout(): logout_user(); return redirect(url_for('login'))


# ═══════════════════════════════════════════════════════════════════════════════
# DASHBOARD
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/')
@login_required
def dashboard():
    projects = Project.query.all()
    all_risks = Risk.query.all()
    open_risks = [r for r in all_risks if r.status in ('open', 'mitigating')]
    critical = [r for r in open_risks if r.severity in ('critical', 'high')]
    recent_decisions = Decision.query.order_by(Decision.created_at.desc()).limit(8).all()
    overdue_mitigations = Mitigation.query.filter(Mitigation.status.in_(['pending', 'in_progress'])).all()
    overdue_mitigations = [m for m in overdue_mitigations if m.is_overdue]

    # Risk heat matrix data (5×5 grid)
    heat_matrix = [[0]*5 for _ in range(5)]
    for r in open_risks:
        heat_matrix[5 - r.impact][r.probability - 1] += 1

    # Risk by category
    cat_counts = {}
    for r in open_risks:
        cat_counts[r.category] = cat_counts.get(r.category, 0) + 1

    # Risk trend (weekly new/closed over 6 weeks)
    trend_labels = []
    trend_opened = []
    trend_closed = []
    for i in range(5, -1, -1):
        week_start = datetime.utcnow() - timedelta(weeks=i+1)
        week_end = datetime.utcnow() - timedelta(weeks=i)
        label = week_end.strftime('%b %d')
        trend_labels.append(label)
        opened = sum(1 for r in all_risks if r.created_at and week_start <= r.created_at < week_end)
        closed = sum(1 for r in all_risks if r.closed_date and week_start.date() <= r.closed_date < week_end.date())
        trend_opened.append(opened)
        trend_closed.append(closed)

    return render_template('dashboard.html', projects=projects, all_risks=all_risks,
                           open_risks=open_risks, critical=critical,
                           recent_decisions=recent_decisions, overdue_mitigations=overdue_mitigations,
                           heat_matrix=heat_matrix, cat_counts=cat_counts,
                           trend_labels=trend_labels, trend_opened=trend_opened, trend_closed=trend_closed)


# ═══════════════════════════════════════════════════════════════════════════════
# PROJECTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/project/new', methods=['GET', 'POST'])
@login_required
def new_project():
    if request.method == 'POST':
        p = Project(name=request.form['name'], code=request.form.get('code', ''),
                    description=request.form.get('description', ''), created_by=current_user.id)
        db.session.add(p); db.session.commit()
        flash('Project created!', 'success')
        return redirect(url_for('dashboard'))
    return render_template('new_project.html')


# ═══════════════════════════════════════════════════════════════════════════════
# RISKS
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/risks')
@login_required
def risk_register():
    project_id = request.args.get('project_id', type=int)
    status_filter = request.args.get('status', 'active')
    q = Risk.query
    if project_id: q = q.filter_by(project_id=project_id)
    if status_filter == 'active': q = q.filter(Risk.status.in_(['open', 'mitigating']))
    elif status_filter != 'all': q = q.filter_by(status=status_filter)
    risks = q.order_by(Risk.probability.desc() * Risk.impact.desc()).all()
    # Re-sort by risk_score descending
    risks.sort(key=lambda r: r.risk_score, reverse=True)
    projects = Project.query.all()
    return render_template('risk_register.html', risks=risks, projects=projects,
                           current_project=project_id, current_status=status_filter)


@app.route('/risk/new', methods=['GET', 'POST'])
@login_required
def new_risk():
    if request.method == 'POST':
        r = Risk(
            project_id=int(request.form['project_id']),
            title=request.form['title'], description=request.form.get('description', ''),
            category=request.form.get('category', 'technical'),
            probability=int(request.form.get('probability', 3)),
            impact=int(request.form.get('impact', 3)),
            owner=request.form.get('owner', ''),
            trigger=request.form.get('trigger', ''),
            response_strategy=request.form.get('response_strategy', 'mitigate'),
            contingency_plan=request.form.get('contingency_plan', ''),
            identified_date=_parse_date(request.form.get('identified_date')) or datetime.utcnow().date(),
            review_date=_parse_date(request.form.get('review_date')),
            created_by=current_user.id
        )
        r.priority = r.severity
        db.session.add(r); db.session.commit()
        # Log creation
        db.session.add(RiskHistory(risk_id=r.id, field_changed='created', new_value=r.title, changed_by=current_user.username))
        db.session.commit()
        flash('Risk registered!', 'success')
        return redirect(url_for('risk_detail', rid=r.id))
    projects = Project.query.all()
    return render_template('new_risk.html', projects=projects)


@app.route('/risk/<int:rid>')
@login_required
def risk_detail(rid):
    risk = Risk.query.get_or_404(rid)
    mitigations = Mitigation.query.filter_by(risk_id=rid).order_by(Mitigation.created_at).all()
    history = RiskHistory.query.filter_by(risk_id=rid).order_by(RiskHistory.changed_at.desc()).all()
    linked_decisions = Decision.query.filter_by(linked_risk_id=rid).all()
    return render_template('risk_detail.html', risk=risk, mitigations=mitigations,
                           history=history, linked_decisions=linked_decisions)


@app.route('/risk/<int:rid>/update', methods=['POST'])
@login_required
def update_risk(rid):
    r = Risk.query.get_or_404(rid)
    changes = []
    for field in ['status', 'probability', 'impact', 'owner', 'response_strategy', 'priority']:
        new_val = request.form.get(field)
        if new_val and str(getattr(r, field)) != new_val:
            changes.append((field, str(getattr(r, field)), new_val))
            if field in ('probability', 'impact'):
                setattr(r, field, int(new_val))
            else:
                setattr(r, field, new_val)
    if request.form.get('residual_probability'):
        r.residual_probability = int(request.form['residual_probability'])
    if request.form.get('residual_impact'):
        r.residual_impact = int(request.form['residual_impact'])
    if r.status == 'closed' and not r.closed_date:
        r.closed_date = datetime.utcnow().date()
    r.priority = r.severity
    note = request.form.get('update_note', '')
    for field, old, new in changes:
        db.session.add(RiskHistory(risk_id=rid, field_changed=field, old_value=old, new_value=new,
                                    changed_by=current_user.username, note=note))
    db.session.commit()
    flash('Risk updated!', 'success')
    return redirect(url_for('risk_detail', rid=rid))


# ═══════════════════════════════════════════════════════════════════════════════
# MITIGATIONS
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/risk/<int:rid>/mitigation/new', methods=['POST'])
@login_required
def new_mitigation(rid):
    m = Mitigation(
        risk_id=rid, action=request.form['action'],
        owner=request.form.get('owner', ''),
        deadline=_parse_date(request.form.get('deadline')),
        effort=request.form.get('effort', 'medium')
    )
    db.session.add(m)
    r = Risk.query.get(rid)
    if r and r.status == 'open': r.status = 'mitigating'
    db.session.add(RiskHistory(risk_id=rid, field_changed='mitigation_added', new_value=m.action[:100],
                                changed_by=current_user.username))
    db.session.commit()
    flash('Mitigation added!', 'success')
    return redirect(url_for('risk_detail', rid=rid))


@app.route('/mitigation/<int:mid>/update', methods=['POST'])
@login_required
def update_mitigation(mid):
    m = Mitigation.query.get_or_404(mid)
    m.status = request.form.get('status', m.status)
    if m.status == 'completed' and not m.completed_date:
        m.completed_date = datetime.utcnow().date()
    m.effectiveness = request.form.get('effectiveness', m.effectiveness)
    db.session.commit()
    flash('Mitigation updated!', 'success')
    return redirect(url_for('risk_detail', rid=m.risk_id))


# ═══════════════════════════════════════════════════════════════════════════════
# DECISIONS
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/decisions')
@login_required
def decision_log():
    decisions = Decision.query.order_by(Decision.created_at.desc()).all()
    projects = Project.query.all()
    return render_template('decision_log.html', decisions=decisions, projects=projects)


@app.route('/decision/new', methods=['GET', 'POST'])
@login_required
def new_decision():
    if request.method == 'POST':
        d = Decision(
            project_id=int(request.form['project_id']),
            title=request.form['title'], context=request.form.get('context', ''),
            options_considered=request.form.get('options_considered', ''),
            decision_made=request.form.get('decision_made', ''),
            rationale=request.form.get('rationale', ''),
            impact=request.form.get('impact', ''),
            decision_maker=request.form.get('decision_maker', ''),
            stakeholders_consulted=request.form.get('stakeholders_consulted', ''),
            status=request.form.get('status', 'proposed'),
            category=request.form.get('category', 'technical'),
            urgency=request.form.get('urgency', 'normal'),
            decision_date=_parse_date(request.form.get('decision_date')),
            review_date=_parse_date(request.form.get('review_date')),
            linked_risk_id=int(request.form['linked_risk_id']) if request.form.get('linked_risk_id') else None,
            created_by=current_user.id
        )
        db.session.add(d); db.session.commit()
        flash('Decision logged!', 'success')
        return redirect(url_for('decision_detail', did=d.id))
    projects = Project.query.all()
    risks = Risk.query.filter(Risk.status.in_(['open', 'mitigating'])).all()
    return render_template('new_decision.html', projects=projects, risks=risks)


@app.route('/decision/<int:did>')
@login_required
def decision_detail(did):
    d = Decision.query.get_or_404(did)
    return render_template('decision_detail.html', decision=d)


@app.route('/decision/<int:did>/outcome', methods=['POST'])
@login_required
def update_decision_outcome(did):
    d = Decision.query.get_or_404(did)
    d.outcome = request.form.get('outcome', '')
    d.outcome_status = request.form.get('outcome_status', 'neutral')
    d.status = request.form.get('status', d.status)
    db.session.commit()
    flash('Outcome recorded!', 'success')
    return redirect(url_for('decision_detail', did=did))


# ═══════════════════════════════════════════════════════════════════════════════
# ANALYTICS
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/analytics')
@login_required
def analytics():
    all_risks = Risk.query.all()
    decisions = Decision.query.all()
    mitigations = Mitigation.query.all()

    # Risk severity distribution
    sev_dist = {'critical': 0, 'high': 0, 'medium': 0, 'low': 0}
    for r in all_risks:
        if r.status != 'closed':
            sev_dist[r.severity] = sev_dist.get(r.severity, 0) + 1

    # Status distribution
    status_dist = {}
    for r in all_risks:
        status_dist[r.status] = status_dist.get(r.status, 0) + 1

    # Decision outcome tracking
    outcome_dist = {'positive': 0, 'neutral': 0, 'negative': 0, 'pending': 0}
    for d in decisions:
        if d.outcome_status:
            outcome_dist[d.outcome_status] = outcome_dist.get(d.outcome_status, 0) + 1
        else:
            outcome_dist['pending'] += 1

    # Mitigation effectiveness
    mit_eff = {'high': 0, 'medium': 0, 'low': 0, 'unknown': 0}
    for m in mitigations:
        eff = m.effectiveness or 'unknown'
        mit_eff[eff] = mit_eff.get(eff, 0) + 1

    return render_template('analytics.html', all_risks=all_risks, decisions=decisions,
                           sev_dist=sev_dist, status_dist=status_dist,
                           outcome_dist=outcome_dist, mit_eff=mit_eff)


# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _parse_date(s):
    if not s: return None
    try: return datetime.strptime(s, '%Y-%m-%d').date()
    except: return None

@app.template_filter('timeago')
def timeago(dt):
    if not dt: return 'never'
    if isinstance(dt, datetime):
        d = (datetime.utcnow() - dt).days
    else:
        d = (datetime.utcnow().date() - dt).days
    if d > 60: return dt.strftime('%b %d, %Y') if hasattr(dt, 'strftime') else str(dt)
    if d > 0: return f'{d}d ago'
    return 'today'

@app.template_filter('severity_color')
def severity_color(s):
    return {'critical': '#ef4444', 'high': '#f97316', 'medium': '#eab308', 'low': '#6b7280'}.get(s, '#6b7280')


# ═══════════════════════════════════════════════════════════════════════════════
# SEED DATA
# ═══════════════════════════════════════════════════════════════════════════════

def seed_demo_data():
    if User.query.first(): return
    u = User(username='saanvi', email='saanvi@example.com')
    u.set_password('password123'); db.session.add(u); db.session.flush()

    p = Project(name='Manzanita Health Platform', code='MHP',
                description='Enterprise telehealth application with live chat, video, EHR integration.',
                created_by=u.id)
    db.session.add(p); db.session.flush()

    # Risks — varied severity, categories, statuses
    risks_data = [
        ('HIPAA compliance gap in chat module', 'Live chat stores PHI in plain text during transmission',
         'compliance', 5, 5, 'open', 'Saanvi', 'Failed compliance audit', 'mitigate',
         'Implement E2E encryption, audit logging', None, None, 4),
        ('Third-party API rate limiting', 'EHR vendor API has 100 req/min limit that may cause timeouts',
         'technical', 3, 4, 'mitigating', 'Michael Torres', 'Response times exceed 5s', 'mitigate',
         'Implement caching layer and retry logic', 2, 2, 8),
        ('Key developer departure risk', 'Lead backend dev exploring other opportunities',
         'resource', 4, 4, 'open', 'Saanvi', 'Developer gives notice', 'mitigate',
         'Cross-train team, document architecture', None, None, 6),
        ('Video call quality on mobile networks', 'WebRTC performance degrades on 3G/slow 4G',
         'technical', 4, 3, 'mitigating', 'Dev Team', 'User complaints about video quality', 'mitigate',
         'Implement adaptive bitrate, fallback to audio', 2, 2, 10),
        ('Budget overrun on infrastructure', 'AWS costs 15% higher than estimated due to data transfer',
         'budget', 3, 3, 'open', 'Priya Patel', 'Monthly bill exceeds forecast by >10%', 'accept',
         'Negotiate reserved instances, optimize queries', None, None, 5),
        ('Scope creep from stakeholder requests', 'VP requesting additional patient portal features',
         'scope', 4, 3, 'accepted', 'Saanvi', 'New feature requests during sprint', 'accept',
         'Strict change control process', 3, 2, 12),
        ('SSL certificate expiry', 'Production SSL expires in 45 days, renewal not automated',
         'technical', 2, 5, 'closed', 'DevOps', 'Certificate expires', 'avoid',
         'Implement auto-renewal with Lets Encrypt', 1, 1, 20),
        ('Regulatory changes to telehealth rules', 'State-level telehealth regulations may change post-COVID waivers',
         'external', 2, 4, 'open', 'Amanda Wright', 'New regulation published', 'transfer',
         'Legal team monitoring; insurance coverage', None, None, 15),
        ('Database migration failure risk', 'Moving from SQLite to PostgreSQL for production',
         'technical', 3, 5, 'mitigating', 'Michael Torres', 'Data corruption during migration', 'mitigate',
         'Staged migration with rollback plan', 1, 3, 9),
        ('User adoption below target', 'Beta users may not convert to regular usage',
         'scope', 3, 4, 'open', 'James Kim', 'Week 2 retention below 40%', 'mitigate',
         'Onboarding flow optimization, user interviews', None, None, 7),
    ]

    rlist = []
    for title, desc, cat, prob, imp, status, owner, trigger, strategy, plan, res_p, res_i, days_ago in risks_data:
        r = Risk(project_id=p.id, title=title, description=desc, category=cat,
                 probability=prob, impact=imp, status=status, owner=owner, trigger=trigger,
                 response_strategy=strategy, contingency_plan=plan,
                 residual_probability=res_p, residual_impact=res_i,
                 identified_date=datetime.utcnow().date() - timedelta(days=days_ago),
                 review_date=datetime.utcnow().date() + timedelta(days=7),
                 closed_date=datetime.utcnow().date() - timedelta(days=2) if status == 'closed' else None,
                 created_by=u.id, created_at=datetime.utcnow() - timedelta(days=days_ago))
        r.priority = r.severity
        db.session.add(r); rlist.append(r)
    db.session.flush()

    # Mitigations for some risks
    mit_data = [
        (rlist[0], 'Implement AES-256 encryption for chat messages', 'Dev Sharma', 7, 'in_progress', 'high'),
        (rlist[0], 'Add comprehensive audit logging for PHI access', 'Dev Sharma', 12, 'pending', 'high'),
        (rlist[1], 'Deploy Redis caching layer for EHR responses', 'Michael Torres', -2, 'completed', 'high'),
        (rlist[1], 'Implement exponential backoff retry logic', 'Backend Team', 3, 'in_progress', 'medium'),
        (rlist[2], 'Create architecture documentation wiki', 'Saanvi', 10, 'in_progress', 'medium'),
        (rlist[2], 'Schedule knowledge transfer sessions', 'Saanvi', 5, 'pending', 'medium'),
        (rlist[3], 'Implement adaptive bitrate streaming', 'Dev Team', -5, 'completed', 'high'),
        (rlist[3], 'Add audio-only fallback mode', 'Dev Team', 5, 'in_progress', 'medium'),
        (rlist[8], 'Create data migration test suite', 'Michael Torres', -3, 'completed', 'high'),
        (rlist[8], 'Set up staging PostgreSQL with production data snapshot', 'DevOps', 4, 'in_progress', 'high'),
    ]
    for risk, action, owner, deadline_off, status, eff in mit_data:
        m = Mitigation(risk_id=risk.id, action=action, owner=owner,
                       deadline=datetime.utcnow().date() + timedelta(days=deadline_off),
                       status=status, effort='medium',
                       effectiveness=eff if status == 'completed' else None,
                       completed_date=datetime.utcnow().date() - timedelta(days=1) if status == 'completed' else None)
        db.session.add(m)

    # Decisions
    decisions_data = [
        ('Adopt modular monolith over microservices', 'Need to choose architecture pattern for backend',
         '1. Microservices\n2. Modular monolith\n3. Traditional monolith',
         'Modular monolith with clear domain boundaries',
         'Faster initial development while maintaining future decomposition path. Team size (4 devs) too small for microservices overhead.',
         'Reduced deployment complexity by 60%, single CI/CD pipeline', 'Michael Torres', 'Dr. Sarah Chen, Dev Team',
         'implemented', 'positive', 'Faster delivery, easier debugging. Will revisit at 10K users.', 'technical', 'normal', 25),
        ('Use WebRTC over proprietary video SDK', 'Video call implementation technology choice',
         '1. Twilio Video\n2. Agora\n3. Raw WebRTC with TURN servers',
         'WebRTC with self-hosted TURN servers',
         'Lower per-minute cost at scale, full control over call quality. Twilio cost would be ~$8K/month at target volume.',
         'Saved estimated $96K annually in API costs', 'Michael Torres', 'Dev Sharma, Saanvi',
         'implemented', 'neutral', 'Works well but required more dev effort than estimated. Mobile quality still needs work.', 'technical', 'high', 20),
        ('Delay beta launch by 2 weeks for security audit', 'Security team needs more time for penetration testing',
         '1. Launch on schedule, patch later\n2. Delay 2 weeks for full audit\n3. Soft launch with limited features',
         'Delay full launch by 2 weeks',
         'HIPAA compliance is non-negotiable. Launching with known security gaps creates legal liability and reputational risk.',
         'Delayed revenue by 2 weeks but ensured compliance', 'Dr. Sarah Chen', 'Robert Davis, Amanda Wright, Saanvi',
         'approved', None, None, 'schedule', 'critical', 10),
        ('Hire contract UX researcher for usability study', 'Need user research for patient dashboard redesign',
         '1. Internal team conducts research\n2. Hire contract researcher\n3. Skip research, use analytics only',
         'Hire 6-week contract researcher',
         'Internal team lacks research methodology expertise. Analytics alone miss qualitative insights. 6-week contract limits budget exposure.',
         'Budget impact: $12K for 6-week engagement', 'Saanvi', 'James Kim, Priya Patel',
         'proposed', None, None, 'resource', 'normal', 3),
        ('Switch from Stripe to Razorpay for India market', 'Payment processing for teleconsultation fees in India',
         '1. Stripe (international)\n2. Razorpay (India-focused)\n3. Both with geo-routing',
         'Razorpay for India, keep Stripe for US',
         'Razorpay has better UPI/netbanking support, lower fees (2% vs 3.5%), and faster settlement for Indian transactions.',
         'Reduced payment processing costs by 43% for India users', 'Saanvi', 'Priya Patel',
         'implemented', 'positive', 'Transaction success rate improved from 78% to 94% for Indian users.', 'technical', 'normal', 18),
    ]
    for title, ctx, opts, dec, rat, imp, maker, consulted, status, outcome_st, outcome, cat, urg, days_ago in decisions_data:
        d = Decision(project_id=p.id, title=title, context=ctx, options_considered=opts,
                     decision_made=dec, rationale=rat, impact=imp, decision_maker=maker,
                     stakeholders_consulted=consulted, status=status,
                     outcome_status=outcome_st, outcome=outcome,
                     category=cat, urgency=urg,
                     decision_date=datetime.utcnow().date() - timedelta(days=days_ago),
                     linked_risk_id=rlist[0].id if 'security' in title.lower() else None,
                     created_by=u.id, created_at=datetime.utcnow() - timedelta(days=days_ago))
        db.session.add(d)

    # Audit history entries
    for i, r in enumerate(rlist[:5]):
        db.session.add(RiskHistory(risk_id=r.id, field_changed='created', new_value=r.title,
                                    changed_by='saanvi', changed_at=r.created_at))
        if r.status == 'mitigating':
            db.session.add(RiskHistory(risk_id=r.id, field_changed='status', old_value='open', new_value='mitigating',
                                        changed_by='saanvi', changed_at=r.created_at + timedelta(days=2),
                                        note='Mitigation plan initiated'))

    db.session.commit()
    print("✅ RiskLedger demo data seeded!")


with app.app_context():
    db.create_all(); seed_demo_data()

if __name__ == '__main__':
    app.run(debug=True, port=5004)
