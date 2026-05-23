from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
import sqlite3
import os
import re
from datetime import datetime
import hashlib

app = Flask(__name__)
app.secret_key = 'your_secret_key_here_change_in_production'

# Database setup
DATABASE = 'student_tracking.db'

def get_db_connection():
    """Create database connection"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize database with tables"""
    conn = get_db_connection()

    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT DEFAULT 'admin',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")

    conn.execute("""CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        phone TEXT,
        date_of_birth DATE,
        address TEXT,
        enrollment_date DATE DEFAULT CURRENT_DATE,
        status TEXT DEFAULT 'active',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")

    conn.execute("""CREATE TABLE IF NOT EXISTS subjects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subject_code TEXT UNIQUE NOT NULL,
        subject_name TEXT NOT NULL,
        description TEXT,
        credits INTEGER DEFAULT 3,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")

    conn.execute("""CREATE TABLE IF NOT EXISTS grades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER,
        subject_id INTEGER,
        max_marks INTEGER NOT NULL,
        obtained_marks INTEGER NOT NULL,
        grade_date DATE DEFAULT CURRENT_DATE,
        semester TEXT,
        academic_year TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (student_id) REFERENCES students (id),
        FOREIGN KEY (subject_id) REFERENCES subjects (id)
    )""")

    admin_password = hashlib.md5('admin123'.encode()).hexdigest()
    conn.execute("""INSERT OR IGNORE INTO users (username, password, role)
                    VALUES ('admin', ?, 'admin')""", (admin_password,))

    default_subjects = [
        ('22MCA0101', 'MFCS', 'Mathematical foundation of computer science', 4),
        ('22MCA0102', 'Software engineering', 'SE', 4),
        ('22MCA0103', 'Web programming', 'Building websites', 4),
        ('22MCA0104', 'C and Data structure', 'DSA with C', 4),
        ('22MCA0105', 'DBMS', 'Database Management System', 4)
    ]

    for subject in default_subjects:
        conn.execute("""INSERT OR IGNORE INTO subjects (subject_code, subject_name, description, credits)
                        VALUES (?, ?, ?, ?)""", subject)

    conn.commit()
    conn.close()

# Authentication decorator
def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = hashlib.md5(request.form['password'].encode()).hexdigest()

        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ? AND password = ?',
                           (username, password)).fetchone()
        conn.close()

        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            flash('Login successful!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password!', 'error')

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out!', 'info')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db_connection()
    total_students = conn.execute('SELECT COUNT(*) as count FROM students').fetchone()['count']
    total_subjects = conn.execute('SELECT COUNT(*) as count FROM subjects').fetchone()['count']
    total_grades   = conn.execute('SELECT COUNT(*) as count FROM grades').fetchone()['count']

    avg_performance = conn.execute("""
        SELECT AVG(obtained_marks * 100.0 / max_marks) as avg_percentage
        FROM grades
    """).fetchone()

    average_percentage = round(avg_performance['avg_percentage'], 1) if avg_performance['avg_percentage'] else 0
    conn.close()

    return render_template('dashboard.html',
                          total_students=total_students,
                          total_subjects=total_subjects,
                          total_grades=total_grades,
                          average_percentage=average_percentage)

@app.route('/search_student_result', methods=['POST'])
@login_required
def search_student_result():
    student_id = request.form.get('student_id', '').strip()

    if not student_id:
        return jsonify({'error': 'Please enter a student ID'})

    conn = get_db_connection()
    student = conn.execute("""
        SELECT * FROM students WHERE student_id = ? AND status = 'active'
    """, (student_id,)).fetchone()

    if not student:
        conn.close()
        return jsonify({'error': 'Student not found'})

    grades = conn.execute("""
        SELECT g.*, sub.subject_name, sub.subject_code,
               (g.obtained_marks * 100.0 / g.max_marks) as percentage
        FROM grades g
        JOIN subjects sub ON g.subject_id = sub.id
        WHERE g.student_id = ?
        ORDER BY sub.subject_name
    """, (student['id'],)).fetchall()
    conn.close()

    if not grades:
        return jsonify({
            'student_id': student['student_id'],
            'name': student['name'],
            'subjects': [],
            'overall_percentage': 0,
            'message': 'No grades found for this student'
        })

    subjects_data = []
    total_percentage = 0

    for grade in grades:
        subjects_data.append({
            'subject_name': grade['subject_name'],
            'subject_code': grade['subject_code'],
            'obtained_marks': grade['obtained_marks'],
            'max_marks': grade['max_marks'],
            'percentage': round(grade['percentage'], 1)
        })
        total_percentage += grade['percentage']

    overall_percentage = round(total_percentage / len(grades), 1) if grades else 0

    return jsonify({
        'student_id': student['student_id'],
        'name': student['name'],
        'subjects': subjects_data,
        'overall_percentage': overall_percentage
    })

