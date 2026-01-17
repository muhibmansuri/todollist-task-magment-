from flask import Flask, render_template, request, redirect, url_for, send_file, flash
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import datetime
import os
import csv
import io
import matplotlib
matplotlib.use('Agg')  # For server-side plotting
import matplotlib.pyplot as plt
from collections import Counter

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this' # Needed for session management

# Flask-Login Configuration
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Database path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "tasks.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# --- USER MODEL & DB INIT ---

class User(UserMixin):
    def __init__(self, id, username, password_hash, is_admin=0):
        self.id = id
        self.username = username
        self.password_hash = password_hash
        self.is_admin = is_admin

@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    if user:
        # Check if is_admin column exists in row (for safety during migration)
        is_admin = user['is_admin'] if 'is_admin' in user.keys() else 0
        return User(user['id'], user['username'], user['password_hash'], is_admin)
    return None

def init_db():
    conn = get_db_connection()
    
    # Create Users Table
    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            is_admin INTEGER DEFAULT 0
        )
    ''')

    # Migration: Add is_admin to users if missing
    try:
        conn.execute('ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0')
    except sqlite3.OperationalError:
        pass # Already exists

    # Ensure Tasks Table has user_id, status, and assigned_by
    try:
        cursor = conn.execute('SELECT * FROM tasks LIMIT 1')
        columns = [description[0] for description in cursor.description]
        
        if 'user_id' not in columns:
            print("Migrating DB: Adding user_id column...")
            conn.execute('ALTER TABLE tasks ADD COLUMN user_id INTEGER')
            
        if 'status' not in columns:
            print("Migrating DB: Adding status column...")
            conn.execute('ALTER TABLE tasks ADD COLUMN status TEXT DEFAULT "todo"')
            conn.execute('UPDATE tasks SET status = "done" WHERE done = 1')
            conn.execute('UPDATE tasks SET status = "todo" WHERE done = 0')
            
        if 'assigned_by' not in columns:
            print("Migrating DB: Adding assigned_by column...")
            conn.execute('ALTER TABLE tasks ADD COLUMN assigned_by INTEGER')
            
    except sqlite3.OperationalError:
        conn.execute('''
             CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT,
                priority TEXT,
                p_val INTEGER,
                done BOOLEAN DEFAULT 0,
                status TEXT DEFAULT "todo",
                due_date TEXT,
                created_on TEXT,
                completed_on TEXT,
                user_id INTEGER,
                assigned_by INTEGER
            )
        ''')
    
    # Create Messages Table (Inbox System)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER,
            receiver_id INTEGER,
            group_name TEXT,
            content TEXT,
            timestamp TEXT,
            is_read INTEGER DEFAULT 0,
            FOREIGN KEY(sender_id) REFERENCES users(id)
        )
    ''')

    # Migration for messages
    try:
        conn.execute('ALTER TABLE messages ADD COLUMN is_read INTEGER DEFAULT 0')
    except:
        pass

    # Create Comments Table
    conn.execute('''
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER,
            user_id INTEGER,
            username TEXT,
            content TEXT,
            timestamp TEXT,
            is_read INTEGER DEFAULT 0,
            FOREIGN KEY(task_id) REFERENCES tasks(id)
        )
    ''')

    # Migration for comments
    try:
        conn.execute('ALTER TABLE comments ADD COLUMN is_read INTEGER DEFAULT 0')
    except:
        pass

    # Create Attachments Table
    conn.execute('''
        CREATE TABLE IF NOT EXISTS attachments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER,
            user_id INTEGER,
            filename TEXT,
            filepath TEXT,
            timestamp TEXT,
            FOREIGN KEY(task_id) REFERENCES tasks(id)
        )
    ''')

    # Always ensure status is consistent for older rows or nulls
    try:
        conn.execute('UPDATE tasks SET status = "done" WHERE done = 1 AND (status IS NULL OR status = "")')
        conn.execute('UPDATE tasks SET status = "todo" WHERE done = 0 AND (status IS NULL OR status = "")')
    except:
        pass
        
    # Seed Admin User if not exists
    admin_check = conn.execute('SELECT * FROM users WHERE username = "admin"').fetchone()
    if not admin_check:
        conn.execute('INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, ?)',
                     ('admin', generate_password_hash('admin123'), 1))
    
    conn.commit()
    conn.close()

