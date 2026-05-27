# app.py
from flask import Flask, render_template, request, redirect, session, url_for, send_file
from flask_mysqldb import MySQL
from config import Config
from datetime import date
from twilio.rest import Client
import openpyxl
import io

app = Flask(__name__)
app.config.from_object(Config)
mysql = MySQL(app)

# ── SEND WHATSAPP ──
def send_whatsapp(to_number, message):
    try:
        client = Client(app.config['TWILIO_SID'],
                        app.config['TWILIO_TOKEN'])
        client.messages.create(
            from_=app.config['TWILIO_NUMBER'],
            to=f'whatsapp:+91{to_number}',
            body=message
        )
        print(f"WhatsApp sent to {to_number}")
    except Exception as e:
        print(f"WhatsApp error: {e}")

# ── HOME ──
@app.route('/')
def home():
    return redirect(url_for('login'))

# ── REGISTER ──
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name             = request.form['name']
        email            = request.form['email']
        dept             = request.form['dept']
        phone            = request.form['phone']
        password         = request.form['password']
        confirm_password = request.form['confirm_password']

        if password != confirm_password:
            return render_template('register.html',
                                   error='Passwords do not match.')
        if len(password) < 6:
            return render_template('register.html',
                                   error='Password must be at least 6 characters.')
        if len(phone) != 10 or not phone.isdigit():
            return render_template('register.html',
                                   error='Enter a valid 10-digit phone number.')

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE email = %s", (email,))
        existing = cur.fetchone()
        if existing:
            cur.close()
            return render_template('register.html',
                                   error='Email already registered. Please login.')

        cur.execute("""
            INSERT INTO users (name, email, password_hash, role, dept, phone)
            VALUES (%s, %s, %s, 'faculty', %s, %s)
        """, (name, email, password, dept, phone))
        mysql.connection.commit()
        cur.close()
        return render_template('register.html',
                               success='Account created! You can now login.')

    return render_template('register.html')

# ── LOGIN ──
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email    = request.form['email']
        password = request.form['password']
        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cur.fetchone()
        cur.close()
        if user and user['password_hash'] == password:
            session['user_id'] = user['user_id']
            session['name']    = user['name']
            session['role']    = user['role']
            session['email']   = user['email']
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('faculty_dashboard'))
        else:
            return render_template('login.html',
                                   error='Invalid email or password.')
    return render_template('login.html')

# ── LOGOUT ──
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ── FACULTY DASHBOARD ──
@app.route('/faculty')
def faculty_dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    success = session.pop('success', None)
    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM venues WHERE is_active = 1")
    venues = cur.fetchall()
    cur.execute("""
        SELECT b.*, v.name as venue_name
        FROM bookings b
        JOIN venues v ON b.venue_id = v.venue_id
        WHERE b.user_id = %s
        ORDER BY b.created_at DESC LIMIT 10
    """, (session['user_id'],))
    bookings = cur.fetchall()
    cur.close()
    return render_template('faculty_dashboard.html',
                           venues=venues,
                           bookings=bookings,
                           today=date.today().isoformat(),
                           success=success)