@app.route('/students')
@login_required
def students():
    conn = get_db_connection()
    students_list = conn.execute('SELECT * FROM students ORDER BY name').fetchall()
    conn.close()
    return render_template('students.html', students=students_list)

@app.route('/add_student', methods=['GET', 'POST'])
@login_required
def add_student():
    if request.method == 'POST':
        try:
            conn = get_db_connection()
            conn.execute("""
                INSERT INTO students (student_id, name, email, phone, date_of_birth, address)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                request.form['student_id'],
                request.form['name'],
                request.form['email'],
                request.form['phone'],
                request.form['date_of_birth'],
                request.form['address']
            ))
            conn.commit()
            conn.close()
            flash('Student added successfully!', 'success')
            return redirect(url_for('students'))
        except sqlite3.IntegrityError:
            flash('Student ID or Email already exists!', 'error')

    return render_template('add_student.html')

@app.route('/edit_student/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_student(id):
    conn = get_db_connection()

    if request.method == 'POST':
        try:
            conn.execute("""
                UPDATE students
                SET name=?, email=?, phone=?, date_of_birth=?, address=?, status=?
                WHERE id=?
            """, (
                request.form['name'],
                request.form['email'],
                request.form['phone'],
                request.form['date_of_birth'],
                request.form['address'],
                request.form['status'],
                id
            ))
            conn.commit()
            flash('Student updated successfully!', 'success')
            return redirect(url_for('students'))
        except sqlite3.IntegrityError:
            flash('Email already exists!', 'error')

    student = conn.execute('SELECT * FROM students WHERE id = ?', (id,)).fetchone()
    conn.close()

    if not student:
        flash('Student not found!', 'error')
        return redirect(url_for('students'))

    return render_template('edit_student.html', student=student)

@app.route('/delete_student/<int:id>')
@login_required
def delete_student(id):
    conn = get_db_connection()
    conn.execute('DELETE FROM students WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    flash('Student deleted successfully!', 'success')
    return redirect(url_for('students'))

@app.route('/subjects')
@login_required
def subjects():
    conn = get_db_connection()
    subjects_list = conn.execute('SELECT * FROM subjects ORDER BY subject_name').fetchall()
    conn.close()
    return render_template('subjects.html', subjects=subjects_list)

@app.route('/add_subject', methods=['GET', 'POST'])
@login_required
def add_subject():
    if request.method == 'POST':
        try:
            conn = get_db_connection()
            conn.execute("""
                INSERT INTO subjects (subject_code, subject_name, description, credits)
                VALUES (?, ?, ?, ?)
            """, (
                request.form['subject_code'],
                request.form['subject_name'],
                request.form['description'],
                request.form['credits']
            ))
            conn.commit()
            conn.close()
            flash('Subject added successfully!', 'success')
            return redirect(url_for('subjects'))
        except sqlite3.IntegrityError:
            flash('Subject code already exists!', 'error')

    return render_template('add_subject.html')

@app.route('/grades')
@login_required
def grades():
    conn = get_db_connection()
    grades_list = conn.execute("""
        SELECT g.*, s.name as student_name, s.student_id, sub.subject_name
        FROM grades g
        JOIN students s ON g.student_id = s.id
        JOIN subjects sub ON g.subject_id = sub.id
        ORDER BY g.grade_date DESC
    """).fetchall()
    conn.close()
    return render_template('grades.html', grades=grades_list)

@app.route('/add_grade', methods=['GET', 'POST'])
@login_required
def add_grade():
    conn = get_db_connection()

    if request.method == 'POST':
        conn.execute("""
            INSERT INTO grades (student_id, subject_id, max_marks, obtained_marks, semester, academic_year)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            request.form['student_id'],
            request.form['subject_id'],
            request.form['max_marks'],
            request.form['obtained_marks'],
            request.form['semester'],
            request.form['academic_year']
        ))
        conn.commit()
        flash('Grade added successfully!', 'success')
        return redirect(url_for('grades'))

    students_list = conn.execute('SELECT id, name, student_id FROM students ORDER BY name').fetchall()
    subjects_list = conn.execute('SELECT id, subject_name, subject_code FROM subjects ORDER BY subject_name').fetchall()
    conn.close()

    return render_template('add_grade.html', students=students_list, subjects=subjects_list)