# Run DB initialization
init_db()

# Create uploads directory if not exists
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# --- AUTH ROUTES ---

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password_hash'], password):
            login_user(User(user['id'], user['username'], user['password_hash']))
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password')
            
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        hashed_pw = generate_password_hash(password)
        
        conn = get_db_connection()
        try:
            conn.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', 
                         (username, hashed_pw))
            conn.commit()
            flash('Registration successful! Please login.')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username already exists!')
        finally:
            conn.close()
            
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# --- APP ROUTES (PROTECTED) ---

@app.route('/')
@login_required
def index():
    conn = get_db_connection()
    
    if current_user.is_admin:
        # Admin Master View: Show all tasks with owner names and unread comment count
        tasks = conn.execute('''
            SELECT tasks.*, users.username as owner_name,
            (SELECT COUNT(*) FROM comments WHERE task_id = tasks.id AND user_id != ? AND is_read = 0) as unread_comments
            FROM tasks 
            JOIN users ON tasks.user_id = users.id 
            ORDER BY tasks.id DESC
        ''', (current_user.id,)).fetchall()
    else:
        # User View: Only personal tasks with unread comment count
        tasks = conn.execute('''
            SELECT tasks.*, 
            (SELECT COUNT(*) FROM comments WHERE task_id = tasks.id AND user_id != ? AND is_read = 0) as unread_comments
            FROM tasks 
            WHERE user_id = ? 
            ORDER BY p_val DESC
        ''', (current_user.id, current_user.id)).fetchall()
    
    # Check for "Office Tasks" (Assigned by someone else and not done)
    office_tasks = conn.execute('''
        SELECT * FROM tasks 
        WHERE user_id = ? 
        AND assigned_by IS NOT NULL 
        AND status != "done"
    ''', (current_user.id,)).fetchall()
    
    # Calculate unread messages count
    unread_msg_count = conn.execute('SELECT COUNT(*) FROM messages WHERE receiver_id = ? AND is_read = 0', (current_user.id,)).fetchone()[0]
    
    conn.close()
    return render_template('index.html', tasks=tasks, user=current_user, office_tasks=office_tasks, unread_msg_count=unread_msg_count)

@app.route('/kanban')
@login_required
def kanban():
    conn = get_db_connection()
    tasks = conn.execute('SELECT * FROM tasks WHERE user_id = ? ORDER BY p_val DESC', 
                         (current_user.id,)).fetchall()
    conn.close()
    return render_template('kanban.html', tasks=tasks, user=current_user)

@app.route('/assign', methods=['GET', 'POST'])
@login_required
def assign_task():
    # Only for managers/admins
    if not current_user.is_admin:
        flash("Admin access required to assign tasks!")
        return redirect(url_for('index'))
        
    if request.method == 'POST':
        target_username = request.form['username']
        name = request.form['name']
        priority = request.form['priority']
        due = request.form['due_date']
        
        conn = get_db_connection()
        try:
            target_user = conn.execute('SELECT id FROM users WHERE username = ?', (target_username,)).fetchone()
            if not target_user:
                flash(f'User "{target_username}" not found!')
                return redirect(url_for('assign_task'))
                
            p_map = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
            p_val = p_map.get(priority, 1)
            
            sql = 'INSERT INTO tasks (name, category, priority, p_val, due_date, created_on, user_id, status, assigned_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)'
            params = (name, "OFFICE WORK", priority, p_val, due, str(datetime.date.today()), target_user['id'], 'todo', current_user.id)
            
            conn.execute(sql, params)
            conn.commit()
            
            # Send Notification
            send_notification_email(target_username, "New Task Assigned", f"You have been assigned a new task: '{name}' by {current_user.username}")
                                  
            flash(f'Task assigned to {target_username} successfully!')
        finally:
            conn.close()
        return redirect(url_for('index'))
    
    # GET Request: Fetch all users for dropdown
    conn = get_db_connection()
    users = conn.execute('SELECT username FROM users').fetchall()
    conn.close()
    return render_template('assign.html', users=users)

