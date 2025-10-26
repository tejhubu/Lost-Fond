import os
from flask import Flask, render_template, redirect, url_for, flash, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, TextAreaField, SubmitField, FileField
from wtforms.validators import DataRequired, Email, Length, EqualTo
from dotenv import load_dotenv

# --- Load environment variables ---
load_dotenv()

# --- Flask App ---
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'default_secret_key')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'static/uploads')

if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])

# --- Database ---
db = SQLAlchemy(app)

# --- Login Manager ---
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# --- Models ---
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(150), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    items = db.relationship('Item', backref='owner', lazy=True)
    messages = db.relationship('Message', backref='sender', lazy=True)

class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    image_file = db.Column(db.String(100), nullable=True)
    solved = db.Column(db.Boolean, default=False)
    highlighted = db.Column(db.Boolean, default=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    messages = db.relationship('Message', backref='item', lazy=True)

class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=False)

# --- Forms ---
class RegistrationForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=2, max=20)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    confirm_password = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Sign Up')

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')

class ItemForm(FlaskForm):
    title = StringField('Title', validators=[DataRequired()])
    description = TextAreaField('Description')
    image_file = FileField('Upload Image')
    submit = SubmitField('Post Item')

class MessageForm(FlaskForm):
    content = TextAreaField('Message', validators=[DataRequired()])
    submit = SubmitField('Send')

# --- Login Manager User Loader ---
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- Create DB and Admin at startup ---
with app.app_context():
    db.create_all()
    admin_email = os.getenv('ADMIN_EMAIL', 'admin@example.com')
    admin_password = os.getenv('ADMIN_PASSWORD', 'admin123')
    admin_username = 'Admin'

    # Check if admin already exists (by email or username)
    admin = User.query.filter((User.email==admin_email) | (User.username==admin_username)).first()
    if not admin:
        hashed_password = generate_password_hash(admin_password)
        admin_user = User(username=admin_username, email=admin_email, password=hashed_password, is_admin=True)
        db.session.add(admin_user)
        db.session.commit()
        print(f"Admin created: {admin_email}")
    else:
        print(f"Admin already exists: {admin_email}")

# --- Routes ---
@app.route('/')
@login_required
def index():
    if current_user.is_admin:
        # Admin sees all items
        items = Item.query.order_by(Item.highlighted.desc(), Item.solved, Item.id.desc()).all()
        return render_template('admin_dashboard.html', items=items)
    else:
        # Users see all items, but maybe solved items are transparent
        items = Item.query.order_by(Item.highlighted.desc(), Item.solved, Item.id.desc()).all()
        return render_template('user_dashboard.html', items=items)


@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegistrationForm()
    if form.validate_on_submit():
        # Check for duplicate username or email
        existing_user = User.query.filter(
            (User.username == form.username.data) | (User.email == form.email.data)
        ).first()
        if existing_user:
            flash('Username or Email already exists. Please choose another.', 'danger')
            return redirect(url_for('register'))

        hashed_password = generate_password_hash(form.password.data)
        user = User(username=form.username.data, email=form.email.data, password=hashed_password)
        db.session.add(user)
        db.session.commit()
        flash('Account created! You can now log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and check_password_hash(user.password, form.password.data):
            login_user(user)
            return redirect(url_for('index'))
        flash('Login Failed. Check email and password.', 'danger')
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# --- Upload Item ---
@app.route('/upload_item', methods=['GET', 'POST'])
@login_required
def upload_item():
    form = ItemForm()
    if form.validate_on_submit():
        filename = None
        if form.image_file.data:
            file = form.image_file.data
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        item = Item(title=form.title.data, description=form.description.data, image_file=filename, owner=current_user)
        db.session.add(item)
        db.session.commit()
        flash('Item posted!', 'success')
        return redirect(url_for('index'))
    return render_template('upload_item.html', form=form)

# --- Admin/User Item Actions ---
@app.route('/highlight_item/<int:item_id>')
@login_required
def highlight_item(item_id):
    item = Item.query.get_or_404(item_id)
    if not current_user.is_admin:
        flash('Access Denied', 'danger')
        return redirect(url_for('index'))
    item.highlighted = not item.highlighted
    db.session.commit()
    flash('Item highlight updated!', 'success')
    return redirect(url_for('index'))

@app.route('/delete_item/<int:item_id>')
@login_required
def delete_item(item_id):
    item = Item.query.get_or_404(item_id)
    if not current_user.is_admin:
        flash('Access Denied', 'danger')
        return redirect(url_for('index'))
    db.session.delete(item)
    db.session.commit()
    flash('Item deleted!', 'success')
    return redirect(url_for('index'))

@app.route('/solve_item/<int:item_id>')
@login_required
def solve_item(item_id):
    item = Item.query.get_or_404(item_id)
    if current_user.is_admin or item.owner.id == current_user.id:
        item.solved = True
        db.session.commit()
        flash('Marked as solved!', 'success')
    else:
        flash('Access Denied', 'danger')
    return redirect(url_for('index'))

# --- Item Detail & Messages ---
@app.route('/item/<int:item_id>', methods=['GET', 'POST'])
@login_required
def item_detail(item_id):
    item = Item.query.get_or_404(item_id)
    form = MessageForm()
    if form.validate_on_submit():
        msg = Message(content=form.content.data, sender=current_user, item=item)
        db.session.add(msg)
        db.session.commit()
        return redirect(url_for('item_detail', item_id=item_id))
    return render_template('item_detail.html', item=item, form=form)

# --- Run App ---
if __name__ == '__main__':
    app.run(debug=True)