# ── AI Advisor ────────────────────────────────────────────────────────────────

def _grade_label(pct):
    if pct >= 90: return "A+"
    if pct >= 80: return "A"
    if pct >= 70: return "B"
    if pct >= 60: return "C"
    if pct >= 50: return "D"
    return "F"

def _risk_level(pct):
    if pct >= 75: return "low"
    if pct >= 55: return "medium"
    return "high"

def _build_student_context(roll_no):
    """Fetch student data from DB and return a rich context dict (or None)."""
    conn = get_db_connection()
    student = conn.execute(
        "SELECT * FROM students WHERE student_id=? AND status='active'", (roll_no,)
    ).fetchone()
    if not student:
        conn.close()
        return None

    grades = conn.execute("""
        SELECT g.obtained_marks, g.max_marks,
               sub.subject_name, sub.subject_code,
               (g.obtained_marks*100.0/g.max_marks) AS pct
        FROM grades g
        JOIN subjects sub ON g.subject_id=sub.id
        WHERE g.student_id=?
        ORDER BY pct ASC
    """, (student["id"],)).fetchall()
    conn.close()

    subjects = [dict(r) for r in grades]
    overall = round(sum(s["pct"] for s in subjects) / len(subjects), 1) if subjects else 0
    best    = max(subjects, key=lambda s: s["pct"]) if subjects else None
    worst   = min(subjects, key=lambda s: s["pct"]) if subjects else None
    failing = [s for s in subjects if s["pct"] < 50]

    return {
        "name":     student["name"],
        "roll":     student["student_id"],
        "subjects": subjects,
        "overall":  overall,
        "best":     best,
        "worst":    worst,
        "failing":  failing,
        "risk":     _risk_level(overall),
        "grade":    _grade_label(overall),
    }