# ── SUBMIT BOOKING ──
@app.route('/book', methods=['POST'])
def book():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    venue_id       = request.form['venue_id']
    event_date     = request.form['date']
    start_time     = request.form['start_time']
    end_time       = request.form['end_time']
    event_name     = request.form['event_name']
    expected_count = request.form['expected_count']
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT b.*, u.name as faculty_name
        FROM bookings b
        JOIN users u ON b.user_id = u.user_id
        WHERE b.venue_id = %s AND b.date = %s
          AND b.status != 'rejected'
          AND (b.start_time < %s AND b.end_time > %s)
    """, (venue_id, event_date, end_time, start_time))
    conflict = cur.fetchone()
    if conflict:
        cur.execute("SELECT * FROM venues WHERE is_active = 1")
        venues = cur.fetchall()
        cur.execute("""
            SELECT b.*, v.name as venue_name
            FROM bookings b
            JOIN venues v ON b.venue_id = v.venue_id
            WHERE b.user_id = %s
            ORDER BY b.created_at DESC LIMIT 10
        """, (session['user_id'],))
        bookings = cur.fetchall()
        cur.close()
        conflict_msg = (f"Slot already booked by {conflict['faculty_name']} "
                        f"({conflict['start_time']} – {conflict['end_time']}). "
                        f"Please choose a different time.")
        return render_template('faculty_dashboard.html',
                               venues=venues, bookings=bookings,
                               today=date.today().isoformat(),
                               conflict=conflict_msg)
    cur.execute("""
        INSERT INTO bookings
            (user_id, venue_id, event_name, date,
             start_time, end_time, expected_count, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending')
    """, (session['user_id'], venue_id, event_name,
          event_date, start_time, end_time, expected_count))
    mysql.connection.commit()
    cur.close()
    session['success'] = '✅ Booking submitted! Awaiting admin approval.'
    return redirect(url_for('faculty_dashboard'))

# ── ADMIN DASHBOARD ──
@app.route('/admin')
def admin_dashboard():
    if 'user_id' not in session or session['role'] != 'admin':
        return redirect(url_for('login'))
    success = session.pop('success', None)
    cur = mysql.connection.cursor()
    cur.execute("SELECT COUNT(*) as c FROM bookings")
    total = cur.fetchone()['c']
    cur.execute("SELECT COUNT(*) as c FROM bookings WHERE status='pending'")
    pending = cur.fetchone()['c']
    cur.execute("SELECT COUNT(*) as c FROM bookings WHERE status='confirmed'")
    confirmed = cur.fetchone()['c']
    cur.execute("SELECT COUNT(*) as c FROM bookings WHERE status='rejected'")
    rejected = cur.fetchone()['c']
    stats = {'total':total,'pending':pending,
             'confirmed':confirmed,'rejected':rejected}
    cur.execute("""
        SELECT b.*, u.name as faculty_name, u.dept,
               v.name as venue_name
        FROM bookings b
        JOIN users u ON b.user_id = u.user_id
        JOIN venues v ON b.venue_id = v.venue_id
        WHERE b.status = 'pending'
        ORDER BY b.date ASC, b.start_time ASC
    """)
    pending_bookings = cur.fetchall()
    cur.execute("""
        SELECT b.*, u.name as faculty_name,
               v.name as venue_name
        FROM bookings b
        JOIN users u ON b.user_id = u.user_id
        JOIN venues v ON b.venue_id = v.venue_id
        ORDER BY b.created_at DESC LIMIT 10
    """)
    all_bookings = cur.fetchall()
    cur.close()
    return render_template('admin_dashboard.html',
                           stats=stats,
                           pending_bookings=pending_bookings,
                           all_bookings=all_bookings,
                           success=success)

# ── ADMIN APPROVE ──
@app.route('/admin/approve', methods=['POST'])
def admin_approve():
    if 'user_id' not in session or session['role'] != 'admin':
        return redirect(url_for('login'))
    booking_id = request.form['booking_id']
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT b.*, u.name as faculty_name,
               u.phone, v.name as venue_name
        FROM bookings b
        JOIN users u ON b.user_id = u.user_id
        JOIN venues v ON b.venue_id = v.venue_id
        WHERE b.booking_id = %s
    """, (booking_id,))
    booking = cur.fetchone()
    cur.execute("""
        UPDATE bookings SET status = 'confirmed'
        WHERE booking_id = %s
    """, (booking_id,))
    mysql.connection.commit()
    cur.close()
    if booking and booking['phone']:
        msg = (
            f"✅ *Booking CONFIRMED* — Ref #BK{booking_id}\n\n"
            f"📍 Venue: {booking['venue_name']}\n"
            f"📅 Date: {booking['date']}\n"
            f"⏰ Time: {booking['start_time']} – {booking['end_time']}\n"
            f"🎯 Event: {booking['event_name']}\n\n"
            f"Please keep this as your booking confirmation.\n"
            f"— VenueVerse"
        )
        send_whatsapp(booking['phone'], msg)
    session['success'] = '✅ Booking approved & WhatsApp sent!'
    return redirect(url_for('admin_dashboard'))

# ── ADMIN REJECT ──
@app.route('/admin/reject', methods=['POST'])
def admin_reject():
    if 'user_id' not in session or session['role'] != 'admin':
        return redirect(url_for('login'))
    booking_id = request.form['booking_id']
    reason     = request.form['reason']
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT b.*, u.name as faculty_name,
               u.phone, v.name as venue_name
        FROM bookings b
        JOIN users u ON b.user_id = u.user_id
        JOIN venues v ON b.venue_id = v.venue_id
        WHERE b.booking_id = %s
    """, (booking_id,))
    booking = cur.fetchone()
    cur.execute("""
        UPDATE bookings SET status = 'rejected',
               reject_reason = %s
        WHERE booking_id = %s
    """, (reason, booking_id))
    mysql.connection.commit()
    cur.close()
    if booking and booking['phone']:
        msg = (
            f"❌ *Booking REJECTED* — Ref #BK{booking_id}\n\n"
            f"📍 Venue: {booking['venue_name']}\n"
            f"📅 Date: {booking['date']}\n"
            f"⏰ Time: {booking['start_time']} – {booking['end_time']}\n"
            f"🎯 Event: {booking['event_name']}\n\n"
            f"📝 Reason: {reason}\n\n"
            f"Please choose a different slot and resubmit.\n"
            f"— VenueVerse"
        )
        send_whatsapp(booking['phone'], msg)
    session['success'] = '✅ Booking rejected & WhatsApp sent.'
    return redirect(url_for('admin_dashboard'))

# ── ADMIN ALL BOOKINGS ──
@app.route('/admin/history')
def admin_history():
    if 'user_id' not in session or session['role'] != 'admin':
        return redirect(url_for('login'))
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT b.*, u.name as faculty_name,
               u.dept, v.name as venue_name
        FROM bookings b
        JOIN users u ON b.user_id = u.user_id
        JOIN venues v ON b.venue_id = v.venue_id
        ORDER BY b.created_at DESC
    """)
    all_bookings = cur.fetchall()
    cur.close()
    return render_template('admin_history.html',
                           bookings=all_bookings)

