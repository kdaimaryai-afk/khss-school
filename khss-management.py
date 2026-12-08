# Khatarbari Higher Secondary School - Complete School Management System (v1.0)
import hmac
import io
import os
import sqlite3
from datetime import date, datetime
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(
    page_title="Khatarbari Higher Secondary School - Management Portal",
    page_icon="🏫",
    layout="wide",
)

DB_NAME = "khss_school_management.db"
BACKUP_DIR = "backups"

SCHOOL_NAME = "Khatarbari Higher Secondary School"
SCHOOL_ADDRESS = "Nagrijuli, PO Nagrijuli, Dist Tamulpur, BTC Assam, Pin 781368"

CLASSES_LIST = [
    "Class 6 AM",
    "Class 7 AM",
    "Class 8 AM",
    "Class 9 AM",
    "Class 10 AM",
    "Class 6 BM",
    "Class 7 BM",
    "Class 8 BM",
    "Class 9 BM",
    "Class 10 BM",
    "Class 11 ARTS",
    "Class 12 ARTS",
]

GENDER_OPTIONS = ["Male", "Female", "Other"]
CASTE_OPTIONS = ["General", "OBC", "MOBC", "SC", "ST (P)", "ST (H)"]
FEE_TYPES = [
    "Admission",
    "Puja",
    "Teachers' Day",
    "Children's Day",
    "Teacher's Farewell",
    "Other (Custom Reason)",
]
WELFARE_ITEMS = [
    "Dress Delivery",
    "Book Issue",
    "Cycle Delivery",
    "School Uniform",
    "School Bag",
]
EXAM_NAMES = [
    "Unit Test 1",
    "Half Yearly",
    "Unit Test 2",
    "Pre Test",
    "Annual Examination",
]
DEFAULT_SUBJECTS = [
    "MIL (Bodo)",
    "MIL (Assamese)",
    "English",
    "General Mathematics",
    "General Science",
    "Social Science",
    "Hindi / Elective",
    "IT/ITeS",
    "Tourism / Elective",
    "History / Elective",
    "Health Care",
    "Political Science",
    "Education",
    "Logic & Philosophy",
    "Economics",
    "Artificial Intelligence",
    "Advanced Bodo",
    "Advanced Assamese",
]


def get_admin_password() -> str:
    try:
        if "admin_password" in st.secrets:
            return str(st.secrets["admin_password"])
    except Exception:
        pass
    return "khss_school_2026"


def get_db():
    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def run_auto_monthly_backup(force_refresh: bool = False):
    """Creates/updates an automatic monthly SQLite snapshot in backups/."""
    if not os.path.exists(DB_NAME):
        return None
    os.makedirs(BACKUP_DIR, exist_ok=True)
    month_tag = date.today().strftime("%Y_%m")
    monthly_path = os.path.join(BACKUP_DIR, f"khss_school_{month_tag}.db")
    latest_path = os.path.join(BACKUP_DIR, "khss_school_latest.db")

    targets = [latest_path]
    if force_refresh or not os.path.exists(monthly_path):
        targets.append(monthly_path)

    src = sqlite3.connect(DB_NAME)
    try:
        for t in targets:
            dst = sqlite3.connect(t)
            try:
                src.backup(dst)
            finally:
                dst.close()
    finally:
        src.close()
    return monthly_path