def _generate_ai_reply(user_msg, ctx, history):
    """Rule-based NLP engine — no API key needed."""
    msg = user_msg.lower().strip()

    # ── No student loaded ─────────────────────────────────────────────────
    if ctx is None:
        roll_match = re.search(r'\b([a-z0-9]{4,15})\b', user_msg, re.I)
        if roll_match:
            return (
                "I couldn't find a student with roll number **{}** "
                "in the database. Please double-check the roll number, or make sure the "
                "student has been added to the system first.".format(roll_match.group(1).upper())
            )
        return (
            "Hi! I'm your **AI Academic Advisor**\n\n"
            "I can analyse any student's performance in detail. "
            "Just tell me the **roll number** of the student — for example:\n"
            "> *\"Analyse student MCA001\"* or *\"Show results for 22MCA001\"*"
        )

    name    = ctx["name"]
    overall = ctx["overall"]
    best    = ctx["best"]
    worst   = ctx["worst"]
    failing = ctx["failing"]
    risk    = ctx["risk"]
    grade   = ctx["grade"]

    # ── Greeting ──────────────────────────────────────────────────────────
    if re.search(r'\b(hi|hello|hey|good morning|good afternoon)\b', msg):
        return (
            "Hello! I currently have **{}'s** profile loaded.\n\n"
            "Overall performance: **{}%** (Grade **{}**)\n\n"
            "You can ask me about:\n"
            "- Overall performance summary\n"
            "- Weak / strong subjects\n"
            "- Improvement suggestions\n"
            "- Risk assessment\n"
            "- Subject-wise breakdown\n"
            "- Class comparison"
        ).format(name, overall, grade)

    # ── Overall / Summary ─────────────────────────────────────────────────
    if re.search(r'\b(overall|summary|performance|result|how is|how did|general)\b', msg):
        risk_msg = {
            "low":    "Low Risk — performing well overall.",
            "medium": "Medium Risk — needs attention in some areas.",
            "high":   "High Risk — immediate academic intervention recommended.",
        }[risk]
        subj_lines = "\n".join(
            "  - {}: {}% ({})".format(s["subject_name"], round(s["pct"], 1), _grade_label(s["pct"]))
            for s in ctx["subjects"]
        )
        return (
            "### Performance Summary — {}\n\n"
            "**Overall Score:** {}%   |   **Grade:** {}\n\n"
            "**Risk Status:** {}\n\n"
            "**Subject-wise Scores:**\n{}"
        ).format(name, overall, grade, risk_msg, subj_lines if subj_lines else "No grades recorded yet.")

    # ── Weak / worst subject ──────────────────────────────────────────────
    if re.search(r'\b(weak|worst|low|poor|fail|struggle|difficult|below)\b', msg):
        if not worst:
            return "No grade data found for **{}** yet.".format(name)
        tips = {
            "MFCS":                 "Practice daily — solve 5 logic/discrete math problems every day and revise proofs.",
            "Software engineering": "Read case studies, revise SDLC phases, and practice UML diagrams regularly.",
            "Web programming":      "Build small projects — hands-on coding is the fastest way to improve here.",
            "C and Data structure": "Implement data structures from scratch — arrays, linked lists, trees, graphs.",
            "DBMS":                 "Practice SQL queries daily on platforms like HackerRank or LeetCode (SQL section).",
        }.get(worst["subject_name"], "Revisit fundamentals, seek peer help, and practice past question papers.")

        result = (
            "### Weakest Area — {}\n\n"
            "**{}** ({}) is the most challenging subject with only **{}%** ({}).\n\n"
            "**Targeted Tip:** {}"
        ).format(name, worst["subject_name"], worst["subject_code"], round(worst["pct"], 1), _grade_label(worst["pct"]), tips)

        if failing:
            result += "\n\n**Warning:** {} subject(s) are below 50% and need urgent attention.".format(len(failing))
        return result

    # ── Strength / best subject ───────────────────────────────────────────
    if re.search(r'\b(strength|strong|best|top|highest|excel|good at|great)\b', msg):
        if not best:
            return "No grade data found for **{}** yet.".format(name)
        return (
            "### Strongest Subject — {}\n\n"
            "**{}** ({}) is where {} shines with **{}%** (Grade **{}**)!\n\n"
            "Encourage {} to help peers in this subject — teaching others deepens mastery.\n\n"
            "**Overall Grade:** {} ({}%)"
        ).format(name, best["subject_name"], best["subject_code"], name,
                 round(best["pct"], 1), _grade_label(best["pct"]), name, grade, overall)

    # ── Suggestions / improve ─────────────────────────────────────────────
    if re.search(r'\b(suggest|improve|tip|advice|recommend|what should|how to|increase|help|plan)\b', msg):
        items = []
        if risk == "high":
            items.append("**Immediate Action:** Meet with the course coordinator this week.")
        if failing:
            names = ", ".join(s["subject_name"] for s in failing)
            items.append("**Priority Focus:** {} — below passing mark (50%).".format(names))
        if worst:
            items.append("**Study Tip:** Dedicate 2 extra hours/week to **{}**.".format(worst["subject_name"]))
        items.append("**Routine:** Create a weekly study schedule and stick to it.")
        items.append("**Peer Learning:** Form a study group with top-performing classmates.")
        items.append("**Practice:** Solve at least 3 previous-year question papers per subject.")
        if best:
            items.append("**Leverage Strength:** Use confidence from **{}** to stay motivated.".format(best["subject_name"]))

        return (
            "### AI Improvement Plan — {}\n\n"
            "Based on current academic profile (Overall: **{}%**, Grade: **{}**):\n\n"
            "{}"
        ).format(name, overall, grade, "\n".join("- " + i for i in items))

    # ── Risk ──────────────────────────────────────────────────────────────
    if re.search(r'\b(risk|at.risk|danger|critical|concern|alert|warn)\b', msg):
        detail = {
            "low":    "{} is performing well and is not at academic risk. Keep maintaining this level!".format(name),
            "medium": "{} has a moderate risk profile. With {} subject(s) needing attention, early intervention can prevent further decline.".format(name, len(failing)),
            "high":   "{} is at HIGH academic risk with an overall of just {}%. {} subject(s) are below passing. Immediate faculty counselling is advised.".format(name, overall, len(failing)),
        }[risk]
        return "### Risk Assessment — {}\n\n**Risk Level: {}**\n\n{}".format(name, risk.upper(), detail)

    # ── Subject breakdown ─────────────────────────────────────────────────
    if re.search(r'\b(subject|breakdown|each|all subject|list|detail|marks|score)\b', msg):
        if not ctx["subjects"]:
            return "No subject grades recorded for **{}** yet.".format(name)
        rows = "\n".join(
            "| {} | {} | {}/{} | {}% | {} |".format(
                s["subject_code"], s["subject_name"],
                s["obtained_marks"], s["max_marks"],
                round(s["pct"], 1), _grade_label(s["pct"])
            )
            for s in ctx["subjects"]
        )
        return (
            "### Subject-wise Breakdown — {}\n\n"
            "| Code | Subject | Marks | % | Grade |\n"
            "|------|---------|-------|---|-------|\n"
            "{}\n\n"
            "**Overall Average:** {}% (Grade **{}**)"
        ).format(name, rows, overall, grade)

    # ── Class comparison ──────────────────────────────────────────────────
    if re.search(r'\b(compare|rank|class|batch|average|peers|others|position)\b', msg):
        conn = get_db_connection()
        row = conn.execute("SELECT AVG(obtained_marks*100.0/max_marks) AS avg FROM grades").fetchone()
        conn.close()
        class_avg = round(row["avg"] or 0, 1)
        diff = round(overall - class_avg, 1)
        direction = "{}% above the class average".format(abs(diff)) if diff >= 0 else "{}% below the class average".format(abs(diff))
        return (
            "### Class Comparison — {}\n\n"
            "| | Score |\n|---|---|\n"
            "| {}'s Average | **{}%** |\n"
            "| Class Average | **{}%** |\n\n"
            "{} is {} — {}."
        ).format(name, name, overall, class_avg, name, direction,
                 "Keep it up!" if diff >= 0 else "Focus on targeted improvement to close the gap.")

    # ── Attendance ────────────────────────────────────────────────────────
    if re.search(r'\b(attendance|present|absent|class attend)\b', msg):
        return (
            "Attendance data is not tracked in the current database for **{}**. "
            "However, students who attend 90%+ of classes score on average 15% higher. "
            "Would you like improvement suggestions based on current grades instead?"
        ).format(name)

    # ── Thank you ─────────────────────────────────────────────────────────
    if re.search(r'\b(thank|thanks|great|perfect|awesome|helpful)\b', msg):
        return "You're welcome! I'm here anytime you need academic insights for **{}** or any other student. Just type a new roll number to switch profiles!".format(name)

    # ── Default fallback ──────────────────────────────────────────────────
    return (
        "I have **{}'s** profile loaded (Overall: **{}%**, Grade: **{}**).\n\n"
        "You can ask me:\n"
        "- *\"What are the weak subjects?\"*\n"
        "- *\"Give improvement suggestions\"*\n"
        "- *\"Show subject-wise breakdown\"*\n"
        "- *\"What is the risk level?\"*\n"
        "- *\"How does this student compare to the class?\"*"
    ).format(name, overall, grade)


@app.route('/ai_advisor')
@login_required
def ai_chat_page():
    return render_template('ai_advisor.html')


@app.route('/ai_chat', methods=['POST'])
@login_required
def ai_chat():
    data     = request.get_json(force=True)
    user_msg = (data.get('message') or '').strip()
    roll_no  = (data.get('roll_no') or '').strip()
    history  = data.get('history', [])

    if not user_msg:
        return jsonify({'reply': 'Please type a message.', 'roll_no': roll_no})

    # Auto-detect roll number from the message
    if not roll_no:
        roll_match = re.search(r'\b([A-Za-z0-9]{4,15})\b', user_msg)
        if roll_match:
            candidate = roll_match.group(1).upper()
            conn = get_db_connection()
            found = conn.execute(
                "SELECT student_id FROM students WHERE student_id=?", (candidate,)
            ).fetchone()
            conn.close()
            if found:
                roll_no = candidate

    ctx   = _build_student_context(roll_no) if roll_no else None
    reply = _generate_ai_reply(user_msg, ctx, history)

    return jsonify({
        'reply':        reply,
        'roll_no':      roll_no,
        'student_name': ctx['name'] if ctx else None
    })


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
