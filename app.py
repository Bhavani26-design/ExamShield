from flask import Flask, render_template, request, redirect, url_for, flash, send_file
import sqlite3, os, csv, io
from datetime import datetime

app = Flask(__name__)
app.secret_key = "examshield-local-demo-key"
DB = os.path.join(os.path.dirname(__file__), "examshield.db")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS students(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reg_no TEXT UNIQUE NOT NULL, name TEXT NOT NULL, course TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS rooms(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_no TEXT UNIQUE NOT NULL, rows INTEGER NOT NULL, cols INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS allocations(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam_date TEXT NOT NULL, session TEXT NOT NULL,
            student_id INTEGER NOT NULL, room_id INTEGER NOT NULL,
            seat_row INTEGER NOT NULL, seat_col INTEGER NOT NULL,
            FOREIGN KEY(student_id) REFERENCES students(id),
            FOREIGN KEY(room_id) REFERENCES rooms(id)
        );
        """)

def conflict_score(seats, course, r, c):
    score = 0
    for (rr, cc), other_course in seats.items():
        if other_course == course:
            distance = abs(rr-r) + abs(cc-c)
            if distance == 1: score += 10
            elif distance == 2: score += 3
    return score

def allocate(exam_date, session):
    with db() as con:
        students = con.execute("SELECT * FROM students ORDER BY course, reg_no").fetchall()
        rooms = con.execute("SELECT * FROM rooms ORDER BY room_no").fetchall()
        if not students or not rooms:
            return False, "Add students and rooms before allocation."
        capacity = sum(x["rows"] * x["cols"] for x in rooms)
        if len(students) > capacity:
            return False, f"Insufficient capacity: {len(students)} students, {capacity} seats."
        con.execute("DELETE FROM allocations WHERE exam_date=? AND session=?", (exam_date, session))
        # Interleave courses so similar-course students are not placed consecutively.
        by_course = {}
        for s in students: by_course.setdefault(s["course"], []).append(s)
        ordered = []
        while any(by_course.values()):
            for course in list(by_course):
                if by_course[course]: ordered.append(by_course[course].pop(0))
        idx = 0
        for room in rooms:
            occupied = {}
            positions = [(r,c) for r in range(1, room["rows"]+1) for c in range(1, room["cols"]+1)]
            while idx < len(ordered) and positions:
                student = ordered[idx]
                # Choose lowest-conflict available seat in this room.
                best = min(positions, key=lambda p: (conflict_score(occupied, student["course"], p[0], p[1]), p[0], p[1]))
                positions.remove(best)
                occupied[best] = student["course"]
                con.execute("""INSERT INTO allocations
                    (exam_date,session,student_id,room_id,seat_row,seat_col)
                    VALUES(?,?,?,?,?,?)""",
                    (exam_date, session, student["id"], room["id"], best[0], best[1]))
                idx += 1
        return True, f"Allocated {len(ordered)} students across {len(rooms)} room(s)."

@app.route("/")
def index():
    with db() as con:
        students = con.execute("SELECT COUNT(*) n FROM students").fetchone()["n"]
        rooms = con.execute("SELECT COUNT(*) n FROM rooms").fetchone()["n"]
        allocations = con.execute("SELECT COUNT(*) n FROM allocations").fetchone()["n"]
        recent = con.execute("""SELECT a.exam_date,a.session,r.room_no,s.reg_no,s.name,s.course,
            a.seat_row,a.seat_col FROM allocations a JOIN students s ON s.id=a.student_id
            JOIN rooms r ON r.id=a.room_id ORDER BY a.id DESC LIMIT 8""").fetchall()
    return render_template("index.html", students=students, rooms=rooms, allocations=allocations, recent=recent)

@app.route("/students", methods=["GET","POST"])
def students_page():
    with db() as con:
        if request.method == "POST":
            try:
                con.execute("INSERT INTO students(reg_no,name,course) VALUES(?,?,?)",
                    (request.form["reg_no"].strip(), request.form["name"].strip(), request.form["course"].strip()))
                flash("Student added successfully.", "success")
            except sqlite3.IntegrityError: flash("Register number already exists.", "error")
            return redirect(url_for("students_page"))
        rows = con.execute("SELECT * FROM students ORDER BY reg_no").fetchall()
    return render_template("students.html", students=rows)

@app.route("/students/delete/<int:sid>", methods=["POST"])
def delete_student(sid):
    with db() as con:
        con.execute("DELETE FROM allocations WHERE student_id=?", (sid,))
        con.execute("DELETE FROM students WHERE id=?", (sid,))
    flash("Student deleted.", "success")
    return redirect(url_for("students_page"))

@app.route("/rooms", methods=["GET","POST"])
def rooms_page():
    with db() as con:
        if request.method == "POST":
            try:
                rows, cols = int(request.form["rows"]), int(request.form["cols"])
                if rows < 1 or cols < 1: raise ValueError()
                con.execute("INSERT INTO rooms(room_no,rows,cols) VALUES(?,?,?)",
                    (request.form["room_no"].strip(), rows, cols))
                flash("Room added.", "success")
            except (sqlite3.IntegrityError, ValueError): flash("Invalid room details or room number already exists.", "error")
            return redirect(url_for("rooms_page"))
        rooms = con.execute("SELECT * FROM rooms ORDER BY room_no").fetchall()
    return render_template("rooms.html", rooms=rooms)

@app.route("/rooms/delete/<int:rid>", methods=["POST"])
def delete_room(rid):
    with db() as con:
        con.execute("DELETE FROM allocations WHERE room_id=?", (rid,))
        con.execute("DELETE FROM rooms WHERE id=?", (rid,))
    flash("Room deleted.", "success")
    return redirect(url_for("rooms_page"))

@app.route("/allocate", methods=["GET","POST"])
def allocation_page():
    if request.method == "POST":
        ok, message = allocate(request.form["exam_date"], request.form["session"])
        flash(message, "success" if ok else "error")
        return redirect(url_for("allocation_page"))
    with db() as con:
        dates = con.execute("""SELECT DISTINCT exam_date,session FROM allocations
            ORDER BY exam_date DESC""").fetchall()
    return render_template("allocate.html", schedules=dates, today=datetime.today().strftime("%Y-%m-%d"))

@app.route("/seating")
def seating():
    exam_date = request.args.get("date","")
    session = request.args.get("session","")
    with db() as con:
        rooms = con.execute("SELECT * FROM rooms ORDER BY room_no").fetchall()
        data = {}
        for room in rooms:
            data[room["id"]] = con.execute("""SELECT a.seat_row,a.seat_col,s.reg_no,s.name,s.course
                FROM allocations a JOIN students s ON s.id=a.student_id
                WHERE a.room_id=? AND a.exam_date=? AND a.session=?
                ORDER BY a.seat_row,a.seat_col""", (room["id"],exam_date,session)).fetchall()
    return render_template("seating.html", rooms=rooms, data=data, exam_date=exam_date, session=session)

@app.route("/export")
def export():
    exam_date, session = request.args.get("date",""), request.args.get("session","")
    with db() as con:
        rows = con.execute("""SELECT s.reg_no,s.name,s.course,r.room_no,a.seat_row,a.seat_col,
            a.exam_date,a.session FROM allocations a JOIN students s ON s.id=a.student_id
            JOIN rooms r ON r.id=a.room_id WHERE a.exam_date=? AND a.session=?
            ORDER BY r.room_no,a.seat_row,a.seat_col""",(exam_date,session)).fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Register No","Student Name","Course","Room","Row","Column","Exam Date","Session"])
    writer.writerows([tuple(row) for row in rows])
    mem = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    return send_file(mem, mimetype="text/csv", as_attachment=True, download_name="examshield_seating.csv")

@app.route("/demo")
def demo():
    with db() as con:
        if con.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0:
            sample = [
                ("EC101","Aarav Kumar","ECE"),("EC102","Diya S","ECE"),("CS101","Arjun R","CSE"),
                ("CS102","Meera K","CSE"),("ME101","Kavin P","MECH"),("ME102","Nila V","MECH"),
                ("IT101","Rohan M","IT"),("IT102","Ananya D","IT"),("EE101","Sanjay T","EEE"),
                ("EE102","Ishita N","EEE"),("CS103","Vikram S","CSE"),("EC103","Harini P","ECE")
            ]
            con.executemany("INSERT INTO students(reg_no,name,course) VALUES(?,?,?)", sample)
        if con.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0:
            con.executemany("INSERT INTO rooms(room_no,rows,cols) VALUES(?,?,?)",
                [("A-101",4,4),("A-102",3,4)])
    flash("Sample students and rooms loaded (only if database was empty).", "success")
    return redirect(url_for("index"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