@app.route('/api/update_status/<int:id>', methods=['POST'])
@login_required
def update_status(id):
    data = request.get_json()
    new_status = data.get('status')
    
    conn = get_db_connection()
    # Sync 'done' column for backward compatibility
    is_done = 1 if new_status == 'done' else 0
    completed_on = str(datetime.date.today()) if new_status == 'done' else None
    
    conn.execute('UPDATE tasks SET status = ?, done = ?, completed_on = ? WHERE id = ? AND user_id = ?', 
                 (new_status, is_done, completed_on, id, current_user.id))
    conn.commit()
    conn.close()
    return {'success': True}

@app.route('/add', methods=['POST'])
@login_required
def add():
    name = request.form['name']
    category = request.form['category']
    priority = request.form['priority']
    due = request.form['due_date']
    
    p_map = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    p_val = p_map.get(priority, 1)

    conn = get_db_connection()
    conn.execute('INSERT INTO tasks (name, category, priority, p_val, due_date, created_on, user_id, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                 (name, category, priority, p_val, due, str(datetime.date.today()), current_user.id, 'todo'))
    conn.commit()
    conn.close()
    # Redirect back to the page the user came from (kanban or list)
    if 'kanban' in request.referrer:
        return redirect(url_for('kanban'))
    return redirect(url_for('index'))

@app.route('/done/<int:id>')
@login_required
def done(id):
    conn = get_db_connection()
    # Ensure task belongs to user
    conn.execute('UPDATE tasks SET done = 1, status = "done", completed_on = ? WHERE id = ? AND user_id = ?', 
                 (str(datetime.date.today()), id, current_user.id))
    conn.commit()
    conn.close()
    return redirect(url_for('index'))

@app.route('/delete/<int:id>')
@login_required
def delete(id):
    conn = get_db_connection()
    # Ensure task belongs to user
    conn.execute('DELETE FROM tasks WHERE id = ? AND user_id = ?', (id, current_user.id))
    conn.commit()
    conn.close()
    return redirect(url_for('index'))

# --- AI ADVISOR ---
@app.route('/ai-advisor')
@login_required
def ai_advisor():
    conn = get_db_connection()
    pending = conn.execute('SELECT * FROM tasks WHERE done = 0 AND user_id = ?', (current_user.id,)).fetchall()
    conn.close()
    
    if not pending:
        return render_template('advisor.html', message="No pending tasks! Take a break ☕")
    
    today = datetime.datetime.now().strftime("%d-%m")
    best_task = None
    highest_score = -1
    
    for task in pending:
        score = (task['p_val'] * 10)
        if task['due_date'] == today:
            score += 50
        if task['category'] == 'Urgent':
            score += 15
        
        if score > highest_score:
            highest_score = score
            best_task = task
    
    return render_template('advisor.html', task=best_task, message=None)

# --- EXPORT TO CSV ---
@app.route('/export-csv')
@login_required
def export_csv():
    conn = get_db_connection()
    tasks = conn.execute('SELECT * FROM tasks WHERE user_id = ?', (current_user.id,)).fetchall()
    conn.close()
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', 'Task', 'Category', 'Priority', 'Status', 'Due Date', 'Created'])
    
    for task in tasks:
        writer.writerow([
            task['id'], task['name'], task['category'], 
            task['priority'], 'Done' if task['done'] else 'Pending',
            task['due_date'], task['created_on']
        ])
    
    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype='text/csv',
        as_attachment=True,
        download_name=f'tasks_export_{datetime.date.today()}.csv'
    )