# ── CALENDAR ──
@app.route('/calendar')
def calendar():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM venues WHERE is_active = 1")
    venues = cur.fetchall()
    cur.execute("""
        SELECT b.*, u.name as faculty_name,
               v.name as venue_name
        FROM bookings b
        JOIN users u ON b.user_id = u.user_id
        JOIN venues v ON b.venue_id = v.venue_id
        ORDER BY b.date ASC
    """)
    bookings = cur.fetchall()
    cur.close()
    color_map = {
        'confirmed': '#1a6b5a',
        'pending':   '#d97706',
        'rejected':  '#991b1b'
    }
    events = []
    for b in bookings:
        events.append({
            'title':    b['event_name'],
            'start':    f"{b['date']}T{b['start_time']}",
            'end':      f"{b['date']}T{b['end_time']}",
            'color':    color_map.get(b['status'], '#6b7280'),
            'venue_id': b['venue_id'],
            'extendedProps': {
                'venue_name':     b['venue_name'],
                'faculty_name':   b['faculty_name'],
                'date':           str(b['date']),
                'start_time':     str(b['start_time']),
                'end_time':       str(b['end_time']),
                'expected_count': b['expected_count'],
                'status':         b['status'],
            }
        })
    return render_template('calendar.html',
                           venues=venues, events=events)

# ── EXCEL EXPORT ──
@app.route('/admin/export')
def export_excel():
    if 'user_id' not in session or session['role'] != 'admin':
        return redirect(url_for('login'))
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT b.booking_id, u.name as faculty_name,
               u.dept, v.name as venue_name,
               b.event_name, b.date,
               b.start_time, b.end_time,
               b.expected_count, b.status,
               b.reject_reason, b.created_at
        FROM bookings b
        JOIN users u ON b.user_id = u.user_id
        JOIN venues v ON b.venue_id = v.venue_id
        ORDER BY b.date DESC
    """)
    bookings = cur.fetchall()
    cur.close()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'VenueVerse Bookings'
    from openpyxl.styles import Font, PatternFill, Alignment
    header_font  = Font(bold=True, color='FFFFFF', size=11)
    header_fill  = PatternFill('solid', fgColor='0B0F14')
    center_align = Alignment(horizontal='center', vertical='center')
    headers = ['Booking ID','Faculty Name','Department','Venue',
               'Event Name','Date','Start Time','End Time',
               'Expected Count','Status','Reject Reason','Submitted At']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center_align
    status_colors = {
        'confirmed': 'D1FAE5',
        'pending':   'FEF3C7',
        'rejected':  'FEE2E2'
    }
    for row_num, b in enumerate(bookings, 2):
        row_data = [
            b['booking_id'], b['faculty_name'], b['dept'],
            b['venue_name'], b['event_name'], str(b['date']),
            str(b['start_time']), str(b['end_time']),
            b['expected_count'], b['status'].upper(),
            b['reject_reason'] or '—', str(b['created_at'])
        ]
        for col, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_num, column=col, value=value)
            cell.alignment = Alignment(vertical='center')
            if col == 10:
                color = status_colors.get(b['status'], 'FFFFFF')
                cell.fill = PatternFill('solid', fgColor=color)
                cell.font = Font(bold=True)
    col_widths = [12,20,16,20,28,12,12,12,16,12,24,20]
    for i, width in enumerate(col_widths, 1):
        ws.column_dimensions[
            openpyxl.utils.get_column_letter(i)].width = width
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    filename = f'VenueVerse_Bookings_{date.today()}.xlsx'
    return send_file(output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True, download_name=filename)
        # ── MY BOOKINGS ──
@app.route('/my-bookings')
def my_bookings():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT b.*, v.name as venue_name
        FROM bookings b
        JOIN venues v ON b.venue_id = v.venue_id
        WHERE b.user_id = %s
        ORDER BY b.created_at DESC
    """, (session['user_id'],))
    bookings = cur.fetchall()
    cur.close()

    return render_template('my_bookings.html', bookings=bookings)
        

if __name__ == '__main__':
    import os
port = int(os.environ.get('PORT', 5000))
app.run(debug=False, host='0.0.0.0', port=port)