def init_db():
    conn = get_db()
    cursor = conn.cursor()

    # 1. Students & Admission Registration Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reg_no TEXT UNIQUE NOT NULL,
            admission_date DATE NOT NULL,
            student_name TEXT NOT NULL,
            class_name TEXT NOT NULL,
            father_name TEXT NOT NULL,
            mother_name TEXT NOT NULL,
            dob DATE NOT NULL,
            gender TEXT NOT NULL,
            caste TEXT NOT NULL,
            mobile_no TEXT NOT NULL,
            aadhaar_no TEXT,
            bank_account_no TEXT,
            ifsc_code TEXT,
            bank_name TEXT,
            bank_branch TEXT,
            village TEXT NOT NULL,
            post_office TEXT NOT NULL,
            district TEXT NOT NULL,
            state TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Safely migrate existing students table to support ACTIVE / LEFT SCHOOL status
    existing_cols = [r[1] for r in cursor.execute("PRAGMA table_info(students)").fetchall()]
    if "status" not in existing_cols:
        cursor.execute("ALTER TABLE students ADD COLUMN status TEXT NOT NULL DEFAULT 'ACTIVE'")
    if "left_date" not in existing_cols:
        cursor.execute("ALTER TABLE students ADD COLUMN left_date DATE")
    if "tc_remarks" not in existing_cols:
        cursor.execute("ALTER TABLE students ADD COLUMN tc_remarks TEXT")

    # 2. Fees Collection Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS fee_collections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            fee_category TEXT NOT NULL,
            fee_reason TEXT NOT NULL,
            amount REAL NOT NULL,
            payment_date DATE NOT NULL,
            receipt_no TEXT,
            remarks TEXT,
            FOREIGN KEY (student_id) REFERENCES students (id)
        )
    """)

    # 3. Welfare & Distribution Table (Dress, Book, Cycle, School Uniform, School Bag)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS welfare_distributions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'DELIVERED',
            delivery_date DATE NOT NULL,
            details TEXT,
            UNIQUE(student_id, item_name),
            FOREIGN KEY (student_id) REFERENCES students (id)
        )
    """)

    # 4. Exam Marks Table (Unit Test 1, Half Yearly, Unit Test 2, Annual Examination)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS exam_marks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            exam_name TEXT NOT NULL,
            subject_name TEXT NOT NULL,
            marks_obtained REAL NOT NULL,
            max_marks REAL NOT NULL DEFAULT 100.0,
            UNIQUE(student_id, exam_name, subject_name),
            FOREIGN KEY (student_id) REFERENCES students (id)
        )
    """)

    conn.commit()
    conn.close()
    run_auto_monthly_backup(force_refresh=False)

def to_upper(val: str | None) -> str:
    return val.strip().upper() if val else ""

def update_student(student_id: int, data: dict):
    conn = get_db()
    status_val = to_upper(data.get("status", "ACTIVE")) or "ACTIVE"
    left_date_val = str(data["left_date"]) if status_val == "LEFT SCHOOL" and data.get("left_date") else None
    tc_remarks_val = to_upper(data.get("tc_remarks", "")) if status_val == "LEFT SCHOOL" else ""

    conn.execute(
        """
        UPDATE students
        SET reg_no = ?,
            admission_date = ?,
            student_name = ?,
            class_name = ?,
            father_name = ?,
            mother_name = ?,
            dob = ?,
            gender = ?,
            caste = ?,
            mobile_no = ?,
            aadhaar_no = ?,
            bank_account_no = ?,
            ifsc_code = ?,
            bank_name = ?,
            bank_branch = ?,
            village = ?,
            post_office = ?,
            district = ?,
            state = ?,
            status = ?,
            left_date = ?,
            tc_remarks = ?
        WHERE id = ?
        """,
        (
            to_upper(data["reg_no"]),
            str(data["admission_date"]),
            to_upper(data["student_name"]),
            to_upper(data["class_name"]),
            to_upper(data["father_name"]),
            to_upper(data["mother_name"]),
            str(data["dob"]),
            to_upper(data["gender"]),
            to_upper(data["caste"]),
            data["mobile_no"].strip(),
            data["aadhaar_no"].strip(),
            data["bank_account_no"].strip(),
            to_upper(data["ifsc_code"]),
            to_upper(data["bank_name"]),
            to_upper(data["bank_branch"]),
            to_upper(data["village"]),
            to_upper(data["post_office"]),
            to_upper(data["district"]),
            to_upper(data["state"]),
            status_val,
            left_date_val,
            tc_remarks_val,
            student_id,
        ),
    )
    conn.commit()
    conn.close()
    run_auto_monthly_backup(force_refresh=True)

def delete_student(student_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM fee_collections WHERE student_id = ?", (student_id,))
    cursor.execute("DELETE FROM welfare_distributions WHERE student_id = ?", (student_id,))
    cursor.execute("DELETE FROM exam_marks WHERE student_id = ?", (student_id,))
    cursor.execute("DELETE FROM students WHERE id = ?", (student_id,))
    conn.commit()
    conn.close()
    run_auto_monthly_backup(force_refresh=True)

def generate_next_reg_no() -> str:
    year = date.today().year
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM students")
    count = (cursor.fetchone()[0] or 0) + 1
    conn.close()
    return f"KHSS-{year}-{count:04d}"


def trigger_browser_print():
    components.html(
        """
        <script>
            window.parent.focus();
            window.parent.print();
        </script>
        """,
        height=0,
        width=0,
    )


def mask_sensitive(val: str, visible_end: int = 4) -> str:
    if not val:
        return "-"
    s = str(val).strip()
    if len(s) <= visible_end:
        return s
    return ("X" * (len(s) - visible_end)) + s[-visible_end:]


def calculate_grade(percentage: float) -> str:
    if percentage >= 90:
        return "A+ (Star)"
    if percentage >= 75:
        return "A (Distinction)"
    if percentage >= 60:
        return "B (1st Div)"
    if percentage >= 45:
        return "C (2nd Div)"
    if percentage >= 30:
        return "D (3rd Div)"
    return "F (Fail)"

def export_class_list_excel(class_label: str, status_label: str, rows: list[dict]) -> bytes:
    output = io.BytesIO()
    issue_date_str = date.today().strftime("%d-%m-%Y")

    meta_df = pd.DataFrame([
        {"Field": "School Name", "Value": SCHOOL_NAME},
        {"Field": "Address", "Value": SCHOOL_ADDRESS},
        {"Field": "Class Filter", "Value": class_label},
        {"Field": "Enrollment Status", "Value": status_label},
        {"Field": "Total Students", "Value": str(len(rows))},
        {"Field": "Generated On", "Value": issue_date_str},
    ])

    data_df = pd.DataFrame(rows)

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        meta_df.to_excel(writer, sheet_name="Register_Summary", index=False)
        data_df.to_excel(writer, sheet_name="Class_Student_List", index=False)

        ws_list = writer.sheets["Class_Student_List"]
        footer_row = len(data_df) + 4
        ws_list.cell(row=footer_row, column=1, value=f"Date: {issue_date_str}")
        ws_list.cell(
            row=footer_row,
            column=max(3, len(data_df.columns)),
            value="Seal and Signature of the Principal",
        )

        for ws_name in writer.sheets:
            ws = writer.sheets[ws_name]
            for col in ws.columns:
                max_len = max((len(str(c.value or "")) for c in col), default=12)
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 38)
    return output.getvalue()

def export_master_excel() -> bytes:
    conn = get_db()
    df_students = pd.read_sql_query("SELECT * FROM students ORDER BY class_name, student_name", conn)
    df_fees = pd.read_sql_query(
        """
        SELECT f.id AS "Receipt ID", s.reg_no AS "Reg No", s.student_name AS "Student Name",
               s.class_name AS "Class", f.fee_category AS "Category", f.fee_reason AS "Reason",
               f.amount AS "Amount (Rs.)", f.payment_date AS "Payment Date",
               COALESCE(f.receipt_no, '-') AS "Receipt No", COALESCE(f.remarks, '-') AS "Remarks"
        FROM fee_collections f
        JOIN students s ON s.id = f.student_id
        ORDER BY f.payment_date DESC
        """,
        conn,
    )
    df_welfare = pd.read_sql_query(
        """
        SELECT s.reg_no AS "Reg No", s.student_name AS "Student Name", s.class_name AS "Class",
               w.item_name AS "Item", w.status AS "Status", w.delivery_date AS "Delivery Date",
               COALESCE(w.details, '-') AS "Details"
        FROM welfare_distributions w
        JOIN students s ON s.id = w.student_id
        ORDER BY s.class_name, s.student_name, w.item_name
        """,
        conn,
    )
    df_marks = pd.read_sql_query(
        """
        SELECT s.reg_no AS "Reg No", s.student_name AS "Student Name", s.class_name AS "Class",
               m.exam_name AS "Exam", m.subject_name AS "Subject",
               m.marks_obtained AS "Marks Obtained", m.max_marks AS "Max Marks"
        FROM exam_marks m
        JOIN students s ON s.id = m.student_id
        ORDER BY s.class_name, s.student_name, m.exam_name
        """,
        conn,
    )
    conn.close()

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_students.to_excel(writer, sheet_name="Admissions_Students", index=False)
        df_fees.to_excel(writer, sheet_name="Fees_Collection", index=False)
        df_welfare.to_excel(writer, sheet_name="Welfare_Deliveries", index=False)
        df_marks.to_excel(writer, sheet_name="Exam_Marks", index=False)
    return output.getvalue()


def export_marksheet_excel(student: dict, exam_name: str, marks_df: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    total_obt = float(marks_df["Marks Obtained"].sum()) if not marks_df.empty else 0.0
    total_max = float(marks_df["Max Marks"].sum()) if not marks_df.empty else 0.0
    pct = round((total_obt / total_max) * 100, 2) if total_max > 0 else 0.0
    grade = calculate_grade(pct)
    issue_date_str = date.today().strftime("%d-%m-%Y")

    header_df = pd.DataFrame([
        {"Field": "School Name", "Value": SCHOOL_NAME},
        {"Field": "Address", "Value": SCHOOL_ADDRESS},
        {"Field": "Examination", "Value": exam_name},
        {"Field": "Registration No", "Value": student["reg_no"]},
        {"Field": "Student Name", "Value": student["student_name"]},
        {"Field": "Class", "Value": student["class_name"]},
        {"Field": "Father's Name", "Value": student["father_name"]},
        {"Field": "Mother's Name", "Value": student["mother_name"]},
        {"Field": "Date of Birth", "Value": str(student["dob"])},
        {"Field": "Total Marks", "Value": f"{total_obt:.2f} / {total_max:.2f}"},
        {"Field": "Percentage", "Value": f"{pct:.2f}%"},
        {"Field": "Grade / Result", "Value": grade},
        {"Field": "Date of Issue", "Value": issue_date_str},
    ])

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        header_df.to_excel(writer, sheet_name="Student_Info", index=False)
        marks_df.to_excel(writer, sheet_name="Marksheet", index=False)

        ws_marks = writer.sheets["Marksheet"]
        footer_row = len(marks_df) + 5
        ws_marks.cell(row=footer_row, column=1, value=f"Date: {issue_date_str}")
        ws_marks.cell(
            row=footer_row,
            column=max(3, len(marks_df.columns)),
            value="Seal and Signature of the Principal",
        )

        for ws_name in writer.sheets:
            ws = writer.sheets[ws_name]
            for col in ws.columns:
                max_len = max((len(str(c.value or "")) for c in col), default=12)
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 42)
    return output.getvalue()
    
# Initialize DB and session state
init_db()
if "school_admin_unlocked" not in st.session_state:
    st.session_state["school_admin_unlocked"] = False

# Print-friendly CSS
st.markdown(
    """
    <style>
    @media print {
        header[data-testid="stHeader"],
        div[data-testid="stToolbar"],
        div[data-testid="stDecoration"],
        div[data-testid="stStatusWidget"],
        section[data-testid="stSidebar"],
        button,
        div[data-testid="stDownloadButton"],
        div[data-testid="stExpander"] {
            display: none !important;
        }
        .block-container {
            padding-top: 0.4rem !important;
            max-width: 100% !important;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# School Banner Header
st.markdown(
    f"""
    <div style="background: linear-gradient(90deg, #1b4332, #2d6a4f); padding: 18px 24px; border-radius: 12px; color: white; margin-bottom: 16px;">
        <h2 style="margin: 0; color: white;">🏫 {SCHOOL_NAME}</h2>
        <p style="margin: 4px 0 0 0; font-size: 15px; opacity: 0.95;">📍 {SCHOOL_ADDRESS}</p>
        <p style="margin: 4px 0 0 0; font-size: 13px; opacity: 0.85;">Classes 6 AM to 10 AM &amp; Classes 6 BM to 10 BM — Admission, Fees, Welfare &amp; Examination Portal</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# Top Summary Metrics
conn_stat = get_db()
cur_stat = conn_stat.cursor()
cur_stat.execute("SELECT COUNT(*) FROM students WHERE COALESCE(status, 'ACTIVE') = 'ACTIVE'")
total_students_count = cur_stat.fetchone()[0] or 0
cur_stat.execute("SELECT SUM(amount) FROM fee_collections")
total_fees_collected = cur_stat.fetchone()[0] or 0.0
cur_stat.execute("SELECT COUNT(*) FROM welfare_distributions WHERE status = 'DELIVERED'")
total_items_delivered = cur_stat.fetchone()[0] or 0
cur_stat.execute("SELECT COUNT(DISTINCT student_id || '-' || exam_name) FROM exam_marks")
total_marksheets_count = cur_stat.fetchone()[0] or 0
conn_stat.close()

k1, k2, k3, k4 = st.columns(4)
k1.metric("Total Registered Students", f"{total_students_count}")
k2.metric("Total Fees Collected", f"Rs. {total_fees_collected:,.2f}")
k3.metric("Welfare Items Delivered", f"{total_items_delivered}")
k4.metric("Exam Marksheets Recorded", f"{total_marksheets_count}")

st.divider()

# Navigation Mode: Public Admission Registration vs Password-Protected Admin Modules
mode_tab_public, mode_tab_admin = st.tabs([
    "📝 Admission Registration (Public Access)",
    "🔐 Office & Admin Modules (Fees, Dress, Books, Cycle, Uniform, Bag & Marksheets)",
])

# ==============================================================================
# TAB 1: PUBLIC ADMISSION REGISTRATION (OPEN TO ALL)
# ==============================================================================
with mode_tab_public:
    st.subheader("📝 Student Admission Registration Form")
    st.info(
        "This Admission Registration section is open to all students, parents, and staff."
        "Please fill in all details accurately. Request you to use only CAPITAL letters."
    )

    suggested_reg_no = generate_next_reg_no()

    with st.form("public_admission_form", clear_on_submit=True):
        st.markdown("#### 1. Academic & Basic Details")
        r1c1, r1c2, r1c3 = st.columns(3)
        with r1c1:
            reg_no = st.text_input("Registration / Admission No. *", value=suggested_reg_no)
        with r1c2:
            admission_date = st.date_input("Admission Date *", value=date.today())
        with r1c3:
            class_name = st.selectbox("Class *", CLASSES_LIST)

        r2c1, r2c2, r2c3 = st.columns(3)
        with r2c1:
            student_name = st.text_input("Name of the Student *")
        with r2c2:
            father_name = st.text_input("Father's Name *")
        with r2c3:
            mother_name = st.text_input("Mother's Name *")

        r3c1, r3c2, r3c3, r3c4 = st.columns(4)
        with r3c1:
            dob = st.date_input(
                "Date of Birth *",
                value=date(2013, 1, 1),
                min_value=date(1998, 1, 1),
                max_value=date.today(),
            )
        with r3c2:
            gender = st.selectbox("Gender *", GENDER_OPTIONS)
        with r3c3:
            caste = st.selectbox("Caste *", CASTE_OPTIONS)
        with r3c4:
            mobile_no = st.text_input("Mobile Number *", max_chars=10, placeholder="10-digit mobile no.")

        st.markdown("#### 2. Identity & Bank Details")
        b1c1, b1c2, b1c3, b1c4, b1c5 = st.columns(5)
        with b1c1:
            aadhaar_no = st.text_input("Aadhaar Number", max_chars=12, placeholder="12-digit Aadhaar")
        with b1c2:
            bank_account_no = st.text_input("Bank Account Number")
        with b1c3:
            ifsc_code = st.text_input("IFSC Code", placeholder="e.g., SBIN0001234")
        with b1c4:
            bank_name = st.text_input("Bank Name", placeholder="e.g., State Bank of India")
        with b1c5:
            bank_branch = st.text_input("Bank Branch", placeholder="e.g., Nagrijuli")

        st.markdown("#### 3. Permanent Address Details")
        a1c1, a1c2, a1c3, a1c4 = st.columns(4)
        with a1c1:
            village = st.text_input("Village *")
        with a1c2:
            post_office = st.text_input("Post Office (PO) *", value="Nagrijuli")
        with a1c3:
            district = st.text_input("District *", value="Tamulpur")
        with a1c4:
            state = st.text_input("State *", value="Assam")

        submit_admission = st.form_submit_button(
            "✅ Submit Admission Registration",
            type="primary",
            use_container_width=True,
        )

        if submit_admission:
            if (
                not reg_no.strip()
                or not student_name.strip()
                or not father_name.strip()
                or not mother_name.strip()
                or not mobile_no.strip()
                or not village.strip()
                or not post_office.strip()
                or not district.strip()
                or not state.strip()
            ):
                st.error("Please fill in all required (*) fields before submitting.")
            else:
                try:
                    conn = get_db()
                    conn.execute(
                        """
                        INSERT INTO students (
                            reg_no, admission_date, student_name, class_name,
                            father_name, mother_name, dob, gender, caste,
                            mobile_no, aadhaar_no, bank_account_no, ifsc_code,
                            bank_name, bank_branch, village, post_office, district, state
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            to_upper(reg_no),
                            str(admission_date),
                            to_upper(student_name),
                            to_upper(class_name),
                            to_upper(father_name),
                            to_upper(mother_name),
                            str(dob),
                            to_upper(gender),
                            to_upper(caste),
                            mobile_no.strip(),
                            aadhaar_no.strip(),
                            bank_account_no.strip(),
                            to_upper(ifsc_code),
                            to_upper(bank_name),
                            to_upper(bank_branch),
                            to_upper(village),
                            to_upper(post_office),
                            to_upper(district),
                            to_upper(state),
                        ),
                    )
                    conn.commit()
                    conn.close()
                    run_auto_monthly_backup(force_refresh=True)
                    st.session_state["last_registered_student"] = {
                        "reg_no": to_upper(reg_no),
                        "admission_date": str(admission_date),
                        "student_name": to_upper(student_name),
                        "class_name": to_upper(class_name),
                        "father_name": to_upper(father_name),
                        "mother_name": to_upper(mother_name),
                        "dob": str(dob),
                        "gender": to_upper(gender),
                        "caste": to_upper(caste),
                        "mobile_no": mobile_no.strip(),
                        "village": to_upper(village),
                        "post_office": to_upper(post_office),
                        "district": to_upper(district),
                        "state": to_upper(state),
                    }
                    st.success(
                        f"Admission registered successfully! Registration No: **{reg_no.strip().upper()}**"
                    )
                except sqlite3.IntegrityError:
                    st.error(
                        f"Registration No. `{reg_no.strip().upper()}` already exists. Please use a unique Registration No."
                    )

    # Show printable acknowledgement slip for the latest registration
    if "last_registered_student" in st.session_state:
        rec = st.session_state["last_registered_student"]
        with st.container(border=True):
            slip_col1, slip_col2 = st.columns([5, 1])
            with slip_col1:
                st.markdown(f"### 🧾 Admission Acknowledgement Slip — {SCHOOL_NAME}")
                st.caption(SCHOOL_ADDRESS)
            with slip_col2:
                if st.button("🖨️ Print Slip", use_container_width=True):
                    trigger_browser_print()

            slip_df = pd.DataFrame([
                {"Field": "Registration No.", "Details": rec["reg_no"]},
                {"Field": "Admission Date", "Details": rec["admission_date"]},
                {"Field": "Student Name", "Details": rec["student_name"]},
                {"Field": "Class", "Details": rec["class_name"]},
                {"Field": "Father's Name", "Details": rec["father_name"]},
                {"Field": "Mother's Name", "Details": rec["mother_name"]},
                {"Field": "Date of Birth / Gender / Caste", "Details": f"{rec['dob']} | {rec['gender']} | {rec['caste']}"},
                {"Field": "Mobile Number", "Details": rec["mobile_no"]},
                {"Field": "Address", "Details": f"Vill: {rec['village']}, PO: {rec['post_office']}, Dist: {rec['district']}, {rec['state']}"},
            ])
            st.table(slip_df)


# ==============================================================================
# TAB 2: PASSWORD-PROTECTED ADMIN MODULES
# ==============================================================================
with mode_tab_admin:
    if not st.session_state["school_admin_unlocked"]:
        st.warning(
            "🔒 **Restricted Office Area:** Fees Collection, Dress Delivery, Book Issue, "
            "Cycle Delivery, School Uniform, School Bag, Student Records & Exam Marksheets require Admin Password."
        )
        with st.form("school_admin_login", clear_on_submit=True):
            pwd_input = st.text_input("Enter School Admin Password", type="password")
            if st.form_submit_button("🔓 Unlock Office & Admin Features", type="primary"):
                if hmac.compare_digest(pwd_input, get_admin_password()):
                    st.session_state["school_admin_unlocked"] = True
                    st.success("Admin access granted.")
                    st.rerun()
                else:
                    st.error("Invalid password.")
    else:
        admin_hdr_l, admin_hdr_r = st.columns([6, 1])
        with admin_hdr_l:
            st.success("🔓 Office & Admin Mode Unlocked")
        with admin_hdr_r:
            if st.button("🔒 Lock Admin", use_container_width=True):
                st.session_state["school_admin_unlocked"] = False
                st.rerun()

        # Load students once for all admin modules
        # Load students once for all admin modules
        conn_adm = get_db()
        all_students = [
            dict(r)
            for r in conn_adm.execute(
                "SELECT * FROM students ORDER BY class_name ASC, student_name ASC"
            ).fetchall()
        ]
        conn_adm.close()

        active_students = [s for s in all_students if (s.get("status") or "ACTIVE") == "ACTIVE"]
        student_lookup = {
            f"{s['reg_no']} | {s['student_name']} ({s['class_name']})": s
            for s in active_students
        }
        all_student_lookup = {
            f"{s['reg_no']} | {s['student_name']} ({s['class_name']}) [{s.get('status') or 'ACTIVE'}]": s
            for s in all_students
        }

        (
            sub_dir,
            sub_fees,
            sub_welfare,
            sub_exams,
            sub_backup,
        ) = st.tabs([
            "👥 Students Directory (830 Capacity)",
            "💰 Fees Collection",
            "🎒 Dress, Book, Cycle, Uniform & Bag",
            "📊 Exam Results & Marksheets (4 Exams)",
            "💾 Monthly Backup & Excel Export",
        ])

        # ----------------------------------------------------------------------
        # ADMIN SUB-TAB 1: STUDENTS DIRECTORY & CLASS FILTER
        # ----------------------------------------------------------------------
        with sub_dir:
            st.subheader("👥 Registered Students Directory")
            f_col1, f_col2, f_col3, f_col4 = st.columns([1.5, 1.8, 2, 1.5])
            with f_col1:
                status_filter = st.selectbox("Enrollment Status", ["ACTIVE", "LEFT SCHOOL", "All Students"])
            with f_col2:
                class_filter = st.selectbox("Filter by Class", ["All Classes"] + CLASSES_LIST)
            with f_col3:
                search_query = st.text_input("Search by Student Name, Reg No, or Mobile")
            with f_col4:
                show_full_sensitive = st.checkbox("Show Full Aadhaar & Bank A/C", value=False)

            filtered_students = all_students
            if status_filter != "All Students":
                filtered_students = [
                    s for s in filtered_students if (s.get("status") or "ACTIVE") == status_filter
                ]
            if class_filter != "All Classes":
                filtered_students = [s for s in filtered_students if s["class_name"] == class_filter]
            if search_query.strip():
                q = search_query.strip().lower()
                filtered_students = [
                    s
                    for s in filtered_students
                    if q in s["student_name"].lower()
                    or q in s["reg_no"].lower()
                    or q in (s["mobile_no"] or "").lower()
                ]

            active_total = sum(1 for s in all_students if (s.get("status") or "ACTIVE") == "ACTIVE")
            left_total = sum(1 for s in all_students if (s.get("status") or "ACTIVE") == "LEFT SCHOOL")
            st.caption(
                f"Showing **{len(filtered_students)}** students  |  "
                f"Active: **{active_total}**  |  Left School: **{left_total}**"
            )

            if filtered_students:
                pr_col1, pr_col2, pr_col3 = st.columns([1.4, 1.8, 2.8])
                with pr_col1:
                    if st.button("🖨️ Print Class List", use_container_width=True, key="btn_print_class_list"):
                        trigger_browser_print()

                full_class_rows = [
                    {
                        "Sl No": idx + 1,
                        "Status": s.get("status") or "ACTIVE",
                        "Reg No": s["reg_no"],
                        "Admission Date": s["admission_date"],
                        "Student Name": s["student_name"],
                        "Class": s["class_name"],
                        "Father's Name": s["father_name"],
                        "Mother's Name": s["mother_name"],
                        "DOB": s["dob"],
                        "Gender": s["gender"],
                        "Caste": s["caste"],
                        "Mobile": s["mobile_no"],
                        "Aadhaar No": s["aadhaar_no"] if show_full_sensitive else mask_sensitive(s["aadhaar_no"]),
                        "Bank A/C": s["bank_account_no"] if show_full_sensitive else mask_sensitive(s["bank_account_no"]),
                        "IFSC": s["ifsc_code"] or "-",
                        "Bank Name": s["bank_name"] or "-",
                        "Bank Branch": s["bank_branch"] or "-",
                        "Village": s["village"],
                        "PO": s["post_office"],
                        "District": s["district"],
                        "State": s["state"],
                        "Left Date": s.get("left_date") or "-",
                        "TC / Leaving Remarks": s.get("tc_remarks") or "-",
                    }
                    for idx, s in enumerate(filtered_students)
                ]

                with pr_col2:
                    safe_cls = "".join(c if c.isalnum() else "_" for c in class_filter)
                    safe_st = "".join(c if c.isalnum() else "_" for c in status_filter)
                    cls_excel = export_class_list_excel(class_filter, status_filter, full_class_rows)
                    st.download_button(
                        label="📊 Export Class List (.xlsx)",
                        data=cls_excel,
                        file_name=f"KHSS_{safe_cls}_{safe_st}_{date.today().strftime('%Y_%m_%d')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                        key="btn_dl_class_list_xlsx",
                    )

                with st.expander("📄 Printable Class Register Sheet (All Registered Details)", expanded=False):
                    st.markdown(f"### 🏫 {SCHOOL_NAME}")
                    st.caption(
                        f"{SCHOOL_ADDRESS} | **Class:** {class_filter} | "
                        f"**Status:** {status_filter} | **Total Students:** {len(full_class_rows)}"
                    )
                    st.table(pd.DataFrame(full_class_rows))
                    st.markdown(
                        f"""
                        <div style="display: flex; justify-content: space-between; align-items: flex-end; margin-top: 36px; padding-top: 10px;">
                            <div>
                                <strong>Date:</strong> {date.today().strftime('%d-%m-%Y')}
                            </div>
                            <div style="text-align: center;">
                                <div style="border-top: 1px solid #333; width: 240px; padding-top: 6px;">
                                    <strong>Seal and Signature of the Principal</strong><br>
                                    <span style="font-size: 13px;">{SCHOOL_NAME}</span>
                                </div>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                st.dataframe(pd.DataFrame(full_class_rows), use_container_width=True, hide_index=True)
            else:
                st.info("No students match the selected filter.")

            if all_students:
                st.divider()
                st.markdown("#### ✏️ Update Details, Mark 'Left School', or 🗑️ Delete Student")
                student_lookup_with_status = {
                    f"{s['reg_no']} | {s['student_name']} ({s['class_name']}) [{s.get('status') or 'ACTIVE'}]": s
                    for s in all_students
                }
                sel_edit_label = st.selectbox(
                    "Select Student",
                    list(student_lookup_with_status.keys()),
                    key="edit_del_student_select",
                )
                stu = student_lookup_with_status[sel_edit_label]
                curr_status = stu.get("status") or "ACTIVE"

                with st.form(f"edit_student_form_{stu['id']}"):
                    st.markdown("##### Enrollment Status & Transfer Certificate (TC) Details")
                    st_c1, st_c2, st_c3 = st.columns([1.2, 1.2, 2.6])
                    with st_c1:
                        u_status = st.selectbox(
                            "Enrollment Status *",
                            ["ACTIVE", "LEFT SCHOOL"],
                            index=0 if curr_status == "ACTIVE" else 1,
                        )
                    with st_c2:
                        default_left = (
                            datetime.strptime(str(stu["left_date"])[:10], "%Y-%m-%d").date()
                            if stu.get("left_date")
                            else date.today()
                        )
                        u_left_date = st.date_input("Date of Leaving (if Left School)", value=default_left)
                    with st_c3:
                        u_tc_remarks = st.text_input(
                            "TC No. / Reason for Leaving (stored in CAPITAL LETTERS)",
                            value=stu.get("tc_remarks") or "",
                            placeholder="e.g., TC NO. 45/2026 - SHIFTED TO ANOTHER SCHOOL",
                        )

                    st.markdown("##### Student Personal, Bank & Address Details")
                    u1, u2, u3 = st.columns(3)
                    with u1:
                        u_reg_no = st.text_input("Registration No. *", value=stu["reg_no"])
                        u_name = st.text_input("Student Name *", value=stu["student_name"])
                        u_father = st.text_input("Father's Name *", value=stu["father_name"])
                        u_dob = st.date_input(
                            "Date of Birth *",
                            value=datetime.strptime(str(stu["dob"])[:10], "%Y-%m-%d").date(),
                        )
                        u_mobile = st.text_input("Mobile Number *", value=stu["mobile_no"] or "")
                        u_ifsc = st.text_input("IFSC Code", value=stu["ifsc_code"] or "")
                    with u2:
                        u_adm_date = st.date_input(
                            "Admission Date *",
                            value=datetime.strptime(str(stu["admission_date"])[:10], "%Y-%m-%d").date(),
                        )
                        u_class = st.selectbox(
                            "Class *",
                            CLASSES_LIST,
                            index=CLASSES_LIST.index(stu["class_name"]) if stu["class_name"] in CLASSES_LIST else 0,
                        )
                        u_mother = st.text_input("Mother's Name *", value=stu["mother_name"])
                        u_gender = st.selectbox(
                            "Gender *",
                            GENDER_OPTIONS,
                            index=GENDER_OPTIONS.index(stu["gender"]) if stu["gender"] in GENDER_OPTIONS else 0,
                        )
                        u_aadhaar = st.text_input("Aadhaar Number", value=stu["aadhaar_no"] or "")
                        u_bank_name = st.text_input("Bank Name", value=stu["bank_name"] or "")
                    with u3:
                        u_caste = st.selectbox(
                            "Caste *",
                            CASTE_OPTIONS,
                            index=CASTE_OPTIONS.index(stu["caste"]) if stu["caste"] in CASTE_OPTIONS else 0,
                        )
                        u_bank_ac = st.text_input("Bank Account Number", value=stu["bank_account_no"] or "")
                        u_bank_branch = st.text_input("Bank Branch", value=stu["bank_branch"] or "")
                        u_village = st.text_input("Village *", value=stu["village"] or "")
                        u_po = st.text_input("Post Office (PO) *", value=stu["post_office"] or "")
                        u_dist = st.text_input("District *", value=stu["district"] or "")
                        u_state = st.text_input("State *", value=stu["state"] or "")

                    save_changes = st.form_submit_button("💾 Save Student Updates", type="primary", use_container_width=True)
                    if save_changes:
                        if not u_reg_no.strip() or not u_name.strip() or not u_father.strip() or not u_mother.strip() or not u_mobile.strip():
                            st.error("Please keep all required (*) fields filled.")
                        else:
                            try:
                                update_student(
                                    stu["id"],
                                    {
                                        "reg_no": u_reg_no,
                                        "admission_date": u_adm_date,
                                        "student_name": u_name,
                                        "class_name": u_class,
                                        "father_name": u_father,
                                        "mother_name": u_mother,
                                        "dob": u_dob,
                                        "gender": u_gender,
                                        "caste": u_caste,
                                        "mobile_no": u_mobile,
                                        "aadhaar_no": u_aadhaar,
                                        "bank_account_no": u_bank_ac,
                                        "ifsc_code": u_ifsc,
                                        "bank_name": u_bank_name,
                                        "bank_branch": u_bank_branch,
                                        "village": u_village,
                                        "post_office": u_po,
                                        "district": u_dist,
                                        "state": u_state,
                                        "status": u_status,
                                        "left_date": u_left_date,
                                        "tc_remarks": u_tc_remarks,
                                    },
                                )
                                st.success(f"Updated record for **{to_upper(u_name)}** (Status: **{u_status}**).")
                                st.rerun()
                            except sqlite3.IntegrityError:
                                st.error("That Registration No. is already used by another student.")

                with st.expander(f"🗑️ Permanently Delete Student Record: {stu['student_name']} ({stu['reg_no']})", expanded=False):
                    st.warning(
                        "Use Permanent Delete only for duplicate or wrong entries. "
                        "If a student has left the school, set their Enrollment Status to 'LEFT SCHOOL' above so their fee and exam history stays preserved."
                    )
                    confirm_del = st.checkbox(
                        f"Confirm permanent deletion of {stu['student_name']} ({stu['reg_no']})",
                        key=f"confirm_del_{stu['id']}",
                    )
                    if st.button(
                        "🗑️ Permanently Delete Student",
                        type="secondary",
                        disabled=not confirm_del,
                        key=f"btn_del_{stu['id']}",
                    ):
                        delete_student(stu["id"])
                        st.success(f"Permanently deleted student record for **{stu['student_name']}**.")
                        st.rerun()

        # ----------------------------------------------------------------------
        # ADMIN SUB-TAB 2: FEES COLLECTION
        # ----------------------------------------------------------------------
        with sub_fees:
            st.subheader("💰 Student Fees Collection")
            if not student_lookup:
                st.info("No students registered yet. Register students in the Admission tab first.")
            else:
                fc_left, fc_right = st.columns([1.2, 1.8])
                with fc_left:
                    st.markdown("#### Record New Fee Payment")
                    with st.form("fee_collection_form", clear_on_submit=True):
                        sel_stu_fee = st.selectbox("Select Student *", list(student_lookup.keys()))
                        fee_cat = st.selectbox("Fee Category *", FEE_TYPES)
                        custom_reason = st.text_input(
                            "Fee Collection Reason / Description",
                            placeholder="Write specific reason (required if 'Other' selected)",
                        )
                        fee_amount = st.number_input("Amount Collected (Rs.) *", min_value=1.0, step=10.0, format="%.2f")
                        fee_date = st.date_input("Collection Date *", value=date.today())
                        receipt_no = st.text_input("Receipt / Voucher No.", placeholder="e.g., RCP-101")
                        fee_remarks = st.text_input("Remarks (Optional)")

                        if st.form_submit_button("💾 Save Fee Collection", type="primary", use_container_width=True):
                            final_reason = (
                                custom_reason.strip()
                                if custom_reason.strip()
                                else fee_cat
                            )
                            if fee_cat == "Other (Custom Reason)" and not custom_reason.strip():
                                st.error("Please write the fee collection reason when selecting 'Other (Custom Reason)'.")
                            else:
                                stu_obj = student_lookup[sel_stu_fee]
                                conn = get_db()
                                conn.execute(
                                    """
                                    INSERT INTO fee_collections (
                                        student_id, fee_category, fee_reason, amount, payment_date, receipt_no, remarks
                                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                                    """,
                                    (
                                        stu_obj["id"],
                                        fee_cat,
                                        final_reason,
                                        float(fee_amount),
                                        str(fee_date),
                                        receipt_no.strip(),
                                        fee_remarks.strip(),
                                    ),
                                )
                                conn.commit()
                                conn.close()
                                run_auto_monthly_backup(force_refresh=True)
                                st.success(f"Recorded Rs. {fee_amount:.2f} for {stu_obj['student_name']} ({final_reason}).")
                                st.rerun()

                with fc_right:
                    st.markdown("#### Recent Fee Receipts & Category Summary")
                    conn = get_db()
                    cat_summary = pd.read_sql_query(
                        """
                        SELECT fee_category AS "Fee Category",
                               COUNT(*) AS "Transactions",
                               ROUND(SUM(amount), 2) AS "Total Collected (Rs.)"
                        FROM fee_collections
                        GROUP BY fee_category
                        ORDER BY SUM(amount) DESC
                        """,
                        conn,
                    )
                    recent_fees = pd.read_sql_query(
                        """
                        SELECT f.payment_date AS "Date",
                               COALESCE(NULLIF(f.receipt_no, ''), '#R-' || f.id) AS "Receipt",
                               s.reg_no AS "Reg No",
                               s.student_name AS "Student Name",
                               s.class_name AS "Class",
                               f.fee_category AS "Category",
                               f.fee_reason AS "Reason",
                               f.amount AS "Amount (Rs.)"
                        FROM fee_collections f
                        JOIN students s ON s.id = f.student_id
                        ORDER BY f.payment_date DESC, f.id DESC
                        LIMIT 100
                        """,
                        conn,
                    )
                    conn.close()

                    if not cat_summary.empty:
                        st.dataframe(cat_summary, use_container_width=True, hide_index=True)
                    if not recent_fees.empty:
                        st.dataframe(recent_fees, use_container_width=True, hide_index=True)
                    else:
                        st.info("No fee collections recorded yet.")

        # ----------------------------------------------------------------------
        # ADMIN SUB-TAB 3: DRESS DELIVERY, BOOK ISSUE, CYCLE, UNIFORM & SCHOOL BAG
        # ----------------------------------------------------------------------
        with sub_welfare:
            st.subheader("🎒 Welfare & Items Distribution (Dress, Book, Cycle, Uniform & School Bag)")
            if not student_lookup:
                st.info("No students registered yet.")
            else:
                w_left, w_right = st.columns([1.1, 1.9])
                with w_left:
                    st.markdown("#### Record Item Delivery / Issue")
                    with st.form("welfare_delivery_form", clear_on_submit=True):
                        sel_stu_w = st.selectbox("Select Student *", list(student_lookup.keys()), key="w_stu")
                        item_name = st.selectbox("Item *", WELFARE_ITEMS)
                        delivery_status = st.selectbox("Status *", ["DELIVERED", "PENDING"])
                        delivery_date = st.date_input("Delivery / Issue Date *", value=date.today())
                        item_details = st.text_input(
                            "Details (Size / Book Set / Cycle Frame No. / Remarks)",
                            placeholder="e.g., Size M / Full Textbook Set / Hero Cycle #123",
                        )

                        if st.form_submit_button("✅ Save Item Record", type="primary", use_container_width=True):
                            stu_obj = student_lookup[sel_stu_w]
                            conn = get_db()
                            conn.execute(
                                """
                                INSERT INTO welfare_distributions (student_id, item_name, status, delivery_date, details)
                                VALUES (?, ?, ?, ?, ?)
                                ON CONFLICT(student_id, item_name)
                                DO UPDATE SET
                                    status = excluded.status,
                                    delivery_date = excluded.delivery_date,
                                    details = excluded.details
                                """,
                                (
                                    stu_obj["id"],
                                    item_name,
                                    delivery_status,
                                    str(delivery_date),
                                    item_details.strip(),
                                ),
                            )
                            conn.commit()
                            conn.close()
                            run_auto_monthly_backup(force_refresh=True)
                            st.success(f"{item_name} ({delivery_status}) updated for {stu_obj['student_name']}.")
                            st.rerun()

                with w_right:
                    st.markdown("#### Student-Wise Delivery Matrix")
                    w_class_filter = st.selectbox(
                        "Filter Matrix by Class",
                        ["All Classes"] + CLASSES_LIST,
                        key="w_cls_filter",
                    )
                    conn = get_db()
                    w_records = conn.execute("SELECT * FROM welfare_distributions").fetchall()
                    conn.close()

                    w_map = {}
                    for wr in w_records:
                        w_map[(wr["student_id"], wr["item_name"])] = f"{wr['status']} ({wr['delivery_date']})"

                    matrix_students = all_students
                    if w_class_filter != "All Classes":
                        matrix_students = [s for s in matrix_students if s["class_name"] == w_class_filter]

                    matrix_rows = []
                    for s in matrix_students:
                        row_dict = {
                            "Reg No": s["reg_no"],
                            "Student Name": s["student_name"],
                            "Class": s["class_name"],
                        }
                        for item in WELFARE_ITEMS:
                            row_dict[item] = w_map.get((s["id"], item), "NOT ISSUED")
                        matrix_rows.append(row_dict)

                    if matrix_rows:
                        st.dataframe(pd.DataFrame(matrix_rows), use_container_width=True, hide_index=True)

        # ----------------------------------------------------------------------
        # ADMIN SUB-TAB 4: EXAM RESULTS & MARKSHEETS (4 EXAMS)
        # ----------------------------------------------------------------------
        with sub_exams:
            st.subheader("📊 Examination Results & Printable Marksheets")
            if not student_lookup:
                st.info("No students registered yet.")
            else:
                ex_mode = st.radio(
                    "Choose Action",
                    ["✍️ Enter / Update Student Marks", "📄 View, Print & Export Student Marksheet"],
                    horizontal=True,
                )

                if ex_mode == "✍️ Enter / Update Student Marks":
                    e_col1, e_col2 = st.columns(2)
                    with e_col1:
                        sel_stu_exam = st.selectbox("Select Student", list(student_lookup.keys()), key="ex_stu_entry")
                    with e_col2:
                        sel_exam_name = st.selectbox("Select Examination", EXAM_NAMES, key="ex_name_entry")

                    stu_obj = student_lookup[sel_stu_exam]
                    conn = get_db()
                    existing_marks = {
                        r["subject_name"]: (r["marks_obtained"], r["max_marks"])
                        for r in conn.execute(
                            "SELECT subject_name, marks_obtained, max_marks FROM exam_marks WHERE student_id = ? AND exam_name = ?",
                            (stu_obj["id"], sel_exam_name),
                        ).fetchall()
                    }
                    conn.close()

                    with st.form("marks_entry_form"):
                        st.markdown(f"**Entering Marks for:** {stu_obj['student_name']} ({stu_obj['class_name']}) — **{sel_exam_name}**")
                        subject_inputs = []
                        for idx, subj in enumerate(DEFAULT_SUBJECTS):
                            def_obt, def_max = existing_marks.get(subj, (0.0, 100.0))
                            sc1, sc2, sc3 = st.columns([3, 1.5, 1.5])
                            with sc1:
                                s_name = st.text_input(f"Subject {idx + 1}", value=subj, key=f"subj_n_{idx}")
                            with sc2:
                                s_obt = st.number_input(
                                    "Marks Obtained",
                                    min_value=0.0,
                                    max_value=500.0,
                                    value=float(def_obt),
                                    step=0.5,
                                    key=f"subj_obt_{idx}",
                                )
                            with sc3:
                                s_max = st.number_input(
                                    "Max Marks",
                                    min_value=1.0,
                                    max_value=500.0,
                                    value=float(def_max),
                                    step=5.0,
                                    key=f"subj_max_{idx}",
                                )
                            subject_inputs.append((s_name, s_obt, s_max))

                        if st.form_submit_button("💾 Save Examination Marks", type="primary", use_container_width=True):
                            conn = get_db()
                            for s_name, s_obt, s_max in subject_inputs:
                                if s_name.strip():
                                    conn.execute(
                                        """
                                        INSERT INTO exam_marks (student_id, exam_name, subject_name, marks_obtained, max_marks)
                                        VALUES (?, ?, ?, ?, ?)
                                        ON CONFLICT(student_id, exam_name, subject_name)
                                        DO UPDATE SET
                                            marks_obtained = excluded.marks_obtained,
                                            max_marks = excluded.max_marks
                                        """,
                                        (stu_obj["id"], sel_exam_name, s_name.strip(), float(s_obt), float(s_max)),
                                    )
                            conn.commit()
                            conn.close()
                            run_auto_monthly_backup(force_refresh=True)
                            st.success(f"Marks saved for {stu_obj['student_name']} ({sel_exam_name}).")

                else:
                    v_col1, v_col2 = st.columns(2)
                    with v_col1:
                        sel_stu_view = st.selectbox("Select Student", list(student_lookup.keys()), key="ex_stu_view")
                    with v_col2:
                        sel_exam_view = st.selectbox(
                            "Select Examination",
                            EXAM_NAMES + ["All 4 Exams Consolidated"],
                            key="ex_name_view",
                        )

                    stu_obj = student_lookup[sel_stu_view]
                    conn = get_db()
                    if sel_exam_view == "All 4 Exams Consolidated":
                        rows = conn.execute(
                            """
                            SELECT exam_name AS "Examination",
                                   subject_name AS "Subject",
                                   marks_obtained AS "Marks Obtained",
                                   max_marks AS "Max Marks"
                            FROM exam_marks
                            WHERE student_id = ?
                            ORDER BY exam_name, id
                            """,
                            (stu_obj["id"],),
                        ).fetchall()
                    else:
                        rows = conn.execute(
                            """
                            SELECT subject_name AS "Subject",
                                   marks_obtained AS "Marks Obtained",
                                   max_marks AS "Max Marks"
                            FROM exam_marks
                            WHERE student_id = ? AND exam_name = ?
                            ORDER BY id
                            """,
                            (stu_obj["id"], sel_exam_view),
                        ).fetchall()
                    conn.close()

                    if not rows:
                        st.info(f"No marks recorded yet for {stu_obj['student_name']} in {sel_exam_view}.")
                    else:
                        marks_df = pd.DataFrame([dict(r) for r in rows])
                        marks_df["Percentage (%)"] = (
                            (marks_df["Marks Obtained"] / marks_df["Max Marks"]) * 100.0
                        ).round(2)

                        total_obt = float(marks_df["Marks Obtained"].sum())
                        total_max = float(marks_df["Max Marks"].sum())
                        overall_pct = round((total_obt / total_max) * 100.0, 2) if total_max > 0 else 0.0
                        grade_str = calculate_grade(overall_pct)

                        btn_p, btn_x = st.columns([1.2, 1.5])
                        with btn_p:
                            if st.button("🖨️ Print Marksheet", use_container_width=True):
                                trigger_browser_print()
                        with btn_x:
                            ms_excel = export_marksheet_excel(stu_obj, sel_exam_view, marks_df)
                            safe_stu = "".join(c if c.isalnum() else "_" for c in stu_obj["student_name"])
                            st.download_button(
                                label="📊 Export Marksheet (.xlsx)",
                                data=ms_excel,
                                file_name=f"Marksheet_{safe_stu}_{sel_exam_view.replace(' ', '_')}.xlsx",
                                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                use_container_width=True,
                            )

                        with st.container(border=True):
                            st.markdown(f"### 🏫 {SCHOOL_NAME}")
                            st.caption(f"{SCHOOL_ADDRESS} | **Official Progress Report: {sel_exam_view}**")
                            info_c1, info_c2 = st.columns(2)
                            with info_c1:
                                st.write(f"**Student Name:** {stu_obj['student_name']}")
                                st.write(f"**Registration No.:** {stu_obj['reg_no']}")
                                st.write(f"**Class:** {stu_obj['class_name']}")
                            with info_c2:
                                st.write(f"**Father's Name:** {stu_obj['father_name']}")
                                st.write(f"**Mother's Name:** {stu_obj['mother_name']}")
                                st.write(f"**Date of Birth:** {stu_obj['dob']}")

                            st.table(marks_df)

                            m1, m2, m3 = st.columns(3)
                            m1.metric("Grand Total", f"{total_obt:.2f} / {total_max:.2f}")
                            m2.metric("Overall Percentage", f"{overall_pct:.2f}%")
                            m3.metric("Division / Grade", grade_str)

                            st.markdown(
                                f"""
                                <div style="display: flex; justify-content: space-between; align-items: flex-end; margin-top: 48px; padding-top: 12px;">
                                    <div>
                                        <strong>Date:</strong> {date.today().strftime('%d-%m-%Y')}
                                    </div>
                                    <div style="text-align: center;">
                                        <div style="border-top: 1px solid #333; width: 240px; padding-top: 6px;">
                                            <strong>Seal and Signature of the Principal</strong><br>
                                            <span style="font-size: 13px;">{SCHOOL_NAME}</span>
                                        </div>
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )

        # ----------------------------------------------------------------------
        # ADMIN SUB-TAB 5: MONTHLY DATABASE BACKUP, RESTORE & EXCEL EXPORT
        # ----------------------------------------------------------------------
        with sub_backup:
            st.subheader("💾 Automatic Monthly Database Backup & Master Excel Export")
            month_tag = date.today().strftime("%Y_%m")
            monthly_db_path = os.path.join(BACKUP_DIR, f"khss_school_{month_tag}.db")
            st.info(
                f"Automatic monthly backup is active (`{monthly_db_path}`). "
                "Download the `.db` or `.xlsx` backup regularly to keep a permanent copy on your computer."
            )

            bk1, bk2, bk3 = st.columns(3)
            with bk1:
                if os.path.exists(monthly_db_path):
                    with open(monthly_db_path, "rb") as f_db:
                        st.download_button(
                            label=f"⬇️ Download {date.today().strftime('%B %Y')} DB (.db)",
                            data=f_db.read(),
                            file_name=f"KHSS_School_Backup_{month_tag}.db",
                            mime="application/octet-stream",
                            use_container_width=True,
                        )
            with bk2:
                master_xlsx = export_master_excel()
                st.download_button(
                    label="📊 Download Full School Master Excel (.xlsx)",
                    data=master_xlsx,
                    file_name=f"KHSS_School_Master_{date.today().strftime('%Y_%m_%d')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )
            with bk3:
                if st.button("🔄 Create Snapshot Now", use_container_width=True):
                    p = run_auto_monthly_backup(force_refresh=True)
                    st.success(f"Snapshot updated: {p}")

            st.divider()
            uploaded_school_db = st.file_uploader(
                "Restore School Database from a Saved .db Backup File",
                type=["db", "sqlite", "sqlite3"],
                key="school_db_restore",
            )
            if uploaded_school_db is not None:
                if st.button("⚠️ Restore Uploaded Database", type="primary"):
                    with open(DB_NAME, "wb") as out_f:
                        out_f.write(uploaded_school_db.getbuffer())
                    run_auto_monthly_backup(force_refresh=True)
                    st.success("School database restored successfully!")
                    st.rerun()