# --- PRODUCTIVITY CHART ---
@app.route('/chart')
@login_required
def chart():
    conn = get_db_connection()
    tasks = conn.execute('SELECT * FROM tasks WHERE user_id = ?', (current_user.id,)).fetchall()
    conn.close()
    
    completed = sum(1 for t in tasks if t['done'])
    pending = len(tasks) - completed
    
    # Create pie chart
    plt.figure(figsize=(8, 6))
    if completed + pending > 0:
        plt.pie([completed, pending], labels=['Completed', 'Pending'], 
                colors=['#48bb78', '#f56565'], autopct='%1.1f%%', 
                shadow=True, startangle=90)
        plt.title('Task Progress Overview')
    else:
        plt.text(0.5, 0.5, 'No Data', ha='center')
        
    # Save to bytes
    img = io.BytesIO()
    plt.savefig(img, format='png', bbox_inches='tight')
    img.seek(0)
    plt.close()
    
    return send_file(img, mimetype='image/png')

# --- CATEGORY STATS ---
@app.route('/stats')
@login_required
def stats():
    conn = get_db_connection()
    tasks = conn.execute('SELECT category FROM tasks WHERE user_id = ?', (current_user.id,)).fetchall()
    conn.close()
    
    categories = Counter([t['category'] for t in tasks])
    
    return render_template('stats.html', categories=categories)

from werkzeug.utils import secure_filename

@app.route('/task/<int:id>', methods=['GET', 'POST'])
@login_required
def task_detail(id):
    conn = get_db_connection()
    
    # Mark comments as read for this task
    conn.execute('UPDATE comments SET is_read = 1 WHERE task_id = ? AND user_id != ?', (id, current_user.id))
    conn.commit()
    
    task = conn.execute('SELECT * FROM tasks WHERE id = ?', (id,)).fetchone()
    
    # PRIVACY CHECK: Only Owner, Assigner or Admin can view
    if not task:
        conn.close()
        return "Task not found", 404
        
    is_owner = task['user_id'] == current_user.id
    is_assigner = task['assigned_by'] == current_user.id
    
    if not (is_owner or is_assigner or current_user.is_admin):
        conn.close()
        flash("🔒 Access Denied: This is a private task.")
        return redirect(url_for('index'))
    
    # Handle Comment Post
    if request.method == 'POST' and 'comment' in request.form:
        content = request.form['content']
        conn.execute('INSERT INTO comments (task_id, user_id, username, content, timestamp) VALUES (?, ?, ?, ?, ?)',
                     (id, current_user.id, current_user.username, content, datetime.datetime.now().strftime("%Y-%m-%d %H:%M")))
        conn.commit()
        
        # Notify Task Owner via Email (Mock)
        if task['user_id'] != current_user.id:
            owner = conn.execute('SELECT * FROM users WHERE id = ?', (task['user_id'],)).fetchone()
            if owner:
                send_notification_email(owner['username'], f"New Comment on Task: {task['name']}", 
                                     f"{current_user.username} says: {content}")
        
        return redirect(url_for('task_detail', id=id))
        
    # Handle File Upload
    if request.method == 'POST' and 'file' in request.files:
        file = request.files['file']
        if file.filename != '':
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            conn.execute('INSERT INTO attachments (task_id, user_id, filename, filepath, timestamp) VALUES (?, ?, ?, ?, ?)',
                         (id, current_user.id, filename, filename, datetime.datetime.now().strftime("%Y-%m-%d %H:%M")))
            conn.commit()
        return redirect(url_for('task_detail', id=id))

    # Fetch Data
    comments = conn.execute('SELECT * FROM comments WHERE task_id = ? ORDER BY id DESC', (id,)).fetchall()
    files = conn.execute('SELECT * FROM attachments WHERE task_id = ? ORDER BY id DESC', (id,)).fetchall()
    conn.close()
    
    return render_template('task_detail.html', task=task, comments=comments, files=files)

@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    return send_file(os.path.join(app.config['UPLOAD_FOLDER'], filename))

