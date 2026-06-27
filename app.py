from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, Response
import mysql.connector
import hashlib
import re
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import secrets
import random
from datetime import date, timedelta
from decimal import Decimal
import io
import os

# ── PDF ШРИФТЫ ДЛЯ КИРИЛЛИЦЫ ────────────────────────────────────
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# Регистрируем шрифт с поддержкой кириллицы
FONT_NAME = 'Helvetica'  # запасной вариант

# Вариант 1: системный Arial (Windows)
if os.name == 'nt':  # Windows
    arial_path = 'C:/Windows/Fonts/arial.ttf'
    if os.path.exists(arial_path):
        try:
            pdfmetrics.registerFont(TTFont('Arial', arial_path))
            FONT_NAME = 'Arial'
        except:
            pass

# Вариант 2: если скачаешь DejaVuSans.ttf и положишь в папку проекта
if FONT_NAME == 'Helvetica':
    dejavu_path = os.path.join(os.path.dirname(__file__), 'DejaVuSans.ttf')
    if os.path.exists(dejavu_path):
        try:
            pdfmetrics.registerFont(TTFont('DejaVuSans', dejavu_path))
            FONT_NAME = 'DejaVuSans'
        except:
            pass

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

# ── Фильтры Jinja2 ────────────────────────────────────────────────────────────
ROLE_RU = {
    'admin': 'Администратор',
    'moderator': 'Модератор',
    'ibe': 'ИБ-специалист',
    'polzovatel': 'Клиент',
    'user': 'Клиент',
}
ACCOUNT_TYPE_RU = {
    'current': 'Текущий',
    'savings': 'Сберегательный',
    'credit': 'Кредитный',
    'deposit': 'Депозитный',
}
LOAN_STATUS_RU = {
    'active': 'Активен',
    'closed': 'Закрыт',
    'pending': 'На рассмотрении',
    'approved': 'Одобрен',
    'rejected': 'Отклонён',
}
EMPLOYMENT_RU = {
    'employed': 'Трудовой договор',
    'self_employed': 'Самозанятый',
    'business': 'ИП / ООО',
    'pension': 'Пенсионер',
    'other': 'Иное',
}
FIELD_NAME_RU = {
    'full_name': 'ФИО',
    'phone': 'Телефон',
    'email': 'Email',
}
LOG_ACTION_RU = {
    'transfer': 'Перевод',
    'activate': 'Активация',
    'deactivate': 'Деактивация',
    'admin_deposit': 'Пополнение (admin)',
    'loan_approve': 'Одобрение кредита',
    'loan_reject': 'Отклонение кредита',
    'profile_approve': 'Изменение данных',
    'profile_reject': 'Отклонение данных',
    'role_change': 'Смена роли',
    'login': 'Вход',
    'failed_login': 'Неудачный вход',
}

@app.template_filter('role_ru')
def role_ru(v): return ROLE_RU.get(str(v), str(v))
@app.template_filter('account_type_ru')
def account_type_ru(v): return ACCOUNT_TYPE_RU.get(str(v).lower(), str(v))
@app.template_filter('loan_status_ru')
def loan_status_ru(v): return LOAN_STATUS_RU.get(str(v), str(v))
@app.template_filter('employment_ru')
def employment_ru(v): return EMPLOYMENT_RU.get(str(v), str(v))
@app.template_filter('field_name_ru')
def field_name_ru(v): return FIELD_NAME_RU.get(str(v), str(v))
@app.template_filter('log_action_ru')
def log_action_ru(v): return LOG_ACTION_RU.get(str(v), str(v))

DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '',
    'database': 'bank_data',
    'charset': 'utf8mb4'
}

SENDER_EMAIL = "riaaabova@gmail.com"
SENDER_PASSWORD = "cuwq rhaf stto ujho"

def get_db():
    return mysql.connector.connect(**DB_CONFIG)

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def validate_phone(phone):
    digits = re.sub(r'\D', '', phone)
    return len(digits) == 11 and (digits.startswith('7') or digits.startswith('8'))

def format_phone(phone):
    digits = re.sub(r'\D', '', phone)
    if digits.startswith('8'):
        digits = '7' + digits[1:]
    return '+' + digits

def validate_password(password):
    if len(password) < 8:
        return False, "Минимум 8 символов"
    if not re.search(r'[A-Z]', password):
        return False, "Нужна заглавная буква"
    if not re.search(r'[a-z]', password):
        return False, "Нужна строчная буква"
    if not re.search(r'\d', password):
        return False, "Нужна цифра"
    if not re.search(r'[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]', password):
        return False, "Нужен спецсимвол"
    return True, "OK"

def generate_otp():
    return "".join([str(random.randint(0, 9)) for _ in range(6)])

def send_email(to_email, subject, body_html, pdf_data=None, pdf_filename=None):
    try:
        if pdf_data:
            from email.mime.base import MIMEBase
            from email import encoders
            msg = MIMEMultipart('mixed')
            msg['Subject'] = subject
            msg['From'] = SENDER_EMAIL
            msg['To'] = to_email
            alt = MIMEMultipart('alternative')
            alt.attach(MIMEText(body_html, 'html', 'utf-8'))
            msg.attach(alt)
            part = MIMEBase('application', 'pdf')
            part.set_payload(pdf_data)
            encoders.encode_base64(part)
            part.add_header('Content-Disposition', f'attachment; filename="{pdf_filename}"')
            msg.attach(part)
        else:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = SENDER_EMAIL
            msg['To'] = to_email
            msg.attach(MIMEText(body_html, 'html', 'utf-8'))
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            server.sendmail(SENDER_EMAIL, to_email, msg.as_string())
        return True
    except Exception as e:
        print(f"[EMAIL ERROR] {e}")
        return False

# ─── PDF ГЕНЕРАЦИЯ С ПОДДЕРЖКОЙ КИРИЛЛИЦЫ ──────────────────────
def generate_receipt_pdf(tx_id, amount, direction, from_num, to_num, description, balance_after, full_name):
    """Generate PDF receipt with Cyrillic support."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        from reportlab.lib.units import cm
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        w, h = A4
        
        # Заголовок
        c.setFont(FONT_NAME, 18)
        c.drawString(2*cm, h-2.5*cm, "ПРОСТО БАНК")
        c.setFont(FONT_NAME, 10)
        c.drawString(2*cm, h-3.2*cm, "УЧЕБНАЯ ВЕРСИЯ")
        c.line(2*cm, h-3.6*cm, w-2*cm, h-3.6*cm)
        
        # Тип операции
        c.setFont(FONT_NAME, 13)
        arrow_text = "ПОСТУПЛЕНИЕ" if direction == "in" else "СПИСАНИЕ"
        c.drawString(2*cm, h-4.5*cm, f"КВИТАНЦИЯ #{tx_id}  |  {arrow_text}")
        
        # Данные
        c.setFont(FONT_NAME, 11)
        y = h - 5.5*cm
        rows = [
            ("Клиент:", full_name),
            ("Сумма:", f"{amount:,.2f} \u20BD"),
            ("Счёт отправителя:", from_num or "БАНК"),
            ("Счёт получателя:", to_num or "-"),
            ("Назначение:", description or "-"),
            ("Остаток:", f"{balance_after:,.2f} \u20BD"),
        ]
        for label, val in rows:
            c.setFont(FONT_NAME, 10)
            c.drawString(2*cm, y, label)
            c.setFont(FONT_NAME, 10)
            c.drawString(7*cm, y, str(val))
            y -= 0.7*cm
            
        # Подвал
        c.line(2*cm, y-0.3*cm, w-2*cm, y-0.3*cm)
        c.setFont(FONT_NAME, 8)
        c.drawString(2*cm, y-0.8*cm, "Если вы не совершали эту операцию — немедленно свяжитесь с банком.")
        c.save()
        buf.seek(0)
        return buf.read()
        
    except Exception as e:
        print(f"[PDF ERROR] {e}")
        # Fallback: простой текстовый PDF
        return generate_simple_pdf(tx_id, amount, direction, from_num, to_num, description, balance_after, full_name)


def generate_simple_pdf(tx_id, amount, direction, from_num, to_num, description, balance_after, full_name):
    """Минимальный PDF на случай ошибки"""
    content = f"""%PDF-1.4