# --- CALENDAR VIEW ---
@app.route('/calendar')
@login_required
def calendar_view():
    conn = get_db_connection()
    # Fetch all tasks regarding the user
    tasks = conn.execute('SELECT * FROM tasks WHERE user_id = ? OR assigned_by = ?', 
                         (current_user.id, current_user.id)).fetchall()
    conn.close()
    
    # Format for FullCalendar
    events = []
    for task in tasks:
        color = '#36b37e' if task['status'] == 'done' else ('#de350b' if task['priority'] == 'HIGH' else '#0052cc')
        events.append({
            'title': task['name'],
            'start': task['due_date'] if task['due_date'] else task['created_on'],
            'url': f"/task/{task['id']}",
            'color': color
        })
        
    return render_template('calendar.html', events=events)

# --- INBOX & CHAT SYSTEM ---
@app.route('/inbox')
@login_required
def inbox():
    conn = get_db_connection()
    # Get list of all users and count unread messages from each
    users_raw = conn.execute('SELECT * FROM users WHERE id != ?', (current_user.id,)).fetchall()
    users = []
    for u in users_raw:
        unread = conn.execute('SELECT COUNT(*) FROM messages WHERE sender_id = ? AND receiver_id = ? AND is_read = 0', (u['id'], current_user.id)).fetchone()[0]
        user_dict = dict(u)
        user_dict['unread_count'] = unread
        users.append(user_dict)
    conn.close()
    return render_template('inbox.html', users=users)

@app.route('/group-chat', methods=['GET', 'POST'])
@login_required
def group_chat():
    conn = get_db_connection()
    if request.method == 'POST':
        content = request.form['content'].strip()
        if content:
            conn.execute('INSERT INTO messages (sender_id, group_name, content, timestamp) VALUES (?, ?, ?, ?)',
                         (current_user.id, 'General', content, datetime.datetime.now().strftime("%Y-%m-%d %H:%M")))
            conn.commit()
        return redirect(url_for('group_chat'))
    
    # Fetch General group messages with sender usernames
    messages = conn.execute('''
        SELECT messages.*, users.username 
        FROM messages 
        JOIN users ON messages.sender_id = users.id
        WHERE group_name = 'General'
        ORDER BY messages.id ASC
    ''').fetchall()
    
    conn.close()
    return render_template('chat.html', group_name='General', messages=messages)

@app.route('/messages/<int:recipient_id>', methods=['GET', 'POST'])
@login_required
def chat(recipient_id):
    conn = get_db_connection()
    
    # Mark messages as read
    conn.execute('UPDATE messages SET is_read = 1 WHERE sender_id = ? AND receiver_id = ?', (recipient_id, current_user.id))
    conn.commit()
    
    recipient = conn.execute('SELECT * FROM users WHERE id = ?', (recipient_id,)).fetchone()
    
    if not recipient:
        conn.close()
        return "User not found", 404

    if request.method == 'POST':
        content = request.form['content'].strip()
        if content:
            conn.execute('INSERT INTO messages (sender_id, receiver_id, content, timestamp) VALUES (?, ?, ?, ?)',
                         (current_user.id, recipient_id, content, datetime.datetime.now().strftime("%Y-%m-%d %H:%M")))
            conn.commit()
        return redirect(url_for('chat', recipient_id=recipient_id))
    
    # Fetch private conversation
    messages = conn.execute('''
        SELECT messages.*, users.username 
        FROM messages 
        JOIN users ON messages.sender_id = users.id
        WHERE (sender_id = ? AND receiver_id = ?) 
           OR (sender_id = ? AND receiver_id = ?)
        ORDER BY messages.id ASC
    ''', (current_user.id, recipient_id, recipient_id, current_user.id)).fetchall()
    
    conn.close()
    return render_template('chat.html', recipient=recipient, messages=messages)

# --- EMAIL NOTIFICATION (MOCK) ---
def send_notification_email(to_user, subject, body):
    """
    This is a placeholder for email sending.
    To make it real, you would use smtplib here.
    """
    print("="*60)
    print(f"📧 EMAIL SIMULATION")
    print(f"To: {to_user}")
    print(f"Subject: {subject}")
    print(f"Body: {body}")
    print("="*60)

if __name__ == '__main__':
    app.run(debug=True)