1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj
2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj
3 0 obj<</Type/Page/MediaBox[0 0 595 842]/Parent 2 0 R/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj
4 0 obj<</Length 400>>
stream
BT /F1 14 Tf 50 780 Td (PROSTO BANK) Tj
0 -30 Td (RECEIPT #{tx_id}) Tj
0 -25 Td (Amount: {amount:,.2f} RUB) Tj
0 -25 Td (From: {from_num or 'BANK'}) Tj
0 -25 Td (To: {to_num or '-'}) Tj
0 -25 Td (Client: {full_name}) Tj
ET
endstream
endobj
5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj
xref
0 6
0000000000 65535 f
0000000009 00000 n
0000000058 00000 n
0000000115 00000 n
0000000274 00000 n
0000000525 00000 n
trailer<</Size 6/Root 1 0 R>>
startxref
610
%%EOF"""
    return content.encode('latin-1', errors='replace')


def generate_loan_pdf(loan, full_name):
    """Generate PDF for loan details with Cyrillic support."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        from reportlab.lib.units import cm
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        w, h = A4
        
        c.setFont(FONT_NAME, 18)
        c.drawString(2*cm, h-2.5*cm, "ПРОСТО БАНК")
        c.setFont(FONT_NAME, 10)
        c.drawString(2*cm, h-3.2*cm, "УЧЕБНАЯ ВЕРСИЯ")
        c.line(2*cm, h-3.6*cm, w-2*cm, h-3.6*cm)
        
        c.setFont(FONT_NAME, 13)
        c.drawString(2*cm, h-4.5*cm, f"КРЕДИТНЫЙ ДОГОВОР #{loan['id']}")
        
        c.setFont(FONT_NAME, 11)
        y = h - 5.5*cm
        rows = [
            ("Клиент:", full_name),
            ("Сумма кредита:", f"{float(loan['amount']):,.2f} \u20BD"),
            ("Процентная ставка:", f"{loan['interest']}% годовых"),
            ("Срок:", f"{loan['term_months']} месяцев"),
            ("Ежемесячный платёж:", f"{float(loan.get('monthly_payment',0)):,.2f} \u20BD"),
            ("Статус:", LOAN_STATUS_RU.get(loan['status'], loan['status'])),
            ("Дата выдачи:", str(loan.get('start_date', '-'))),
            ("Дата погашения:", str(loan.get('end_date', '-'))),
        ]
        for label, val in rows:
            c.setFont(FONT_NAME, 10)
            c.drawString(2*cm, y, label)
            c.setFont(FONT_NAME, 10)
            c.drawString(7*cm, y, str(val))
            y -= 0.7*cm
            
        c.line(2*cm, y-0.3*cm, w-2*cm, y-0.3*cm)
        c.setFont(FONT_NAME, 8)
        c.drawString(2*cm, y-0.8*cm, "Документ сгенерирован автоматически. УЧЕБНАЯ ВЕРСИЯ.")
        c.save()
        buf.seek(0)
        return buf.read()
        
    except Exception as e:
        print(f"[PDF ERROR] {e}")
        # Fallback
        content = f"%PDF-1.4\n% Credit #{loan['id']} — {full_name} — {float(loan['amount']):,.2f} RUB"
        return content.encode('utf-8')


def send_welcome_email(email, full_name, login):
    body = f"""<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:40px;border:1px solid #000;">
      <h1 style="font-size:24px;font-weight:900;letter-spacing:2px;">ПРОСТО БАНК</h1>
      <hr style="border:1px solid #000;">
      <p>Уважаемый(ая) <strong>{full_name}</strong>,</p>
      <p>Ваша учётная запись успешно создана.</p>
      <p><strong>Логин:</strong> {login}</p>
      <p>Добро пожаловать в «Просто Банк».</p>
      <hr style="border:1px solid #000;">
      <p style="font-size:11px;color:#555;">Это автоматическое сообщение. УЧЕБНАЯ ВЕРСИЯ.</p>
    </div>"""
    send_email(email, "Добро пожаловать в Просто Банк", body)

def send_receipt_email(email, full_name, amount, direction, counterpart_account, tx_id, balance_after,
                       from_num=None, to_num=None, description=None):
    arrow = "получения" if direction == "in" else "отправки"
    sign = "+" if direction == "in" else "−"
    color = "#006600" if direction == "in" else "#990000"
    body = f"""<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:40px;border:1px solid #000;">
      <h1 style="font-size:24px;font-weight:900;letter-spacing:2px;">ПРОСТО БАНК</h1>
      <hr style="border:1px solid #000;">
      <p>Уважаемый(ая) <strong>{full_name}</strong>,</p>
      <p>Квитанция об операции #{tx_id} ({arrow} средств)</p>
      <table style="width:100%;border-collapse:collapse;margin-top:16px;">
        <tr style="border-bottom:1px solid #eee;"><td style="padding:8px 0;color:#555;">ID транзакции:</td><td><strong>#{tx_id}</strong></td></tr>
        <tr style="border-bottom:1px solid #eee;"><td style="padding:8px 0;color:#555;">Сумма:</td><td style="font-size:20px;font-weight:900;color:{color};">{sign}{amount:,.2f} ₽</td></tr>
        <tr style="border-bottom:1px solid #eee;"><td style="padding:8px 0;color:#555;">Счёт контрагента:</td><td style="font-family:monospace;">{counterpart_account}</td></tr>
        <tr><td style="padding:8px 0;color:#555;">Остаток на счёте:</td><td><strong>{balance_after:,.2f} ₽</strong></td></tr>
      </table>
      <p style="margin-top:16px;">Квитанция в формате PDF прикреплена к письму.</p>
      <hr style="border:1px solid #000;">
      <p style="font-size:11px;color:#555;">Если вы не совершали эту операцию — немедленно свяжитесь с банком. УЧЕБНАЯ ВЕРСИЯ.</p>
    </div>"""
    pdf_data = generate_receipt_pdf(tx_id, amount, direction, from_num or counterpart_account,
                                     to_num or counterpart_account, description, balance_after, full_name)
    send_email(email, f"Квитанция #{tx_id} — Просто Банк", body, pdf_data=pdf_data, pdf_filename=f"receipt_{tx_id}.pdf")

def send_loan_approved_email(email, full_name, loan_id, amount, monthly_payment, interest, term_months, next_date):
    body = f"""<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:40px;border:1px solid #000;">
      <h1 style="font-size:24px;font-weight:900;letter-spacing:2px;">ПРОСТО БАНК</h1>
      <hr style="border:1px solid #000;">
      <p>Уважаемый(ая) <strong>{full_name}</strong>,</p>
      <p>Ваша заявка на кредит <strong>одобрена</strong>.</p>
      <table style="width:100%;border-collapse:collapse;margin-top:16px;">
        <tr style="border-bottom:1px solid #eee;"><td style="padding:8px 0;color:#555;">ID кредита:</td><td><strong>#{loan_id}</strong></td></tr>
        <tr style="border-bottom:1px solid #eee;"><td style="padding:8px 0;color:#555;">Сумма кредита:</td><td><strong>{amount:,.2f} ₽</strong></td></tr>
        <tr style="border-bottom:1px solid #eee;"><td style="padding:8px 0;color:#555;">Процентная ставка:</td><td>{interest}% годовых</td></tr>
        <tr style="border-bottom:1px solid #eee;"><td style="padding:8px 0;color:#555;">Срок:</td><td>{term_months} месяцев</td></tr>
        <tr style="border-bottom:1px solid #eee;"><td style="padding:8px 0;color:#555;">Ежемесячный платёж:</td><td><strong>{monthly_payment:,.2f} ₽</strong></td></tr>
        <tr><td style="padding:8px 0;color:#555;">Следующее списание:</td><td><strong>{next_date}</strong></td></tr>
      </table>
      <p style="margin-top:16px;">Средства зачислены на ваш основной счёт. График платежей доступен в личном кабинете.</p>
      <hr style="border:1px solid #000;">
      <p style="font-size:11px;color:#555;">УЧЕБНАЯ ВЕРСИЯ.</p>
    </div>"""
    send_email(email, f"Кредит #{loan_id} одобрен — Просто Банк", body)

def send_loan_rejected_email(email, full_name, note):
    body = f"""<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:40px;border:1px solid #000;">
      <h1 style="font-size:24px;font-weight:900;letter-spacing:2px;">ПРОСТО БАНК</h1>
      <hr style="border:1px solid #000;">
      <p>Уважаемый(ая) <strong>{full_name}</strong>,</p>
      <p>К сожалению, ваша заявка на кредит была <strong>отклонена</strong>.</p>
      <p><strong>Причина:</strong> {note or 'Не соответствует требованиям банка.'}</p>
      <p>Вы можете подать новую заявку после изменения условий.</p>
      <hr style="border:1px solid #000;">
      <p style="font-size:11px;color:#555;">УЧЕБНАЯ ВЕРСИЯ.</p>
    </div>"""
    send_email(email, "Решение по заявке на кредит — Просто Банк", body)

def calculate_monthly_payment(amount, annual_rate, months):
    if annual_rate == 0:
        return float(amount) / months
    r = float(annual_rate) / 100 / 12
    return float(amount) * r * (1 + r)**months / ((1 + r)**months - 1)

def generate_loan_schedule(loan_id, amount, annual_rate, months, start_date, cur):
    r = float(annual_rate) / 100 / 12
    balance = float(amount)
    for i in range(1, months + 1):
        due = start_date + timedelta(days=30 * i)
        interest_amt = balance * r
        if r > 0:
            monthly = float(amount) * r * (1 + r)**months / ((1 + r)**months - 1)
        else:
            monthly = float(amount) / months
        principal = monthly - interest_amt
        balance -= principal
        cur.execute(
            "INSERT INTO loan_schedule (loan_id, payment_num, due_date, amount, principal, interest_amt, paid) "
            "VALUES (%s,%s,%s,%s,%s,%s,0)",
            (loan_id, i, due, round(monthly, 2), round(principal, 2), round(interest_amt, 2))
        )

def auto_assess_loan(monthly_income, amount, term_months, annual_rate):
    monthly_payment = calculate_monthly_payment(amount, annual_rate, term_months)
    debt_ratio = monthly_payment / float(monthly_income) if float(monthly_income) > 0 else 1
    return debt_ratio <= 0.4, monthly_payment, debt_ratio

# ─── AUTH ────────────────────────────────────────────────────────
@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    # Показываем лендинг вместо редиректа на логин
    return render_template('landing.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        login_id = request.form.get('login', '').strip()
        password = request.form.get('password', '').strip()
        hashed = hash_password(password)
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT c.user_id, c.login, u.full_name, u.email, r.role_name "
                    "FROM credentials c JOIN users u ON c.user_id=u.id "
                    "JOIN roles r ON u.role_id=r.id "
                    "WHERE c.login=%s AND c.password_hash=%s AND u.is_active=1",
                    (login_id, hashed))
        user = cur.fetchone()
        if user:
            session['user_id'] = user['user_id']
            session['login'] = user['login']
            session['role'] = user['role_name']
            session['full_name'] = user['full_name']
            session['email'] = user['email']
            cur.execute("INSERT INTO security_events (user_id, event_type, description, created_at) VALUES (%s,'login',%s,NOW())",
                        (user['user_id'], f"Успешный вход: {login_id}"))
            db.commit()
            db.close()
            return redirect(url_for('dashboard'))
        else:
            cur.execute("INSERT INTO security_events (user_id, event_type, description, created_at) VALUES (NULL,'failed_login',%s,NOW())",
                        (f"Неудачная попытка: {login_id}",))
            db.commit()
            db.close()
            flash('Неверный логин или пароль', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    role = session.get('role')
    if role == 'admin':
        return redirect(url_for('admin_panel'))
    elif role == 'moderator':
        return redirect(url_for('moderator_panel'))
    elif role == 'ibe':
        return redirect(url_for('ibe_panel'))
    else:
        return redirect(url_for('user_panel'))

# ─── CHECK LOGIN (AJAX) ──────────────────────────────────────────
@app.route('/check_login')
def check_login():
    login_val = request.args.get('login', '').strip()
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT id FROM credentials WHERE login=%s", (login_val,))
    taken = cur.fetchone() is not None
    db.close()
    return jsonify({'taken': taken})

# ─── РЕГИСТРАЦИЯ ─────────────────────────────────────────────────
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        phone = request.form.get('phone', '').strip()
        email = request.form.get('email', '').strip()
        login_id = request.form.get('login', '').strip()
        password = request.form.get('password', '').strip()

        if not validate_phone(phone):
            flash('Телефон: только +7 или 8, ровно 11 цифр', 'error')
            return render_template('register.html')

        phone_formatted = format_phone(phone)
        ok, msg = validate_password(password)
        if not ok:
            flash(f'Пароль: {msg}', 'error')
            return render_template('register.html')

        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id FROM credentials WHERE login=%s", (login_id,))
        if cur.fetchone():
            flash('Этот логин уже занят', 'error')
            db.close()
            return render_template('register.html')

        cur.execute("SELECT id FROM roles WHERE role_name='polzovatel'")
        role = cur.fetchone()
        role_id = role['id'] if role else 3
        hashed = hash_password(password)
        db.close()

        try:
            otp_code = generate_otp()
            session['reg_data'] = {
                'full_name': full_name,
                'phone_formatted': phone_formatted,
                'email': email,
                'login_id': login_id,
                'password_hash': hashed,
                'role_id': role_id
            }
            session['reg_otp'] = otp_code
            body_html = f"""<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:40px;border:1px solid #000;">
              <h1 style="font-size:24px;font-weight:900;letter-spacing:2px;">ПРОСТО БАНК</h1>
              <hr style="border:1px solid #000;">
              <p>Уважаемый(ая) <strong>{full_name}</strong>,</p>
              <p>Для подтверждения вашей почты при регистрации введите следующий код:</p>
              <h2 style="font-size:32px;letter-spacing:5px;text-align:center;background:#f9f9f9;padding:15px;border:1px dashed #000;margin:20px 0;">{otp_code}</h2>
              <p style="color:#ff0000;font-size:12px;">УЧЕБНАЯ ВЕРСИЯ. Если вы не оставляли заявку — просто проигнорируйте.</p>
              <hr style="border:1px solid #000;">
            </div>"""
            if send_email(email, "Код подтверждения регистрации — Просто Банк", body_html):
                flash('Код подтверждения отправлен на вашу почту.', 'info')
                return redirect(url_for('verify_otp'))
            else:
                flash('Ошибка отправки письма. Проверьте правильность Email.', 'error')
                return render_template('register.html')
        except Exception as e:
            flash(f'Ошибка инициализации регистрации: {str(e)}', 'error')
    return render_template('register.html')

@app.route('/verify_otp', methods=['GET', 'POST'])
def verify_otp():
    if 'reg_data' not in session or 'reg_otp' not in session:
        flash('Сессия регистрации истекла. Начните сначала.', 'error')
        return redirect(url_for('register'))
    if request.method == 'POST':
        user_code = request.form.get('otp_code', '').strip()
        correct_code = session.get('reg_otp')
        if user_code == correct_code:
            data = session['reg_data']
            db = get_db()
            cur = db.cursor(dictionary=True)
            try:
                cur.execute("INSERT INTO users (full_name, phone, email, role_id, is_active, created_at) VALUES (%s,%s,%s,%s,1,NOW())",
                            (data['full_name'], data['phone_formatted'], data['email'], data['role_id']))
                user_id = cur.lastrowid
                cur.execute("INSERT INTO credentials (user_id, login, password_hash) VALUES (%s,%s,%s)",
                            (user_id, data['login_id'], data['password_hash']))
                account_num = f"4081780{user_id:010d}"
                cur.execute("INSERT INTO accounts (user_id, account_number, balance, account_type, created_at) VALUES (%s,%s,0.00,'current',NOW())",
                            (user_id, account_num))
                db.commit()
                send_welcome_email(data['email'], data['full_name'], data['login_id'])
                session.pop('reg_data', None)
                session.pop('reg_otp', None)
                flash('Регистрация прошла успешно! Почта подтверждена.', 'success')
                db.close()
                return redirect(url_for('login'))
            except Exception as e:
                db.rollback()
                db.close()
                flash(f'Критическая ошибка сохранения данных: {str(e)}', 'error')
        else:
            flash('Введен неверный код подтверждения!', 'error')
    return render_template('verify_otp.html')

# ─── ПОЛЬЗОВАТЕЛЬ ─────────────────────────────────────────────
@app.route('/user')
def user_panel():
    if 'user_id' not in session or session.get('role') != 'polzovatel':
        return redirect(url_for('login'))
    db = get_db()
    cur = db.cursor(dictionary=True)
    uid = session['user_id']
    cur.execute("SELECT * FROM accounts WHERE user_id=%s", (uid,))
    accounts = cur.fetchall()
    sort = request.args.get('sort', 'date')
    order = 'created_at DESC' if sort == 'date' else 'amount DESC'
    cur.execute(f"SELECT t.*, a_from.account_number as from_num, a_to.account_number as to_num "
                f"FROM transactions t LEFT JOIN accounts a_from ON t.from_account_id=a_from.id "
                f"LEFT JOIN accounts a_to ON t.to_account_id=a_to.id "
                f"WHERE t.from_account_id IN (SELECT id FROM accounts WHERE user_id=%s) "
                f"OR t.to_account_id IN (SELECT id FROM accounts WHERE user_id=%s) "
                f"ORDER BY t.{order} LIMIT 50", (uid, uid))
    transactions = cur.fetchall()
    cur.execute("SELECT * FROM loans WHERE user_id=%s AND status IN ('active','closed','overdue')", (uid,))
    loans = cur.fetchall()
    cur.execute("SELECT * FROM loan_applications WHERE user_id=%s ORDER BY created_at DESC", (uid,))
    loan_apps = cur.fetchall()
    cur.execute("SELECT * FROM transfer_templates WHERE user_id=%s", (uid,))
    templates = cur.fetchall()
    cur.execute("SELECT * FROM profile_change_requests WHERE user_id=%s ORDER BY created_at DESC LIMIT 10", (uid,))
    profile_requests = cur.fetchall()
    cur.execute("SELECT * FROM users WHERE id=%s", (uid,))
    user_info = cur.fetchone()
    db.close()
    return render_template('user_panel.html', accounts=accounts, transactions=transactions,
                           loans=loans, loan_apps=loan_apps, templates=templates,
                           profile_requests=profile_requests, user_info=user_info, sort=sort)

# ─── СМЕНА ПАРОЛЯ ПОЛЬЗОВАТЕЛЕМ ──────────────────────────────────
@app.route('/user/change_password', methods=['POST'])
def user_change_password():
    if 'user_id' not in session or session.get('role') != 'polzovatel':
        return redirect(url_for('login'))
    uid = session['user_id']
    old_password = request.form.get('old_password', '').strip()
    new_password = request.form.get('new_password', '').strip()
    new_password2 = request.form.get('new_password2', '').strip()

    if new_password != new_password2:
        flash('Новые пароли не совпадают', 'error')
        return redirect(url_for('user_panel'))

    ok, msg = validate_password(new_password)
    if not ok:
        flash(f'Пароль: {msg}', 'error')
        return redirect(url_for('user_panel'))

    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT password_hash FROM credentials WHERE user_id=%s", (uid,))
    cred = cur.fetchone()
    if not cred or cred['password_hash'] != hash_password(old_password):
        flash('Текущий пароль введён неверно', 'error')
        db.close()
        return redirect(url_for('user_panel'))

    cur.execute("UPDATE credentials SET password_hash=%s WHERE user_id=%s", (hash_password(new_password), uid))
    db.commit()
    db.close()
    flash('Пароль успешно изменён', 'success')
    return redirect(url_for('user_panel'))

# ─── PDF ЧЕКИ ────────────────────────────────────────────────────
@app.route('/user/receipt/<int:tx_id>.pdf')
def transaction_receipt_pdf(tx_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    uid = session['user_id']
    db = get_db()
    cur = db.cursor(dictionary=True)
    # Verify transaction belongs to user
    cur.execute("SELECT t.*, a_from.account_number as from_num, a_to.account_number as to_num "
                "FROM transactions t LEFT JOIN accounts a_from ON t.from_account_id=a_from.id "
                "LEFT JOIN accounts a_to ON t.to_account_id=a_to.id "
                "WHERE t.id=%s AND (t.from_account_id IN (SELECT id FROM accounts WHERE user_id=%s) "
                "OR t.to_account_id IN (SELECT id FROM accounts WHERE user_id=%s))", (tx_id, uid, uid))
    tx = cur.fetchone()
    cur.execute("SELECT * FROM users WHERE id=%s", (uid,))
    user_info = cur.fetchone()
    db.close()
    if not tx:
        flash('Транзакция не найдена', 'error')
        return redirect(url_for('user_panel'))
    # Determine direction relative to current user
    direction = 'out'  # default
    pdf_data = generate_receipt_pdf(
        tx_id=tx_id,
        amount=float(tx['amount']),
        direction=direction,
        from_num=tx.get('from_num') or 'Банк',
        to_num=tx.get('to_num') or '—',
        description=tx.get('description', ''),
        balance_after=0.0,
        full_name=user_info['full_name'] if user_info else ''
    )
    return Response(pdf_data, mimetype='application/pdf',
                    headers={'Content-Disposition': f'inline; filename="receipt_{tx_id}.pdf"'})

@app.route('/user/loan/<int:loan_id>/receipt.pdf')
def loan_receipt_pdf(loan_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    uid = session['user_id']
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM loans WHERE id=%s AND user_id=%s", (loan_id, uid))
    loan = cur.fetchone()
    cur.execute("SELECT * FROM users WHERE id=%s", (uid,))
    user_info = cur.fetchone()
    db.close()
    if not loan:
        flash('Кредит не найден', 'error')
        return redirect(url_for('user_panel'))
    pdf_data = generate_loan_pdf(loan, user_info['full_name'] if user_info else '')
    return Response(pdf_data, mimetype='application/pdf',
                    headers={'Content-Disposition': f'inline; filename="loan_{loan_id}.pdf"'})

@app.route('/user/transfer', methods=['GET', 'POST'])
def transfer():
    if 'user_id' not in session or session.get('role') != 'polzovatel':
        return redirect(url_for('login'))
    db = get_db()
    cur = db.cursor(dictionary=True)
    uid = session['user_id']
    cur.execute("SELECT * FROM accounts WHERE user_id=%s", (uid,))
    my_accounts = cur.fetchall()

    if request.method == 'POST':
        from_acc_id = int(request.form.get('from_account'))
        to_acc_num = request.form.get('to_account_number', '').strip()
        amount = float(request.form.get('amount', 0))
        description = request.form.get('description', '').strip()
        save_template = request.form.get('save_template') == '1'

        cur.execute("SELECT * FROM accounts WHERE id=%s AND user_id=%s", (from_acc_id, uid))
        from_acc = cur.fetchone()
        if not from_acc:
            flash('Счёт отправителя не найден', 'error')
            db.close()
            return redirect(url_for('transfer'))
        if from_acc['balance'] < amount:
            flash('Недостаточно средств', 'error')
            db.close()
            return redirect(url_for('transfer'))
        cur.execute("SELECT * FROM accounts WHERE account_number=%s", (to_acc_num,))
        to_acc = cur.fetchone()
        if not to_acc:
            flash('Счёт получателя не найден', 'error')
            db.close()
            return redirect(url_for('transfer'))
        try:
            cur.execute("UPDATE accounts SET balance=balance-%s WHERE id=%s", (amount, from_acc_id))
            cur.execute("UPDATE accounts SET balance=balance+%s WHERE id=%s", (amount, to_acc['id']))
            cur.execute("INSERT INTO transactions (from_account_id, to_account_id, amount, description, tx_type, created_at) VALUES (%s,%s,%s,%s,'transfer',NOW())",
                        (from_acc_id, to_acc['id'], amount, description))
            tx_id = cur.lastrowid
            if save_template:
                cur.execute("INSERT INTO transfer_templates (user_id, to_account_number, description, amount) VALUES (%s,%s,%s,%s)",
                            (uid, to_acc_num, description, amount))
            cur.execute("INSERT INTO moderator_logs (user_id, action, details, created_at) VALUES (%s,'transfer',%s,NOW())",
                        (uid, f"Перевод #{tx_id}: {amount}₽ → {to_acc_num}"))
            db.commit()
            cur.execute("SELECT balance FROM accounts WHERE id=%s", (from_acc_id,))
            sender_balance = cur.fetchone()['balance']
            cur.execute("SELECT balance FROM accounts WHERE id=%s", (to_acc['id'],))
            receiver_balance = cur.fetchone()['balance']
            send_receipt_email(session['email'], session['full_name'], amount, 'out', to_acc_num, tx_id,
                               float(sender_balance), from_num=from_acc['account_number'], to_num=to_acc_num, description=description)
            if to_acc['user_id'] != uid:
                cur.execute("SELECT u.email, u.full_name FROM users u WHERE u.id=%s", (to_acc['user_id'],))
                recv_user = cur.fetchone()
                if recv_user:
                    send_receipt_email(recv_user['email'], recv_user['full_name'], amount, 'in',
                                       from_acc['account_number'], tx_id, float(receiver_balance),
                                       from_num=from_acc['account_number'], to_num=to_acc_num, description=description)
            flash(f'Перевод #{tx_id} выполнен успешно!', 'success')
        except Exception as e:
            db.rollback()
            flash(f'Ошибка перевода: {str(e)}', 'error')
        db.close()
        return redirect(url_for('user_panel'))

    cur.execute("SELECT * FROM transfer_templates WHERE user_id=%s", (uid,))
    templates = cur.fetchall()
    db.close()
    return render_template('transfer.html', accounts=my_accounts, templates=templates)

@app.route('/user/account/<int:account_id>')
def account_detail(account_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM accounts WHERE id=%s", (account_id,))
    account = cur.fetchone()
    if not account:
        flash('Счёт не найден', 'error')
        db.close()
        return redirect(url_for('user_panel'))
    sort = request.args.get('sort', 'date')
    order = 'created_at DESC' if sort == 'date' else 'amount DESC'
    cur.execute(f"SELECT t.*, a_from.account_number as from_num, a_to.account_number as to_num "
                f"FROM transactions t LEFT JOIN accounts a_from ON t.from_account_id=a_from.id "
                f"LEFT JOIN accounts a_to ON t.to_account_id=a_to.id "
                f"WHERE t.from_account_id=%s OR t.to_account_id=%s ORDER BY t.{order}",
                (account_id, account_id))
    txs = cur.fetchall()
    db.close()
    return render_template('account_detail.html', account=account, transactions=txs, sort=sort)

@app.route('/user/loan/apply', methods=['GET', 'POST'])
def loan_apply():
    if 'user_id' not in session or session.get('role') != 'polzovatel':
        return redirect(url_for('login'))
    if request.method == 'POST':
        uid = session['user_id']
        amount = float(request.form.get('amount', 0))
        term_months = int(request.form.get('term_months', 12))
        monthly_income = float(request.form.get('monthly_income', 0))
        employment_type = request.form.get('employment_type', '').strip()
        purpose = request.form.get('purpose', '').strip()

        if amount <= 0 or monthly_income <= 0 or term_months <= 0:
            flash('Заполните все поля корректно', 'error')
            return render_template('loan_apply.html')

        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT COUNT(*) as cnt FROM loan_applications WHERE user_id=%s AND status='pending'", (uid,))
        pending = cur.fetchone()['cnt']
        if pending > 0:
            flash('У вас уже есть заявка на рассмотрении', 'error')
            db.close()
            return redirect(url_for('user_panel'))

        cur.execute("INSERT INTO loan_applications (user_id, amount, term_months, monthly_income, employment_type, purpose, status, created_at) "
                    "VALUES (%s,%s,%s,%s,%s,%s,'pending',NOW())",
                    (uid, amount, term_months, monthly_income, employment_type, purpose))
        db.commit()
        db.close()
        flash('Заявка на кредит отправлена на рассмотрение', 'success')
        return redirect(url_for('user_panel'))
    return render_template('loan_apply.html')

@app.route('/user/loan/<int:loan_id>/schedule')
def loan_schedule(loan_id):
    if 'user_id' not in session or session.get('role') != 'polzovatel':
        return redirect(url_for('login'))
    uid = session['user_id']
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM loans WHERE id=%s AND user_id=%s", (loan_id, uid))
    loan = cur.fetchone()
    if not loan:
        flash('Кредит не найден', 'error')
        db.close()
        return redirect(url_for('user_panel'))
    cur.execute("SELECT * FROM loan_schedule WHERE loan_id=%s ORDER BY payment_num", (loan_id,))
    schedule = cur.fetchall()
    db.close()
    return render_template('loan_schedule.html', loan=loan, schedule=schedule, today=date.today())

@app.route('/user/profile/change', methods=['GET', 'POST'])
def profile_change():
    if 'user_id' not in session or session.get('role') != 'polzovatel':
        return redirect(url_for('login'))
    uid = session['user_id']
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM users WHERE id=%s", (uid,))
    user_info = cur.fetchone()

    if request.method == 'POST':
        field_name = request.form.get('field_name')
        new_value = request.form.get('new_value', '').strip()
        if field_name not in ('phone', 'email', 'full_name'):
            flash('Недопустимое поле', 'error')
            db.close()
            return redirect(url_for('profile_change'))
        if field_name == 'phone':
            if not validate_phone(new_value):
                flash('Неверный формат телефона', 'error')
                db.close()
                return render_template('profile_change.html', user_info=user_info)
            new_value = format_phone(new_value)
        old_value = user_info.get(field_name, '')
        cur.execute("SELECT COUNT(*) as cnt FROM profile_change_requests WHERE user_id=%s AND field_name=%s AND status='pending'",
                    (uid, field_name))
        if cur.fetchone()['cnt'] > 0:
            flash('У вас уже есть ожидающий запрос на изменение этого поля', 'error')
            db.close()
            return redirect(url_for('profile_change'))
        cur.execute("INSERT INTO profile_change_requests (user_id, field_name, old_value, new_value, status, created_at) "
                    "VALUES (%s,%s,%s,%s,'pending',NOW())",
                    (uid, field_name, old_value, new_value))
        db.commit()
        flash('Запрос на изменение данных отправлен модератору', 'success')
        db.close()
        return redirect(url_for('user_panel'))
    db.close()
    return render_template('profile_change.html', user_info=user_info)

# ─── АДМИНИСТРАТОР ────────────────────────────────────────────
@app.route('/admin')
def admin_panel():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    db = get_db()
    cur = db.cursor(dictionary=True)
    search = request.args.get('search', '').strip()
    if search:
        cur.execute("SELECT u.*, r.role_name, c.login FROM users u JOIN roles r ON u.role_id=r.id "
                    "JOIN credentials c ON c.user_id=u.id "
                    "WHERE u.full_name LIKE %s OR c.login LIKE %s OR u.phone LIKE %s OR u.email LIKE %s",
                    (f'%{search}%', f'%{search}%', f'%{search}%', f'%{search}%'))
    else:
        cur.execute("SELECT u.*, r.role_name, c.login FROM users u JOIN roles r ON u.role_id=r.id "
                    "JOIN credentials c ON c.user_id=u.id ORDER BY u.id DESC")
    users = cur.fetchall()
    # Password resets — join by email now
    cur.execute("SELECT pr.*, u.full_name, u.email FROM password_resets pr "
                "JOIN users u ON pr.user_id=u.id "
                "WHERE pr.status='pending' ORDER BY pr.created_at DESC")
    resets = cur.fetchall()
    # Delete requests from IBE
    try:
        cur.execute("SELECT dr.*, u_target.full_name as target_name, u_req.full_name as requester_name "
                    "FROM ibe_delete_requests dr "
                    "JOIN users u_target ON dr.target_user_id=u_target.id "
                    "JOIN users u_req ON dr.requester_id=u_req.id "
                    "WHERE dr.status='pending' ORDER BY dr.created_at DESC")
        delete_requests = cur.fetchall()
    except Exception:
        delete_requests = []
    db.close()
    return render_template('admin_panel.html', users=users, resets=resets, search=search,
                           delete_requests=delete_requests)

@app.route('/admin/user/<int:uid>')
def admin_user_detail(uid):
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT u.*, r.role_name, c.login FROM users u JOIN roles r ON u.role_id=r.id "
                "JOIN credentials c ON c.user_id=u.id WHERE u.id=%s", (uid,))
    user = cur.fetchone()
    cur.execute("SELECT * FROM accounts WHERE user_id=%s", (uid,))
    accounts = cur.fetchall()
    cur.execute("SELECT * FROM roles")
    roles = cur.fetchall()
    db.close()
    return render_template('admin_user_detail.html', user=user, accounts=accounts, roles=roles)

@app.route('/admin/toggle_active/<int:uid>', methods=['POST'])
def toggle_active(uid):
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT is_active FROM users WHERE id=%s", (uid,))
    u = cur.fetchone()
    new_status = 0 if u['is_active'] else 1
    cur.execute("UPDATE users SET is_active=%s WHERE id=%s", (new_status, uid))
    action = 'activate' if new_status else 'deactivate'
    cur.execute("INSERT INTO security_events (user_id, event_type, description, created_at) VALUES (%s,%s,%s,NOW())",
                (session['user_id'], action, f"Пользователь #{uid}: {'активирован' if new_status else 'деактивирован'}"))
    db.commit()
    db.close()
    flash('Статус пользователя обновлён', 'success')
    return redirect(url_for('admin_user_detail', uid=uid))

@app.route('/admin/reset_password/<int:reset_id>', methods=['POST'])
def process_reset(reset_id):
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    action = request.form.get('action')
    new_pass = request.form.get('new_password', '').strip()
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM password_resets WHERE id=%s", (reset_id,))
    reset = cur.fetchone()
    if action == 'approve' and new_pass:
        ok, msg = validate_password(new_pass)
        if not ok:
            flash(f'Пароль: {msg}', 'error')
            db.close()
            return redirect(url_for('admin_panel'))
        hashed = hash_password(new_pass)
        cur.execute("UPDATE credentials SET password_hash=%s WHERE user_id=%s", (hashed, reset['user_id']))
        cur.execute("UPDATE password_resets SET status='approved', processed_at=NOW() WHERE id=%s", (reset_id,))
        flash('Пароль обновлён', 'success')
    else:
        cur.execute("UPDATE password_resets SET status='rejected', processed_at=NOW() WHERE id=%s", (reset_id,))
        flash('Запрос отклонён', 'info')
    db.commit()
    db.close()
    return redirect(url_for('admin_panel'))

@app.route('/admin/process_delete/<int:req_id>', methods=['POST'])
def admin_process_delete_request(req_id):
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    action = request.form.get('action')
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM ibe_delete_requests WHERE id=%s", (req_id,))
    req = cur.fetchone()
    if not req:
        flash('Запрос не найден', 'error')
        db.close()
        return redirect(url_for('admin_panel'))
    if action == 'approve':
        target_uid = req['target_user_id']
        # Soft delete: deactivate
        cur.execute("UPDATE users SET is_active=0 WHERE id=%s", (target_uid,))
        cur.execute("UPDATE ibe_delete_requests SET status='approved', processed_at=NOW() WHERE id=%s", (req_id,))
        cur.execute("INSERT INTO security_events (user_id, event_type, description, created_at) VALUES (%s,'deactivate',%s,NOW())",
                    (session['user_id'], f"Удаление пользователя #{target_uid} по запросу ИБ"))
        db.commit()
        flash(f'Пользователь #{target_uid} деактивирован', 'success')
    else:
        cur.execute("UPDATE ibe_delete_requests SET status='rejected', processed_at=NOW() WHERE id=%s", (req_id,))
        db.commit()
        flash('Запрос на удаление отклонён', 'info')
    db.close()
    return redirect(url_for('admin_panel'))

@app.route('/admin/deposit', methods=['POST'])
def admin_deposit():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    account_id = int(request.form.get('account_id'))
    amount = float(request.form.get('amount', 0))
    uid_target = int(request.form.get('uid_target'))
    if amount <= 0:
        flash('Сумма должна быть больше 0', 'error')
        return redirect(url_for('admin_user_detail', uid=uid_target))
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM accounts WHERE id=%s", (account_id,))
    acc = cur.fetchone()
    if not acc:
        flash('Счёт не найден', 'error')
        db.close()
        return redirect(url_for('admin_user_detail', uid=uid_target))
    cur.execute("UPDATE accounts SET balance=balance+%s WHERE id=%s", (amount, account_id))
    cur.execute("INSERT INTO transactions (from_account_id, to_account_id, amount, description, tx_type, created_at) "
                "VALUES (NULL,%s,%s,'Пополнение счёта администратором','deposit',NOW())", (account_id, amount))
    tx_id = cur.lastrowid
    cur.execute("INSERT INTO moderator_logs (user_id, action, details, created_at) VALUES (%s,'admin_deposit',%s,NOW())",
                (session['user_id'], f"Пополнение счёта {acc['account_number']} на {amount}₽"))
    db.commit()
    cur.execute("SELECT balance FROM accounts WHERE id=%s", (account_id,))
    new_balance = cur.fetchone()['balance']
    cur.execute("SELECT u.email, u.full_name FROM users u WHERE u.id=%s", (acc['user_id'],))
    recv = cur.fetchone()
    if recv:
        send_receipt_email(recv['email'], recv['full_name'], amount, 'in', 'Касса банка', tx_id, float(new_balance))
    db.close()
    flash(f'Счёт пополнен на {amount:,.2f} ₽', 'success')
    return redirect(url_for('admin_user_detail', uid=uid_target))

# ─── ВОССТАНОВЛЕНИЕ ПАРОЛЯ (по email) ───────────────────────────
@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email_input = request.form.get('email', '').strip()
        reason = request.form.get('reason', '').strip()
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id FROM users WHERE email=%s", (email_input,))
        user = cur.fetchone()
        if user:
            cur.execute("INSERT INTO password_resets (user_id, reason, status, created_at) VALUES (%s,%s,'pending',NOW())",
                        (user['id'], reason))
            db.commit()
            flash('Запрос отправлен. Администратор обработает его.', 'success')
        else:
            flash('Пользователь с таким email не найден', 'error')
        db.close()
        return redirect(url_for('login'))
    return render_template('forgot_password.html')

# ─── МОДЕРАТОР ────────────────────────────────────────────────
@app.route('/moderator')
def moderator_panel():
    if 'user_id' not in session or session.get('role') != 'moderator':
        return redirect(url_for('login'))
    db = get_db()
    cur = db.cursor(dictionary=True)
    search = request.args.get('search', '').strip()
    sort = request.args.get('sort', 'date')
    if search:
        cur.execute("SELECT u.*, r.role_name, c.login FROM users u JOIN roles r ON u.role_id=r.id "
                    "JOIN credentials c ON c.user_id=u.id "
                    "WHERE u.full_name LIKE %s OR c.login LIKE %s OR u.phone LIKE %s",
                    (f'%{search}%', f'%{search}%', f'%{search}%'))
    else:
        cur.execute("SELECT u.*, r.role_name, c.login FROM users u JOIN roles r ON u.role_id=r.id "
                    "JOIN credentials c ON c.user_id=u.id ORDER BY u.id DESC")
    users = cur.fetchall()
    order = 'created_at DESC' if sort == 'date' else 'amount DESC'
    cur.execute(f"SELECT t.*, a_from.account_number as from_num, a_to.account_number as to_num "
                f"FROM transactions t LEFT JOIN accounts a_from ON t.from_account_id=a_from.id "
                f"LEFT JOIN accounts a_to ON t.to_account_id=a_to.id ORDER BY t.{order} LIMIT 100")
    transactions = cur.fetchall()
    cur.execute("SELECT ml.*, u.full_name FROM moderator_logs ml JOIN users u ON ml.user_id=u.id "
                "ORDER BY ml.created_at DESC LIMIT 50")
    logs = cur.fetchall()
    cur.execute("SELECT la.*, u.full_name, u.email FROM loan_applications la "
                "JOIN users u ON la.user_id=u.id WHERE la.status='pending' ORDER BY la.created_at DESC")
    loan_apps = cur.fetchall()
    cur.execute("SELECT pcr.*, u.full_name FROM profile_change_requests pcr "
                "JOIN users u ON pcr.user_id=u.id WHERE pcr.status='pending' ORDER BY pcr.created_at DESC")
    profile_requests = cur.fetchall()
    db.close()
    return render_template('moderator_panel.html', users=users, transactions=transactions,
                           logs=logs, loan_apps=loan_apps, profile_requests=profile_requests,
                           search=search, sort=sort)

@app.route('/moderator/loan/<int:app_id>/process', methods=['POST'])
def moderator_process_loan(app_id):
    if 'user_id' not in session or session.get('role') != 'moderator':
        return redirect(url_for('login'))
    action = request.form.get('action')
    note = request.form.get('note', '').strip()
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT la.*, u.full_name, u.email FROM loan_applications la "
                "JOIN users u ON la.user_id=u.id WHERE la.id=%s", (app_id,))
    app_data = cur.fetchone()
    if not app_data:
        flash('Заявка не найдена', 'error')
        db.close()
        return redirect(url_for('moderator_panel'))

    STANDARD_RATE = 18.0
    approved_auto, monthly_payment, debt_ratio = auto_assess_loan(
        app_data['monthly_income'], app_data['amount'], app_data['term_months'], STANDARD_RATE
    )

    if action == 'approve':
        cur.execute("UPDATE loan_applications SET status='approved', moderator_note=%s, processed_at=NOW() WHERE id=%s",
                    (note, app_id))
        start = date.today()
        end = start + timedelta(days=30 * app_data['term_months'])
        next_pay = start + timedelta(days=30)
        cur.execute("INSERT INTO loans (user_id, amount, interest, term_months, monthly_payment, start_date, end_date, next_payment_date, status, created_at) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'active',NOW())",
                    (app_data['user_id'], app_data['amount'], STANDARD_RATE, app_data['term_months'],
                     round(monthly_payment, 2), start, end, next_pay))
        loan_id = cur.lastrowid
        cur.execute("SELECT id, account_number FROM accounts WHERE user_id=%s LIMIT 1", (app_data['user_id'],))
        acc = cur.fetchone()
        if acc:
            cur.execute("UPDATE accounts SET balance=balance+%s WHERE id=%s", (app_data['amount'], acc['id']))
            cur.execute("INSERT INTO transactions (from_account_id, to_account_id, amount, description, tx_type, created_at) "
                        "VALUES (NULL,%s,%s,%s,'deposit',NOW())",
                        (acc['id'], app_data['amount'], f'Выдача кредита #{loan_id}'))
        generate_loan_schedule(loan_id, app_data['amount'], STANDARD_RATE, app_data['term_months'], start, cur)
        db.commit()
        send_loan_approved_email(app_data['email'], app_data['full_name'], loan_id,
                                  float(app_data['amount']), monthly_payment, STANDARD_RATE,
                                  app_data['term_months'], next_pay)
        flash(f'Кредит одобрен. Коэффициент нагрузки: {debt_ratio:.1%}', 'success')
    else:
        reject_note = note or ('Коэффициент долговой нагрузки превышает 40%' if not approved_auto else 'Отклонено модератором')
        cur.execute("UPDATE loan_applications SET status='rejected', moderator_note=%s, processed_at=NOW() WHERE id=%s",
                    (reject_note, app_id))
        db.commit()
        send_loan_rejected_email(app_data['email'], app_data['full_name'], reject_note)
        flash('Заявка отклонена', 'info')
    db.close()
    return redirect(url_for('moderator_panel'))

@app.route('/moderator/profile/<int:req_id>/process', methods=['POST'])
def moderator_process_profile(req_id):
    if 'user_id' not in session or session.get('role') != 'moderator':
        return redirect(url_for('login'))
    action = request.form.get('action')
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM profile_change_requests WHERE id=%s", (req_id,))
    pcr = cur.fetchone()
    if not pcr:
        flash('Запрос не найден', 'error')
        db.close()
        return redirect(url_for('moderator_panel'))
    if action == 'approve':
        field = pcr['field_name']
        cur.execute(f"UPDATE users SET `{field}`=%s WHERE id=%s", (pcr['new_value'], pcr['user_id']))
        cur.execute("UPDATE profile_change_requests SET status='approved', processed_at=NOW() WHERE id=%s", (req_id,))
        db.commit()
        flash('Изменение данных одобрено и применено', 'success')
    else:
        cur.execute("UPDATE profile_change_requests SET status='rejected', processed_at=NOW() WHERE id=%s", (req_id,))
        db.commit()
        flash('Запрос на изменение данных отклонён', 'info')
    db.close()
    return redirect(url_for('moderator_panel'))

@app.route('/moderator/client/<int:uid>')
def moderator_client_detail(uid):
    if 'user_id' not in session or session.get('role') != 'moderator':
        return redirect(url_for('login'))
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT u.*, r.role_name, c.login FROM users u JOIN roles r ON u.role_id=r.id "
                "JOIN credentials c ON c.user_id=u.id WHERE u.id=%s", (uid,))
    user = cur.fetchone()
    cur.execute("SELECT * FROM accounts WHERE user_id=%s", (uid,))
    accounts = cur.fetchall()
    cur.execute("SELECT * FROM loans WHERE user_id=%s AND status IN ('active','closed','overdue')", (uid,))
    loans = cur.fetchall()
    sort = request.args.get('sort', 'date')
    order = 'created_at DESC' if sort == 'date' else 'amount DESC'
    cur.execute(f"SELECT t.*, a_from.account_number as from_num, a_to.account_number as to_num "
                f"FROM transactions t LEFT JOIN accounts a_from ON t.from_account_id=a_from.id "
                f"LEFT JOIN accounts a_to ON t.to_account_id=a_to.id "
                f"WHERE t.from_account_id IN (SELECT id FROM accounts WHERE user_id=%s) "
                f"OR t.to_account_id IN (SELECT id FROM accounts WHERE user_id=%s) ORDER BY t.{order}",
                (uid, uid))
    transactions = cur.fetchall()
    db.close()
    return render_template('moderator_client_detail.html', user=user, accounts=accounts,
                           loans=loans, transactions=transactions, sort=sort)

# ─── ИБ-СПЕЦИАЛИСТ ───────────────────────────────────────────
@app.route('/ibe')
def ibe_panel():
    if 'user_id' not in session or session.get('role') != 'ibe':
        return redirect(url_for('login'))
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT se.*, u.full_name, c.login FROM security_events se "
                "LEFT JOIN users u ON se.user_id=u.id LEFT JOIN credentials c ON c.user_id=se.user_id "
                "ORDER BY se.created_at DESC LIMIT 100")
    events = cur.fetchall()
    cur.execute("SELECT u.*, r.role_name, c.login FROM users u JOIN roles r ON u.role_id=r.id "
                "JOIN credentials c ON c.user_id=u.id ORDER BY u.id DESC")
    users = cur.fetchall()
    cur.execute("SELECT * FROM roles")
    roles = cur.fetchall()
    # Get pending delete requests for this IBE user
    try:
        cur.execute("SELECT * FROM ibe_delete_requests WHERE requester_id=%s AND status='pending'",
                    (session['user_id'],))
        delete_requests = cur.fetchall()
    except Exception:
        delete_requests = []
    db.close()
    return render_template('ibe_panel.html', events=events, users=users, roles=roles,
                           delete_requests=delete_requests)

@app.route('/ibe/change_role/<int:uid>', methods=['POST'])
def ibe_change_role(uid):
    if 'user_id' not in session or session.get('role') != 'ibe':
        return redirect(url_for('login'))
    new_role_id = int(request.form.get('role_id'))
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT role_id FROM users WHERE id=%s", (uid,))
    old = cur.fetchone()
    cur.execute("UPDATE users SET role_id=%s WHERE id=%s", (new_role_id, uid))
    cur.execute("SELECT role_name FROM roles WHERE id=%s", (new_role_id,))
    new_role = cur.fetchone()
    cur.execute("SELECT role_name FROM roles WHERE id=%s", (old['role_id'],))
    old_role = cur.fetchone()
    cur.execute("INSERT INTO security_events (user_id, event_type, description, created_at) VALUES (%s,'role_change',%s,NOW())",
                (session['user_id'], f"Пользователь #{uid}: {old_role['role_name']} → {new_role['role_name']}"))
    db.commit()
    db.close()
    flash('Права пользователя изменены', 'success')
    return redirect(url_for('ibe_panel'))

@app.route('/ibe/request_delete/<int:uid>', methods=['POST'])
def ibe_request_delete(uid):
    if 'user_id' not in session or session.get('role') != 'ibe':
        return redirect(url_for('login'))
    db = get_db()
    cur = db.cursor(dictionary=True)
    # Check not already pending
    try:
        cur.execute("SELECT id FROM ibe_delete_requests WHERE target_user_id=%s AND status='pending'", (uid,))
        if cur.fetchone():
            flash('Запрос на удаление уже отправлен', 'info')
            db.close()
            return redirect(url_for('ibe_panel'))
        cur.execute("INSERT INTO ibe_delete_requests (requester_id, target_user_id, status, created_at) VALUES (%s,%s,'pending',NOW())",
                    (session['user_id'], uid))
        db.commit()
        cur.execute("INSERT INTO security_events (user_id, event_type, description, created_at) VALUES (%s,'role_change',%s,NOW())",
                    (session['user_id'], f"ИБ запросил удаление пользователя #{uid}"))
        db.commit()
        flash('Запрос на удаление пользователя отправлен администратору', 'success')
    except Exception as e:
        flash(f'Ошибка: {str(e)}. Возможно, таблица ibe_delete_requests не создана.', 'error')
    db.close()
    return redirect(url_for('ibe_panel'))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)