from datetime import datetime
from werkzeug.utils import secure_filename
from flask import Flask, send_from_directory, request, render_template, redirect, url_for, session, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
import os
import requests
import time
import secrets
import re
import math
import html
from urllib.parse import urlsplit
from dotenv import load_dotenv
from authlib.integrations.flask_client import OAuth
if __package__:
    from .db import get_db_connection
else:
    from db import get_db_connection

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
load_dotenv(os.path.join(BASE_DIR, ".env"))
ADZUNA_APP_ID = os.getenv("ADZUNA_APP_ID")
ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

adzuna_cache = {}

app = Flask(__name__, template_folder=FRONTEND_DIR)
PROFILE_PHOTO_FOLDER = os.path.join(
    BASE_DIR, "backend", "static", "profile_photos"
)

app.config["PROFILE_PHOTO_FOLDER"] = PROFILE_PHOTO_FOLDER

os.makedirs(PROFILE_PHOTO_FOLDER, exist_ok=True)
app.secret_key = os.environ.get("FLASK_SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is missing from the .env file.")

oauth = OAuth(app)

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET")

google = None

if GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET:
    google = oauth.register(
        name="google",
        client_id=GOOGLE_CLIENT_ID,
        client_secret=GOOGLE_CLIENT_SECRET,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )

app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB per request


# Block form submissions that come from other websites (CSRF protection)
@app.before_request
def block_cross_site_posts():
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return None

    source = request.headers.get("Origin") or request.headers.get("Referer")

    if not source or urlsplit(source).netloc != request.host:
        return "Request blocked: it did not come from this website.", 403


@app.errorhandler(413)
def file_too_large(error):
    return "File is too large. The maximum size is 5 MB.", 413


def skill_matches(skills, text):
    # Whole-word match, so "java" does not match "javascript"
    text = text.lower()
    return [
        skill for skill in skills
        if re.search(r"(?<![\w+#])" + re.escape(skill) + r"(?![\w+#])", text)
    ]


def match_score_for(matched, skills):
    return round(len(matched) / len(skills) * 100) if skills else 0


def parse_salary(value):
    # Reads "50000", "Rs 50,000", "50k" or "5 LPA". A range uses its upper end.
    text = str(value or "").lower().replace(",", "")
    numbers = re.findall(r"\d+(?:\.\d+)?", text)

    if not numbers:
        return None

    amount = max(float(number) for number in numbers)

    if re.search(r"lpa|lakh|lac", text):
        amount *= 100000
    elif re.search(r"\d\s*k\b", text):
        amount *= 1000

    return amount


def interview_location_column(cursor):
    # The interviews table may call this column either name
    cursor.execute("SHOW COLUMNS FROM interviews LIKE 'interview_location'")
    return "interview_location" if cursor.fetchall() else "location"


def add_location_aliases(rows):
    # Lets templates use either name
    for row in rows:
        value = row.get("interview_location") or row.get("location")
        row["interview_location"] = row["location"] = value
    return rows


# Resume Upload Configuration

UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads", "resumes")

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

ALLOWED_EXTENSIONS = {"pdf"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# Professional Home Page
@app.route("/")
def home():

    connection = None
    cursor = None

    stats = {
        "total_jobs": 0,
        "total_employers": 0,
        "total_seekers": 0,
        "total_applications": 0
    }

    latest_jobs = []

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Total Jobs
        cursor.execute("SELECT COUNT(*) AS total FROM jobs")
        stats["total_jobs"] = cursor.fetchone()["total"]

        # Total Employers
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM users
            WHERE user_type = 'employer'
        """)
        stats["total_employers"] = cursor.fetchone()["total"]

        # Total Job Seekers
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM users
            WHERE user_type = 'job_seeker'
        """)
        stats["total_seekers"] = cursor.fetchone()["total"]

        # Total Applications
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM applications
        """)
        stats["total_applications"] = cursor.fetchone()["total"]

        # Latest Three Jobs
        cursor.execute("""
            SELECT
                job_id,
                job_title,
                company_name,
                location,
                salary,
                job_description
            FROM jobs
            ORDER BY job_id DESC
            LIMIT 3
        """)

        latest_jobs = cursor.fetchall()

    except mysql.connector.Error as error:
        print("Homepage database error:", error)

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

    return render_template(
        "index.html",
        stats=stats,
        latest_jobs=latest_jobs
    )

# Registration Page
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        user_type = request.form.get("user_type", "")

        # Check empty fields
        if not all([full_name, email, password, confirm_password, user_type]):
            return "Please fill in all required fields!"

        # Check password
        if password != confirm_password:
            return "Passwords do not match!"

        # Check user type
        if user_type not in ["job_seeker", "employer"]:
            return "Invalid user type!"

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            # Hash password
            password_hash = generate_password_hash(password)

            # Insert new user
            cursor.execute("""
                INSERT INTO users
                (full_name, email, phone, password_hash, user_type)
                VALUES (%s, %s, %s, %s, %s)
            """, (
                full_name,
                email,
                phone,
                password_hash,
                user_type
            ))

            connection.commit()

            return redirect(url_for("login"))

        except mysql.connector.IntegrityError:
            return render_template(
                "register.html",
                error="This email is already registered!"
            )

        except mysql.connector.Error as error:
            print("Registration database error:", error)
            return "Registration failed. Please try again."

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("register.html")

# Login Page
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            query = "SELECT * FROM users WHERE email = %s"
            cursor.execute(query, (email,))

            user = cursor.fetchone()

            if user and check_password_hash(user["password_hash"], password):

                session.clear()
                session["user_id"] = user["user_id"]
                session["full_name"] = user["full_name"]
                session["user_type"] = user["user_type"]

                return redirect(url_for("dashboard"))

            else:
                return "Invalid email or password!"
        except mysql.connector.Error as error:
            print("Database error:", error)
            return "Login failed. Please try again."

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("login.html")

# ==========================================
# DASHBOARD PAGE - JOB SEEKER AND EMPLOYER
# ==========================================

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = None
    cursor = None

    user_id = session["user_id"]
    user_type = session["user_type"]

    stats = {
        "total": 0,
        "applications": 0,
        "accepted": 0,
        "pending": 0,
        "rejected": 0
    }

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # ==================================
        # JOB SEEKER DASHBOARD
        # ==================================

        if user_type == "job_seeker":

            cursor.execute("""
                SELECT profile_photo, resume_filename
                FROM users
                WHERE user_id = %s
            """, (user_id,))

            profile_result = cursor.fetchone()

            profile_photo = (
                profile_result["profile_photo"]
                if profile_result and profile_result["profile_photo"]
                else None
            )

            resume_uploaded = bool(
                profile_result and profile_result["resume_filename"]
            )

            # Unread notifications
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM notifications
                WHERE user_id = %s
                AND is_read = FALSE
            """, (user_id,))

            unread_notifications = cursor.fetchone()["total"]

            # Total available jobs
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM jobs
            """)

            stats["total"] = cursor.fetchone()["total"]

            # Total applications
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM applications
                WHERE user_id = %s
            """, (user_id,))

            stats["applications"] = cursor.fetchone()["total"]

            # Accepted applications
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM applications
                WHERE user_id = %s
                AND status = 'Accepted'
            """, (user_id,))

            stats["accepted"] = cursor.fetchone()["total"]

            # Pending applications
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM applications
                WHERE user_id = %s
                AND status NOT IN ('Accepted', 'Rejected')
            """, (user_id,))

            stats["pending"] = cursor.fetchone()["total"]

            # Rejected applications
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM applications
                WHERE user_id = %s
                AND status = 'Rejected'
            """, (user_id,))

            stats["rejected"] = cursor.fetchone()["total"]

            return render_template(
                "dashboard.html",
                full_name=session["full_name"],
                user_type=user_type,
                stats=stats,
                resume_uploaded=resume_uploaded,
                unread_notifications=unread_notifications,
                profile_photo=profile_photo
            )

        # ==================================
        # EMPLOYER DASHBOARD
        # ==================================

        elif user_type == "employer":

            # Total jobs posted
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM jobs
                WHERE employer_id = %s
            """, (user_id,))

            stats["total"] = cursor.fetchone()["total"]

            # Total applications
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM applications
                JOIN jobs
                    ON applications.job_id = jobs.job_id
                WHERE jobs.employer_id = %s
            """, (user_id,))

            stats["applications"] = cursor.fetchone()["total"]

            # Accepted applications
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM applications
                JOIN jobs
                    ON applications.job_id = jobs.job_id
                WHERE jobs.employer_id = %s
                AND applications.status = 'Accepted'
            """, (user_id,))

            stats["accepted"] = cursor.fetchone()["total"]

            # Pending applications
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM applications
                JOIN jobs
                    ON applications.job_id = jobs.job_id
                WHERE jobs.employer_id = %s
                AND applications.status NOT IN ('Accepted', 'Rejected')
            """, (user_id,))

            stats["pending"] = cursor.fetchone()["total"]

            # Rejected applications
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM applications
                JOIN jobs
                    ON applications.job_id = jobs.job_id
                WHERE jobs.employer_id = %s
                AND applications.status = 'Rejected'
            """, (user_id,))

            stats["rejected"] = cursor.fetchone()["total"]

            # Recent applications
            cursor.execute("""
                SELECT
                    applications.application_id,
                    applications.applied_at,
                    applications.status,
                    jobs.job_title,
                    jobs.company_name,
                    users.full_name,
                    users.email
                FROM applications
                JOIN jobs
                    ON applications.job_id = jobs.job_id
                JOIN users
                    ON applications.user_id = users.user_id
                WHERE jobs.employer_id = %s
                ORDER BY applications.application_id DESC
                LIMIT 8
            """, (user_id,))

            recent_applications = cursor.fetchall()

            # Employer company logo
            cursor.execute("""
                SELECT company_logo
                FROM employer_profiles
                WHERE employer_id = %s
            """, (user_id,))

            logo_row = cursor.fetchone()

            company_logo = (
                logo_row["company_logo"]
                if logo_row and logo_row["company_logo"]
                else None
            )

            return render_template(
                "employer_dashboard.html",
                full_name=session["full_name"],
                user_type=user_type,
                stats=stats,
                recent_applications=recent_applications,
                company_logo=company_logo
            )

        else:
            return "Invalid user account type!"

    except mysql.connector.Error as error:

        print("Dashboard database error:", error)

        return "Unable to load dashboard statistics."

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# Logout Page
@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))
# Available Jobs Page with Search, Filters, Smart Job Match and Adzuna API

@app.route("/jobs")
def jobs():

    if "user_id" not in session:
        return redirect(url_for("login"))

    search = request.args.get("search", "").strip()
    min_salary = request.args.get("min_salary", "").strip()
    location = request.args.get("location", "").strip()

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Get the job seeker's skills
        user_skills = []

        if session["user_type"] == "job_seeker":

            cursor.execute("""
                SELECT skills
                FROM users
                WHERE user_id = %s
            """, (session["user_id"],))

            user_result = cursor.fetchone()

            if user_result and user_result["skills"]:
                user_skills = [
                    skill.strip().lower()
                    for skill in user_result["skills"].split(",")
                    if skill.strip()
                ]

        # Get available jobs from HireNova database
        query = """
            SELECT job_id, job_title, company_name,
                   location, salary, job_description
            FROM jobs
            WHERE 1=1
        """

        values = []

        # Search filter
        if search:
            query += """
                AND (
                    job_title LIKE %s
                    OR company_name LIKE %s
                    OR location LIKE %s
                )
            """

            values.extend([
                "%" + search + "%",
                "%" + search + "%",
                "%" + search + "%"
            ])

        # Validate minimum salary (applied after the query)
        salary_value = None

        if min_salary:
            try:
                salary_value = float(min_salary)
            except ValueError:
                return "Please enter a valid salary!"

            if not math.isfinite(salary_value):
                return "Please enter a valid salary!"

            if salary_value < 0:
                return "Salary cannot be negative!"

        # Location filter
        if location:
            query += " AND location LIKE %s"
            values.append("%" + location + "%")

        query += " ORDER BY job_id DESC"

        cursor.execute(query, tuple(values))

        jobs_list = cursor.fetchall()

        if salary_value is not None:
            jobs_list = [
                job for job in jobs_list
                if (parse_salary(job["salary"]) or 0) >= salary_value
            ]

        # Calculate Smart Job Match Score for HireNova jobs
        for job in jobs_list:

            job["match_score"] = 0
            job["matched_skills"] = []

            if user_skills:

                job_text = (
                    str(job.get("job_title") or "") + " " +
                    str(job.get("job_description") or "")
                ).lower()

                matched_skills = skill_matches(user_skills, job_text)

                job["matched_skills"] = matched_skills
                job["match_score"] = match_score_for(matched_skills, user_skills)

        # Sort HireNova jobs by Smart Job Match score
        if session["user_type"] == "job_seeker":

            jobs_list.sort(
                key=lambda job: job["match_score"],
                reverse=True
            )

        # ------------------------------------------------
        # FETCH LIVE JOBS FROM ADZUNA API
        # ------------------------------------------------

        external_jobs = []

        if ADZUNA_APP_ID and ADZUNA_APP_KEY:

            cache_key = (
                search.lower(),
                min_salary,
                location.lower()
            )

            cached_data = adzuna_cache.get(cache_key)

            # Reuse cached results for five minutes
            if cached_data and time.time() - cached_data["time"] < 300:

                external_jobs = cached_data["jobs"]

            else:

                try:

                    api_url = "https://api.adzuna.com/v1/api/jobs/in/search/1"

                    params = {
                        "app_id": ADZUNA_APP_ID,
                        "app_key": ADZUNA_APP_KEY,
                        "results_per_page": 10,
                        "content-type": "application/json"
                    }

                    # Apply search filter
                    if search:
                        params["what"] = search

                    # Apply location filter
                    if location:
                        params["where"] = location

                    # Apply minimum salary filter
                    if min_salary:
                        params["salary_min"] = float(min_salary)

                    response = requests.get(
                        api_url,
                        params=params,
                        timeout=15
                    )

                    response.raise_for_status()

                    adzuna_data = response.json()

                    results = adzuna_data.get("results", [])

                    for item in results:

                        title = item.get("title", "Job Title Not Available")

                        description = item.get("description", "")

                        company = item.get(
                            "company", {}
                        ).get("display_name", "Company Not Available")

                        job_location = item.get(
                            "location", {}
                        ).get("display_name", "Location Not Available")

                        salary_min = item.get("salary_min") or 0
                        salary_max = item.get("salary_max") or 0

                        if salary_min and salary_max:
                            salary_text = (
                                f"₹{salary_min:,.0f} - ₹{salary_max:,.0f}"
                            )
                        elif salary_min:
                            salary_text = f"From ₹{salary_min:,.0f}"
                        elif salary_max:
                            salary_text = f"Up to ₹{salary_max:,.0f}"
                        else:
                            salary_text = "Salary Not Disclosed"

                        external_jobs.append({

                            "job_id": "adzuna_" + str(item.get("id", "")),

                            "job_title": title,

                            "company_name": company,

                            "location": job_location,

                            "salary": salary_text,

                            "salary_min": salary_min,

                            "salary_max": salary_max,

                            "job_description": description,

                            "apply_url": item.get("redirect_url", "#"),

                            "created": item.get("created", ""),

                            "source": "Adzuna"

                        })

                    # Store successful results in cache
                    adzuna_cache[cache_key] = {
                        "time": time.time(),
                        "jobs": external_jobs
                    }

                except requests.RequestException as error:

                    print("Adzuna API connection error:", error)

                except (ValueError, TypeError) as error:

                    print("Adzuna API data error:", error)

        else:

            print("Adzuna API credentials are missing.")

        # Score a private copy for this user; the shared cache stays unchanged
        external_jobs = [dict(job) for job in external_jobs]

        for job in external_jobs:
            matched = skill_matches(
                user_skills,
                f"{job['job_title']} {job['job_description']}"
            )
            job["matched_skills"] = matched
            job["match_score"] = match_score_for(matched, user_skills)

        if session["user_type"] == "job_seeker":
            external_jobs.sort(key=lambda job: job["match_score"], reverse=True)

        # ------------------------------------------------
        # DISPLAY HIRENOVA AND ADZUNA JOBS
        # ------------------------------------------------

        return render_template(
            "jobs.html",
            jobs=jobs_list,
            external_jobs=external_jobs,
            search=search,
            min_salary=min_salary,
            location=location,
            user_skills=user_skills
        )

    except mysql.connector.Error as error:

        print("Database error:", error)

        return "Unable to load jobs. Please try again."

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


@app.route("/post-job", methods=["GET", "POST"])
def post_job():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "employer":
        return "Access denied! Only employers can post jobs."

    if request.method == "POST":

        values = [
            request.form.get(name, "").strip()
            for name in (
                "job_title", "company_name", "location",
                "salary", "job_description"
            )
        ]

        if not all(values):
            return "Please fill in all job details!"

        conn = None
        cursor = None

        try:
            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO jobs
                (employer_id, job_title, company_name, location, salary, job_description)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (session["user_id"], *values))

            conn.commit()
            return "Job posted successfully!"

        except mysql.connector.Error as error:
            print("Post job error:", error)
            return "Unable to post job."

        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    return render_template("post_job.html")
# Apply for a Job
@app.route("/apply/<int:job_id>", methods=["POST"])
def apply_job(job_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Only job seekers can apply for jobs!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO applications (job_id, user_id)
            VALUES (%s, %s)
        """, (
            job_id,
            session["user_id"]
        ))

        connection.commit()

        return redirect(
            url_for("jobs", application_status="success")
        )

    except mysql.connector.IntegrityError:

        if connection:
            connection.rollback()

        return redirect(
            url_for("jobs", application_status="already_applied")
        )

    except mysql.connector.Error as error:
        if connection:
            connection.rollback()

        print("Database error:", error)

        return redirect(
            url_for("jobs", application_status="error")
        )

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# My Applications Page
@app.route("/my-applications")
def my_applications():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Only job seekers can view applications!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                applications.application_id,
                applications.applied_at,
                applications.status,
                jobs.job_title,
                jobs.company_name,
                jobs.location
            FROM applications
            JOIN jobs
            ON applications.job_id = jobs.job_id
            WHERE applications.user_id = %s
            ORDER BY applications.application_id DESC
        """, (session["user_id"],))

        applications_list = cursor.fetchall()

        return render_template(
            "my_applications.html",
            applications=applications_list
        )

    except mysql.connector.Error as error:
        print("Database error:", error)
        return "Unable to load applications."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# My Profile Page
@app.route("/my-profile", methods=["GET", "POST"])
def my_profile():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Save Profile Details
        if request.method == "POST":

            skills = request.form.get("skills", "").strip()
            job_title = request.form.get("job_title", "").strip()
            professional_summary = request.form.get(
                "professional_summary", ""
            ).strip()
            location = request.form.get("location", "").strip()
            experience_years = request.form.get(
                "experience_years", ""
            ).strip()
            preferred_location = request.form.get(
                "preferred_location", ""
            ).strip()

            if experience_years:
                try:
                    years = float(experience_years)
                except ValueError:
                    return "Please enter valid years of experience!"

                if not 0 <= years <= 80:
                    return "Please enter valid years of experience!"
            else:
                experience_years = None

            photo = request.files.get("profile_photo")

            # Update with a new profile photo
            if photo and photo.filename != "":

                allowed_extensions = {"png", "jpg", "jpeg", "webp"}

                extension = photo.filename.rsplit(".", 1)[-1].lower()

                if extension not in allowed_extensions:
                    return "Only PNG, JPG, JPEG and WEBP images are allowed!"

                # Safe even if the original name has non-English characters
                filename = f"user_{session['user_id']}_photo.{extension}"

                photo.save(
                    os.path.join(
                        app.config["PROFILE_PHOTO_FOLDER"],
                        filename
                    )
                )

                cursor.execute("""
                    UPDATE users
                    SET skills = %s,
                        profile_photo = %s,
                        job_title = %s,
                        professional_summary = %s,
                        location = %s,
                        experience_years = %s,
                        preferred_location = %s
                    WHERE user_id = %s
                """, (
                    skills,
                    filename,
                    job_title,
                    professional_summary,
                    location,
                    experience_years,
                    preferred_location,
                    session["user_id"]
                ))

            else:

                # Keep the existing profile photo
                cursor.execute("""
                    UPDATE users
                    SET skills = %s,
                        job_title = %s,
                        professional_summary = %s,
                        location = %s,
                        experience_years = %s,
                        preferred_location = %s
                    WHERE user_id = %s
                """, (
                    skills,
                    job_title,
                    professional_summary,
                    location,
                    experience_years,
                    preferred_location,
                    session["user_id"]
                ))

            connection.commit()

            return redirect(url_for("my_profile", updated=1))

        # Get Profile Details
        cursor.execute("""
            SELECT
                full_name,
                email,
                phone,
                user_type,
                skills,
                profile_photo,
                job_title,
                professional_summary,
                location,
                experience_years,
                preferred_location,
                resume_filename
            FROM users
            WHERE user_id = %s
        """, (session["user_id"],))

        user = cursor.fetchone()

        if not user:
            return "User profile not found!"

        # Calculate Profile Completion
        profile_fields = [
            user.get("full_name"),
            user.get("email"),
            user.get("phone"),
            user.get("skills"),
            user.get("profile_photo"),
            user.get("job_title"),
            user.get("professional_summary"),
            user.get("location"),
            user.get("experience_years"),
            user.get("preferred_location")
        ]

        completed_fields = sum(
            1 for field in profile_fields
            if field and str(field).strip()
        )

        profile_completion = int(
            (completed_fields / len(profile_fields)) * 100
        )

        profile_saved = request.args.get("updated") == "1"

        return render_template(
            "my_profile.html",
            user=user,
            profile_saved=profile_saved,
            profile_completion=profile_completion
        )

    except Exception as error:
        print("Profile error:", error)
        return "Unable to load your profile. Please try again."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

@app.route("/employer-profile", methods=["GET", "POST"])
def employer_profile():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "employer":
        return redirect(url_for("dashboard"))

    employer_id = session["user_id"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Get employer account information
        cursor.execute("""
            SELECT full_name, email, phone
            FROM users
            WHERE user_id = %s
        """, (employer_id,))

        user = cursor.fetchone()

        # Get existing company profile
        cursor.execute("""
            SELECT *
            FROM employer_profiles
            WHERE employer_id = %s
        """, (employer_id,))

        profile = cursor.fetchone()

        if not profile:
            profile = {
                "company_name": "",
                "industry": "",
                "website": "",
                "company_size": "",
                "founded_year": "",
                "company_location": "",
                "company_description": "",
                "contact_person": user["full_name"],
                "company_email": user["email"],
                "company_phone": user["phone"],
                "company_logo": None
            }

        if request.method == "POST":

            company_name = request.form.get("company_name", "").strip()
            industry = request.form.get("industry", "").strip()
            website = request.form.get("website", "").strip()
            company_size = request.form.get("company_size", "").strip()
            founded_year = request.form.get("founded_year") or None
            company_location = request.form.get("company_location", "").strip()
            company_description = request.form.get("company_description", "").strip()
            contact_person = request.form.get("contact_person", "").strip()
            company_email = request.form.get("company_email", "").strip()
            company_phone = request.form.get("company_phone", "").strip()

            # Keep the existing logo unless a new one is uploaded
            company_logo = profile.get("company_logo")

            logo_file = request.files.get("company_logo")

            if logo_file and logo_file.filename:

                extension = os.path.splitext(logo_file.filename)[1].lower()

                allowed_extensions = [".png", ".jpg", ".jpeg", ".webp"]

                if extension not in allowed_extensions:
                    return "Invalid logo format. Upload PNG, JPG, JPEG or WEBP."

                logo_filename = f"company_{employer_id}_logo{extension}"

                logo_file.save(
                    os.path.join(
                        app.config["PROFILE_PHOTO_FOLDER"],
                        logo_filename
                    )
                )

                company_logo = logo_filename

            # Validate founded year
            if founded_year:
                try:
                    founded_year = int(founded_year)
                except ValueError:
                    return "Please enter a valid founded year."

            cursor.execute("""
                INSERT INTO employer_profiles (
                    employer_id,
                    company_name,
                    industry,
                    website,
                    company_size,
                    founded_year,
                    company_location,
                    company_description,
                    contact_person,
                    company_email,
                    company_phone,
                    company_logo
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)

                ON DUPLICATE KEY UPDATE
                    company_name = VALUES(company_name),
                    industry = VALUES(industry),
                    website = VALUES(website),
                    company_size = VALUES(company_size),
                    founded_year = VALUES(founded_year),
                    company_location = VALUES(company_location),
                    company_description = VALUES(company_description),
                    contact_person = VALUES(contact_person),
                    company_email = VALUES(company_email),
                    company_phone = VALUES(company_phone),
                    company_logo = VALUES(company_logo)
            """, (
                employer_id,
                company_name,
                industry,
                website,
                company_size,
                founded_year,
                company_location,
                company_description,
                contact_person,
                company_email,
                company_phone,
                company_logo
            ))

            conn.commit()

            return redirect(url_for("employer_profile", saved=1))

        # Recruitment statistics
        cursor.execute("""
            SELECT COUNT(*) AS total_jobs
            FROM jobs
            WHERE employer_id = %s
        """, (employer_id,))

        total_jobs = cursor.fetchone()["total_jobs"]

        cursor.execute("""
            SELECT COUNT(*) AS total_applications
            FROM applications a
            JOIN jobs j ON a.job_id = j.job_id
            WHERE j.employer_id = %s
        """, (employer_id,))

        total_applications = cursor.fetchone()["total_applications"]

        # Profile completion
        fields = [
            profile.get("company_name"),
            profile.get("industry"),
            profile.get("website"),
            profile.get("company_size"),
            profile.get("company_location"),
            profile.get("company_description"),
            profile.get("contact_person"),
            profile.get("company_email"),
            profile.get("company_phone")
        ]

        completed_fields = sum(1 for field in fields if field)
        completion = int((completed_fields / len(fields)) * 100)

        return render_template(
            "employer_profile.html",
            profile=profile,
            user=user,
            total_jobs=total_jobs,
            total_applications=total_applications,
            completion=completion,
            saved=request.args.get("saved")
        )

    finally:
        cursor.close()
        conn.close()

# Employer Applications Page
@app.route("/employer-applications")
def employer_applications():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "employer":
        return "Only employers can view these applications!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        print("Logged-in Employer ID:", session["user_id"])

        cursor.execute("""
            SELECT
                applications.application_id,
                applications.applied_at,
                applications.status,
                jobs.job_title,
                jobs.company_name,
                users.full_name,
                users.email
            FROM applications
            JOIN jobs
                ON applications.job_id = jobs.job_id
            JOIN users
                ON applications.user_id = users.user_id
            WHERE jobs.employer_id = %s
            ORDER BY applications.application_id DESC
        """, (session["user_id"],))

        applications_list = cursor.fetchall()

        print("TOTAL APPLICATIONS:", len(applications_list))
        print("APPLICATION DETAILS:", applications_list)

        return render_template(
            "employer_applications.html",
            applications=applications_list
        )

    except mysql.connector.Error as error:
        print("Database error:", error)
        return "Unable to load applications."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# Update Application Status
@app.route("/update-application/<int:application_id>", methods=["POST"])
def update_application(application_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "employer":
        return "Only employers can update application status!"

    status = request.form.get("status")

    # Allow Shortlisted, Accepted and Rejected
    if status not in ["Shortlisted", "Accepted", "Rejected"]:
        return "Invalid application status!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        # Find applicant and check employer ownership
        cursor.execute("""
            SELECT applications.user_id, jobs.job_title
            FROM applications
            JOIN jobs
                ON applications.job_id = jobs.job_id
            WHERE applications.application_id = %s
            AND jobs.employer_id = %s
        """, (application_id, session["user_id"]))

        application = cursor.fetchone()

        if not application:
            return "Application not found or access denied!"

        applicant_id = application[0]
        job_title = application[1]

        # Update application status
        cursor.execute("""
            UPDATE applications
            SET status = %s
            WHERE application_id = %s
        """, (status, application_id))

        # Create notification for applicant
        if status == "Shortlisted":
            message = f"Congratulations! You have been shortlisted for {job_title}."

        elif status == "Accepted":
            message = f"Your application for {job_title} has been accepted."

        else:
            message = f"Your application for {job_title} has been rejected."

        cursor.execute("""
            INSERT INTO notifications (user_id, message)
            VALUES (%s, %s)
        """, (applicant_id, message))

        connection.commit()

        return redirect(url_for("employer_applications"))

    except mysql.connector.Error as error:
        if connection:
            connection.rollback()

        print("Database error:", error)
        return "Unable to update application status."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()



# ==========================================
# BULK APPLICATION ACTIONS
# ==========================================

@app.route("/bulk-update-applications", methods=["POST"])
def bulk_update_applications():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "employer":
        return "Only employers can perform bulk actions!"

    selected_ids = request.form.getlist("application_ids")
    action = request.form.get("bulk_action", "").strip()

    if action not in ["Accepted", "Rejected", "Shortlisted"]:
        return "Invalid bulk action!"

    selected_ids = list(dict.fromkeys(selected_ids))

    if not selected_ids:
        return "Please select at least one application!"

    if not all(item.isdigit() for item in selected_ids):
        return "Invalid application selection!"

    if len(selected_ids) > 100:
        return "You can select a maximum of 100 applications!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        placeholders = ",".join(["%s"] * len(selected_ids))

        # Verify that all selected applications belong
        # to jobs posted by the logged-in employer.
        cursor.execute(f"""
            SELECT
                applications.application_id,
                applications.user_id,
                jobs.job_title
            FROM applications
            JOIN jobs
                ON applications.job_id = jobs.job_id
            WHERE jobs.employer_id = %s
            AND applications.application_id IN ({placeholders})
        """, tuple([session["user_id"]] + [
            int(item) for item in selected_ids
        ]))

        applications_list = cursor.fetchall()

        if len(applications_list) != len(selected_ids):
            return "Some selected applications were not found!"

        # Update application status
        for application in applications_list:

            cursor.execute("""
                UPDATE applications
                SET status = %s
                WHERE application_id = %s
            """, (
                action,
                application["application_id"]
            ))

            # Notify each job seeker
            message = (
                f"Your application for {application['job_title']} "
                f"has been {action}."
            )

            cursor.execute("""
                INSERT INTO notifications (user_id, message)
                VALUES (%s, %s)
            """, (
                application["user_id"],
                message
            ))

        connection.commit()

        return redirect(url_for("employer_applications"))

    except mysql.connector.Error as error:
        if connection:
            connection.rollback()

        print("Bulk application update error:", error)
        return "Unable to update selected applications."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# Manage Jobs Page
@app.route("/manage-jobs")
def manage_jobs():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "employer":
        return "Only employers can manage jobs!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT job_id, job_title, company_name,
                   location, salary, job_description
            FROM jobs
            WHERE employer_id = %s
            ORDER BY job_id DESC
        """, (session["user_id"],))

        jobs_list = cursor.fetchall()

        return render_template(
            "manage_jobs.html",
            jobs=jobs_list
        )

    except mysql.connector.Error as error:
        print("Database error:", error)
        return "Unable to load your jobs."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()
# Edit Job
@app.route("/edit-job/<int:job_id>", methods=["GET", "POST"])
def edit_job(job_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "employer":
        return "Only employers can edit jobs!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM jobs
            WHERE job_id = %s AND employer_id = %s
        """, (job_id, session["user_id"]))

        job = cursor.fetchone()

        if not job:
            return "Job not found or access denied!"

        if request.method == "POST":

            job_title = request.form.get("job_title", "").strip()
            company_name = request.form.get("company_name", "").strip()
            location = request.form.get("location", "").strip()
            salary = request.form.get("salary", "").strip()
            job_description = request.form.get(
                "job_description", ""
            ).strip()

            if not all([
                job_title,
                company_name,
                location,
                salary,
                job_description
            ]):
                return "Please fill in all job details!"

            cursor.execute("""
                UPDATE jobs
                SET job_title = %s,
                    company_name = %s,
                    location = %s,
                    salary = %s,
                    job_description = %s
                WHERE job_id = %s
                AND employer_id = %s
            """, (
                job_title,
                company_name,
                location,
                salary,
                job_description,
                job_id,
                session["user_id"]
            ))

            connection.commit()

            return redirect(url_for("manage_jobs"))

        return render_template(
            "edit_job.html",
            job=job
        )

    except mysql.connector.Error as error:
        print("Edit job database error:", error)
        return "Unable to edit job."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# Delete Job
@app.route("/delete-job/<int:job_id>", methods=["POST"])
def delete_job(job_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "employer":
        return "Only employers can delete jobs!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT job_id FROM jobs
            WHERE job_id = %s AND employer_id = %s
        """, (job_id, session["user_id"]))

        if not cursor.fetchone():
            return "Job not found or access denied!"

        # Check whether this job has applications
        cursor.execute("""
            SELECT COUNT(*)
            FROM applications
            WHERE job_id = %s
        """, (job_id,))

        application_count = cursor.fetchone()[0]

        if application_count > 0:
            return "Cannot delete this job because applicants have already applied!"

        # Delete the job
        cursor.execute("""
            DELETE FROM jobs
            WHERE job_id = %s AND employer_id = %s
        """, (job_id, session["user_id"]))

        connection.commit()

        if cursor.rowcount == 0:
            return "Job not found or access denied!"

        return redirect(url_for("manage_jobs"))

    except mysql.connector.Error as error:
        print("Database error:", error)
        return "Unable to delete job."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# Upload Resume
@app.route("/upload-resume", methods=["GET", "POST"])
def upload_resume():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Only job seekers can upload resumes!"

    if request.method == "POST":

        if "resume" not in request.files:
            return "Please select a resume!"

        file = request.files["resume"]

        if file.filename == "":
            return "No file selected!"

        if not file.filename.lower().endswith(".pdf"):
            return "Only PDF files are allowed!"

        header = file.stream.read(5)
        file.stream.seek(0)

        if header != b"%PDF-":
            return "This file is not a valid PDF!"

        # Create unique filename for each user
        base = secure_filename(file.filename[:-4])[:80] or "resume"
        filename = f"user_{session['user_id']}_{base}.pdf"

        file_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            filename
        )

        connection = None
        cursor = None

        try:
            file.save(file_path)

            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute("""
                UPDATE users
                SET resume_filename = %s
                WHERE user_id = %s
            """, (filename, session["user_id"]))

            connection.commit()

            return "Resume uploaded successfully!"

        except mysql.connector.Error as error:
            print("Resume upload database error:", error)
            return "Unable to upload resume."

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("upload_resume.html")

# View Resume
@app.route("/view-resume")
def view_resume():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Only job seekers can view resumes!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT resume_filename
            FROM users
            WHERE user_id = %s
        """, (session["user_id"],))

        result = cursor.fetchone()

        if not result or not result[0]:
            return "Please upload your resume first!"

        filename = result[0]

        return send_from_directory(
            app.config["UPLOAD_FOLDER"],
            filename,
            as_attachment=False
        )

    except mysql.connector.Error as error:
        print("View resume error:", error)
        return "Unable to view resume."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# Download Resume
@app.route("/download-resume")
def download_resume():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Only job seekers can download resumes!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT resume_filename
            FROM users
            WHERE user_id = %s
        """, (session["user_id"],))

        result = cursor.fetchone()

        if not result or not result[0]:
            return "Please upload your resume first!"

        filename = result[0]

        return send_from_directory(
            app.config["UPLOAD_FOLDER"],
            filename,
            as_attachment=True
        )

    except mysql.connector.Error as error:
        print("Download resume error:", error)
        return "Unable to download resume."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# ==========================================
# EMPLOYER RESUME CENTER
# ==========================================

@app.route("/employer-resume-center")
def employer_resume_center():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "employer":
        return "Access denied! Only employers can access resumes."

    connection = None
    cursor = None

    search = request.args.get("search", "").strip()
    selected_job = request.args.get("job_id", "").strip()

    candidates = []
    jobs_list = []

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        employer_id = session["user_id"]

        # Get jobs posted by this employer
        cursor.execute("""
            SELECT DISTINCT
                job_id,
                job_title
            FROM jobs
            WHERE employer_id = %s
            ORDER BY job_title
        """, (employer_id,))

        jobs_list = cursor.fetchall()

        # Get candidates who applied for this employer's jobs
        query = """
            SELECT
                applications.application_id,
                applications.applied_at,
                applications.status,
                users.user_id,
                users.full_name,
                users.email,
                users.phone,
                users.skills,
                users.job_title AS candidate_job_title,
                users.experience_years,
                users.location,
                users.resume_filename,
                jobs.job_id,
                jobs.job_title AS applied_job_title,
                jobs.company_name
            FROM applications
            JOIN jobs
                ON applications.job_id = jobs.job_id
            JOIN users
                ON applications.user_id = users.user_id
            WHERE jobs.employer_id = %s
        """

        values = [employer_id]

        # Search candidate name or email
        if search:
            query += """
                AND (
                    users.full_name LIKE %s
                    OR users.email LIKE %s
                )
            """

            values.extend([
                "%" + search + "%",
                "%" + search + "%"
            ])

        # Filter by job
        if selected_job:

            if not selected_job.isdigit():
                return "Invalid job selection!"

            query += " AND jobs.job_id = %s"
            values.append(int(selected_job))

        query += """
            ORDER BY applications.application_id DESC
        """

        cursor.execute(query, tuple(values))

        candidates = cursor.fetchall()

        # Resume statistics
        total_candidates = len(candidates)

        resumes_available = sum(
            1 for candidate in candidates
            if candidate["resume_filename"]
        )

        resumes_missing = total_candidates - resumes_available

        return render_template(
            "employer_resume_center.html",
            candidates=candidates,
            jobs=jobs_list,
            search=search,
            selected_job=selected_job,
            total_candidates=total_candidates,
            resumes_available=resumes_available,
            resumes_missing=resumes_missing
        )

    except mysql.connector.Error as error:
        print("Employer Resume Center Error:", error)
        return "Unable to load the Resume Center."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# VIEW CANDIDATE RESUME
# ==========================================

@app.route("/view-candidate-resume/<int:application_id>")
def view_candidate_resume(application_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "employer":
        return "Access denied!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Verify application belongs to this employer
        cursor.execute("""
            SELECT users.resume_filename
            FROM applications
            JOIN jobs
                ON applications.job_id = jobs.job_id
            JOIN users
                ON applications.user_id = users.user_id
            WHERE applications.application_id = %s
            AND jobs.employer_id = %s
        """, (
            application_id,
            session["user_id"]
        ))

        candidate = cursor.fetchone()

        if not candidate:
            return "Candidate not found or access denied!"

        filename = candidate["resume_filename"]

        if not filename:
            return "This candidate has not uploaded a resume."

        filename = os.path.basename(filename)

        file_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            filename
        )

        if not os.path.isfile(file_path):
            return "Resume file not found."

        return send_from_directory(
            app.config["UPLOAD_FOLDER"],
            filename,
            mimetype="application/pdf",
            as_attachment=False
        )

    except mysql.connector.Error as error:
        print("View candidate resume error:", error)
        return "Unable to open candidate resume."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# DOWNLOAD CANDIDATE RESUME
# ==========================================

@app.route("/download-candidate-resume/<int:application_id>")
def download_candidate_resume(application_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "employer":
        return "Access denied!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Verify application belongs to this employer
        cursor.execute("""
            SELECT users.resume_filename
            FROM applications
            JOIN jobs
                ON applications.job_id = jobs.job_id
            JOIN users
                ON applications.user_id = users.user_id
            WHERE applications.application_id = %s
            AND jobs.employer_id = %s
        """, (
            application_id,
            session["user_id"]
        ))

        candidate = cursor.fetchone()

        if not candidate:
            return "Candidate not found or access denied!"

        filename = candidate["resume_filename"]

        if not filename:
            return "This candidate has not uploaded a resume."

        filename = os.path.basename(filename)

        file_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            filename
        )

        if not os.path.isfile(file_path):
            return "Resume file not found."

        return send_from_directory(
            app.config["UPLOAD_FOLDER"],
            filename,
            mimetype="application/pdf",
            as_attachment=True
        )

    except mysql.connector.Error as error:
        print("Download candidate resume error:", error)
        return "Unable to download candidate resume."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# Create Assignment
@app.route("/create-assignment", methods=["GET", "POST"])
def create_assignment():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "employer":
        return "Only employers can create assignments!"

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        due_date = request.form.get("due_date") or None

        if not title or not description:
            return "Please enter the assignment title and description!"

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO assignments
                (employer_id, title, description, due_date)
                VALUES (%s, %s, %s, %s)
            """, (
                session["user_id"],
                title,
                description,
                due_date
            ))

            connection.commit()

            return "Assignment created successfully!"

        except mysql.connector.Error as error:
            print("Create assignment error:", error)
            return "Unable to create assignment."

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("create_assignment.html")

# View Company Assignments
@app.route("/view-assignments")
def view_assignments():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Only job seekers can view assignments!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT assignment_id, title, description, due_date
            FROM assignments
            ORDER BY created_at DESC
        """)

        assignments = cursor.fetchall()

        return render_template(
            "view_assignments.html",
            assignments=assignments
        )

    except mysql.connector.Error as error:
        print("View assignments error:", error)
        return "Unable to load assignments."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# Submit Assignment
@app.route("/submit-assignment/<int:assignment_id>", methods=["GET", "POST"])
def submit_assignment(assignment_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Only job seekers can submit assignments!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Check whether assignment exists
        cursor.execute("""
            SELECT assignment_id, title, description, due_date
            FROM assignments
            WHERE assignment_id = %s
        """, (assignment_id,))

        assignment = cursor.fetchone()

        if not assignment:
            return "Assignment not found!"

        if request.method == "POST":

            answer = request.form.get("answer", "").strip()

            if not answer:
                return "Please enter your assignment answer!"

            cursor.execute("""
                INSERT INTO assignment_submissions
                (assignment_id, user_id, answer)
                VALUES (%s, %s, %s)
            """, (
                assignment_id,
                session["user_id"],
                answer
            ))

            connection.commit()

            return "Assignment submitted successfully!"

        return render_template(
            "submit_assignment.html",
            assignment=assignment
        )

    except mysql.connector.IntegrityError:
        return "You have already submitted this assignment!"

    except mysql.connector.Error as error:
        print("Assignment submission error:", error)
        return "Unable to submit assignment."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# Employer Assignment Submissions
@app.route("/assignment-submissions")
def assignment_submissions():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "employer":
        return "Only employers can view assignment submissions!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                s.submission_id,
                s.answer,
                s.submitted_at,
                s.status,
                s.marks,
                s.feedback,
                a.title AS assignment_title,
                u.full_name,
                u.email
            FROM assignment_submissions s
            JOIN assignments a
                ON s.assignment_id = a.assignment_id
            JOIN users u
                ON s.user_id = u.user_id
            WHERE a.employer_id = %s
            ORDER BY s.submitted_at DESC
        """, (session["user_id"],))

        submissions = cursor.fetchall()

        return render_template(
            "employer_submissions.html",
            submissions=submissions
        )

    except mysql.connector.Error as error:
        print("Assignment submissions error:", error)
        return "Unable to load assignment submissions."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# Evaluate Assignment
@app.route("/evaluate-assignment/<int:submission_id>", methods=["GET", "POST"])
def evaluate_assignment(submission_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "employer":
        return "Only employers can evaluate assignments!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Get submission details and check employer ownership
        cursor.execute("""
            SELECT
                s.submission_id,
                s.user_id,
                s.answer,
                s.status,
                s.marks,
                s.feedback,
                a.title AS assignment_title,
                u.full_name
            FROM assignment_submissions s
            JOIN assignments a
                ON s.assignment_id = a.assignment_id
            JOIN users u
                ON s.user_id = u.user_id
            WHERE s.submission_id = %s
            AND a.employer_id = %s
        """, (submission_id, session["user_id"]))

        submission = cursor.fetchone()

        if not submission:
            return "Submission not found!"

        # Get Job Seeker details
        applicant_id = submission["user_id"]
        assignment_title = submission["assignment_title"]

        if request.method == "POST":

            marks = request.form.get("marks", "").strip()
            feedback = request.form.get("feedback", "").strip()

            # Validate marks
            if not marks.isdigit() or not 0 <= int(marks) <= 100:
                return "Please enter marks between 0 and 100!"

            # Update assignment evaluation
            cursor.execute("""
                UPDATE assignment_submissions
                SET marks = %s,
                    feedback = %s,
                    status = 'Evaluated'
                WHERE submission_id = %s
            """, (int(marks), feedback, submission_id))

            # Create notification
            message = (
                f"Your assignment {assignment_title} "
                f"has been evaluated. Marks: {marks}/100. "
                f"Feedback: {feedback}"
            )

            cursor.execute("""
                INSERT INTO notifications (user_id, message)
                VALUES (%s, %s)
            """, (applicant_id, message))

            connection.commit()

            return redirect(url_for("assignment_submissions"))

        return render_template(
            "evaluate_assignment.html",
            submission=submission
        )

    except mysql.connector.Error as error:
        print("Evaluation error:", error)
        return "Unable to evaluate assignment."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# My Assignment Results
@app.route("/my-assignment-results")
def my_assignment_results():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Only job seekers can view assignment results!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                s.submission_id,
                s.answer,
                s.submitted_at,
                s.status,
                s.marks,
                s.feedback,
                a.title AS assignment_title
            FROM assignment_submissions s
            JOIN assignments a
                ON s.assignment_id = a.assignment_id
            WHERE s.user_id = %s
            ORDER BY s.submitted_at DESC
        """, (session["user_id"],))

        results = cursor.fetchall()

        return render_template(
            "my_assignment_results.html",
            results=results
        )

    except mysql.connector.Error as error:
        print("Assignment results error:", error)
        return "Unable to load assignment results."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# Notifications Page
@app.route("/notifications")
def notifications():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Only job seekers can view notifications!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM notifications
            WHERE user_id = %s
            ORDER BY created_at DESC
        """, (session["user_id"],))

        notification_list = cursor.fetchall()

        return render_template(
            "notifications.html",
            notifications=notification_list
        )

    except mysql.connector.Error as error:
        print("Notifications error:", error)
        return "Unable to load notifications."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# Mark Notification as Read
@app.route("/mark-notification-read/<int:notification_id>", methods=["POST"])
def mark_notification_read(notification_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            UPDATE notifications
            SET is_read = TRUE
            WHERE notification_id = %s
            AND user_id = %s
        """, (notification_id, session["user_id"]))

        connection.commit()

        return redirect(url_for("notifications"))

    except mysql.connector.Error as error:
        print("Mark as read error:", error)
        return "Unable to update notification."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# Mark All Notifications as Read
@app.route("/mark-all-notifications-read", methods=["POST"])
def mark_all_notifications_read():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Only job seekers can update notifications!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            UPDATE notifications
            SET is_read = TRUE
            WHERE user_id = %s
        """, (session["user_id"],))

        connection.commit()

        return redirect(url_for("notifications"))

    except mysql.connector.Error as error:
        print("Mark all as read error:", error)
        return "Unable to update notifications."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# Google Login
@app.route("/google-login")
def google_login():
    if google is None:
        return "Google Login is currently unavailable. Please use email and password login.", 503

    return google.authorize_redirect(
        url_for("google_callback", _external=True)
    )


# Google Login Callback
@app.route("/google-callback")
def google_callback():

    if google is None:
        return "Google Login is currently unavailable. Please use email and password login.", 503

    connection = None
    cursor = None

    try:
        # Get Google authentication token
        token = google.authorize_access_token()

        # Get Google user information
        user_info = token.get("userinfo") or google.userinfo(token=token)

        email = user_info.get("email")
        full_name = user_info.get("name") or "Google User"

        if not email:
            return "Google account email was not provided.", 400

        if not user_info.get("email_verified"):
            return "Please use a verified Google email address.", 400

        # Connect to database
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM users WHERE email = %s",
            (email,)
        )

        user = cursor.fetchone()

        # Create account if user does not exist
        if not user:
            password_hash = generate_password_hash(
                secrets.token_urlsafe(32)
            )

            cursor.execute("""
                INSERT INTO users
                (full_name, email, phone, password_hash, user_type)
                VALUES (%s, %s, %s, %s, %s)
            """, (
                full_name,
                email,
                None,
                password_hash,
                "job_seeker"
            ))

            connection.commit()

            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

        # Save user session
        session.clear()
        session["user_id"] = user["user_id"]
        session["full_name"] = user["full_name"]
        session["user_type"] = user["user_type"]

        return redirect(url_for("dashboard"))

    except Exception as error:
        print("Google login error:", error)
        return "Google login failed. Please try again.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# Interview Preparation
@app.route("/interview-preparation")
def interview_preparation():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Access denied!"

    return render_template("interview_preparation.html")



# Skill Development
@app.route("/skill-development")
def skill_development():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Access denied!"

    return render_template("skill_development.html")


# Career Roadmap
@app.route("/career-roadmap")
def career_roadmap():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Access denied!"

    return render_template("career_roadmap.html")


# Career Guidance
@app.route("/career-guidance")
def career_guidance():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Access denied!"

    return render_template("career_guidance.html")


# Learning Resources
@app.route("/learning-resources")
def learning_resources():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "job_seeker":
        return "Access denied!"

    return render_template("learning_resources.html")


# ==========================================
# CANDIDATE COMPARISON WORKSPACE
# ==========================================

@app.route("/candidate-comparison", methods=["GET", "POST"])
def candidate_comparison():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["user_type"] != "employer":
        return "Access denied!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Get all applicants belonging to this employer
        cursor.execute("""
            SELECT
                applications.application_id,
                applications.status,
                applications.applied_at,
                users.user_id,
                users.full_name,
                users.email,
                users.skills,
                users.job_title,
                users.experience_years,
                users.professional_summary,
                users.location
            FROM applications
            JOIN jobs
                ON applications.job_id = jobs.job_id
            JOIN users
                ON applications.user_id = users.user_id
            WHERE jobs.employer_id = %s
            ORDER BY applications.application_id DESC
        """, (session["user_id"],))

        applicants = cursor.fetchall()

        compared_candidates = []

        if request.method == "POST":

            selected_ids = request.form.getlist("application_ids")

            # Remove duplicate IDs
            selected_ids = list(dict.fromkeys(selected_ids))

            if len(selected_ids) < 2:
                return "Please select at least two candidates to compare."

            if len(selected_ids) > 4:
                return "You can compare a maximum of four candidates."

            if not all(item.isdigit() for item in selected_ids):
                return "Invalid candidate selection."

            placeholders = ",".join(["%s"] * len(selected_ids))

            query = f"""
                SELECT
                    applications.application_id,
                    applications.status,
                    users.full_name,
                    users.email,
                    users.skills,
                    users.job_title,
                    users.experience_years,
                    users.professional_summary,
                    users.location
                FROM applications
                JOIN jobs
                    ON applications.job_id = jobs.job_id
                JOIN users
                    ON applications.user_id = users.user_id
                WHERE jobs.employer_id = %s
                AND applications.application_id IN ({placeholders})
            """

            values = [session["user_id"]] + [
                int(item) for item in selected_ids
            ]

            cursor.execute(query, tuple(values))

            compared_candidates = cursor.fetchall()

            if len(compared_candidates) != len(selected_ids):
                return "One or more selected candidates could not be found."

        return render_template(
            "candidate_comparison.html",
            applicants=applicants,
            compared_candidates=compared_candidates,
            full_name=session["full_name"]
        )

    except mysql.connector.Error as error:
        print("Candidate comparison error:", error)
        return "Unable to load candidate comparison."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# ==========================================
# TALENT POOL ROUTES
# ==========================================

@app.route("/save-candidate/<int:application_id>", methods=["POST"])
def save_candidate(application_id):

    if "user_id" not in session or session.get("user_type") != "employer":
        return redirect(url_for("login"))

    employer_id = session["user_id"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT user_id
            FROM applications
            JOIN jobs ON applications.job_id = jobs.job_id
            WHERE applications.application_id = %s
            AND jobs.employer_id = %s
        """, (application_id, employer_id))

        application = cursor.fetchone()

        if not application:
            return redirect(url_for("employer_applications"))

        candidate_id = application["user_id"]

        cursor.execute("""
            INSERT INTO talent_pool (employer_id, candidate_id)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE saved_at = CURRENT_TIMESTAMP
        """, (employer_id, candidate_id))

        conn.commit()

        return redirect(url_for("talent_pool"))

    finally:
        cursor.close()
        conn.close()


@app.route("/talent-pool")
def talent_pool():

    if "user_id" not in session or session.get("user_type") != "employer":
        return redirect(url_for("login"))

    employer_id = session["user_id"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            talent_pool.saved_candidate_id,
            talent_pool.notes,
            talent_pool.saved_at,
            users.user_id,
            users.full_name,
            users.email,
            users.skills,
            users.job_title,
            users.experience_years,
            users.location,
            users.professional_summary
        FROM talent_pool
        JOIN users
            ON talent_pool.candidate_id = users.user_id
        WHERE talent_pool.employer_id = %s
        ORDER BY talent_pool.saved_at DESC
    """, (employer_id,))

    candidates = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "talent_pool.html",
        candidates=candidates
    )


@app.route("/update-candidate-notes/<int:saved_candidate_id>", methods=["POST"])
def update_candidate_notes(saved_candidate_id):

    if "user_id" not in session or session.get("user_type") != "employer":
        return redirect(url_for("login"))

    employer_id = session["user_id"]
    notes = request.form.get("notes", "").strip()

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE talent_pool
        SET notes = %s
        WHERE saved_candidate_id = %s
        AND employer_id = %s
    """, (notes, saved_candidate_id, employer_id))

    conn.commit()

    cursor.close()
    conn.close()

    return redirect(url_for("talent_pool"))


@app.route("/remove-candidate/<int:saved_candidate_id>", methods=["POST"])
def remove_candidate(saved_candidate_id):

    if "user_id" not in session or session.get("user_type") != "employer":
        return redirect(url_for("login"))

    employer_id = session["user_id"]

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        DELETE FROM talent_pool
        WHERE saved_candidate_id = %s
        AND employer_id = %s
    """, (saved_candidate_id, employer_id))

    conn.commit()

    cursor.close()
    conn.close()

    return redirect(url_for("talent_pool"))


# ==========================================
# EMPLOYER INTERVIEW MANAGEMENT
# ==========================================

@app.route("/employer-interviews", methods=["GET", "POST"])
def employer_interviews():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "employer":
        return "Access denied!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Schedule a new interview
        if request.method == "POST":

            application_id = request.form.get("application_id")
            interview_date = request.form.get("interview_date")
            interview_mode = request.form.get("interview_mode")
            meeting_link = request.form.get("meeting_link", "").strip()
            interview_location = request.form.get(
                "interview_location", ""
            ).strip()
            notes = request.form.get("notes", "").strip()

            if not all([
                application_id,
                interview_date,
                interview_mode
            ]):
                return "Please fill in all required fields!"

            if interview_mode not in ["Online", "Phone", "In-person"]:
                return "Invalid interview mode!"

            if not application_id.isdigit():
                return "Invalid application!"

            if interview_mode == "Online" and not meeting_link:
                return "Please provide an online meeting link!"

            if interview_mode == "In-person" and not interview_location:
                return "Please provide the interview location!"

            # Check application ownership
            cursor.execute("""
                SELECT
                    applications.application_id,
                    applications.user_id,
                    jobs.job_title
                FROM applications
                JOIN jobs
                    ON applications.job_id = jobs.job_id
                WHERE applications.application_id = %s
                AND jobs.employer_id = %s
            """, (
                int(application_id),
                session["user_id"]
            ))

            application = cursor.fetchone()

            if not application:
                return "Application not found or access denied!"

            # Insert interview
            column = interview_location_column(cursor)

            cursor.execute(f"""
                INSERT INTO interviews (
                    application_id,
                    employer_id,
                    candidate_id,
                    interview_date,
                    interview_mode,
                    meeting_link,
                    {column},
                    notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                application["application_id"],
                session["user_id"],
                application["user_id"],
                interview_date.replace("T", " "),
                interview_mode,
                meeting_link or None,
                interview_location or None,
                notes or None
            ))

            # Notify candidate
            message = (
                f"An interview has been scheduled for "
                f"{application['job_title']} on {interview_date}. "
                f"Mode: {interview_mode}."
            )

            cursor.execute("""
                INSERT INTO notifications (user_id, message)
                VALUES (%s, %s)
            """, (
                application["user_id"],
                message
            ))

            connection.commit()

            return redirect(
                url_for("employer_interviews", success="scheduled")
            )

        # Get employer applications for scheduling
        cursor.execute("""
            SELECT
                applications.application_id,
                applications.status,
                users.full_name,
                users.email,
                jobs.job_title
            FROM applications
            JOIN jobs
                ON applications.job_id = jobs.job_id
            JOIN users
                ON applications.user_id = users.user_id
            WHERE jobs.employer_id = %s
            ORDER BY applications.application_id DESC
        """, (session["user_id"],))

        applicants = cursor.fetchall()

        # Get scheduled interviews
        cursor.execute("""
            SELECT
                interviews.*,
                users.full_name,
                users.email,
                jobs.job_title
            FROM interviews
            JOIN applications
                ON interviews.application_id =
                   applications.application_id
            JOIN users
                ON interviews.candidate_id = users.user_id
            JOIN jobs
                ON applications.job_id = jobs.job_id
            WHERE interviews.employer_id = %s
            ORDER BY interviews.interview_date DESC
        """, (session["user_id"],))

        interviews_list = add_location_aliases(cursor.fetchall())

        return render_template(
            "employer_interviews.html",
            applicants=applicants,
            interviews=interviews_list,
            success=request.args.get("success")
        )

    except mysql.connector.Error as error:
        if connection:
            connection.rollback()

        print("Interview management error:", error)
        return "Unable to manage interviews."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# EDIT INTERVIEW
# ==========================================

@app.route(
    "/edit-interview/<int:interview_id>",
    methods=["POST"]
)
def edit_interview(interview_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "employer":
        return "Access denied!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM interviews
            WHERE interview_id = %s
            AND employer_id = %s
        """, (
            interview_id,
            session["user_id"]
        ))

        interview = cursor.fetchone()

        if not interview:
            return "Interview not found!"

        interview_date = request.form.get("interview_date")
        interview_mode = request.form.get("interview_mode")
        meeting_link = request.form.get("meeting_link", "").strip()
        interview_location = request.form.get(
            "interview_location", ""
        ).strip()
        notes = request.form.get("notes", "").strip()

        if not interview_date:
            return "Please select an interview date!"

        if interview_mode not in ["Online", "Phone", "In-person"]:
            return "Invalid interview mode!"

        if interview_mode == "Online" and not meeting_link:
            return "Please provide a meeting link!"

        if interview_mode == "In-person" and not interview_location:
            return "Please provide the interview location!"

        column = interview_location_column(cursor)

        cursor.execute(f"""
            UPDATE interviews
            SET interview_date = %s,
                interview_mode = %s,
                meeting_link = %s,
                {column} = %s,
                notes = %s
            WHERE interview_id = %s
            AND employer_id = %s
        """, (
            interview_date.replace("T", " "),
            interview_mode,
            meeting_link or None,
            interview_location or None,
            notes or None,
            interview_id,
            session["user_id"]
        ))

        # Notify candidate about the updated interview
        message = (
            f"Your interview schedule has been updated. "
            f"New date: {interview_date}. "
            f"Mode: {interview_mode}."
        )

        cursor.execute("""
            INSERT INTO notifications (user_id, message)
            VALUES (%s, %s)
        """, (
            interview["candidate_id"],
            message
        ))

        connection.commit()

        return redirect(
            url_for("employer_interviews", success="updated")
        )

    except mysql.connector.Error as error:
        if connection:
            connection.rollback()

        print("Edit interview error:", error)
        return "Unable to update interview."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# CANCEL INTERVIEW
# ==========================================

@app.route(
    "/cancel-interview/<int:interview_id>",
    methods=["POST"]
)
def cancel_interview(interview_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "employer":
        return "Access denied!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT candidate_id
            FROM interviews
            WHERE interview_id = %s
            AND employer_id = %s
        """, (
            interview_id,
            session["user_id"]
        ))

        interview = cursor.fetchone()

        if not interview:
            return "Interview not found!"

        cursor.execute("""
            UPDATE interviews
            SET status = 'Cancelled'
            WHERE interview_id = %s
            AND employer_id = %s
        """, (
            interview_id,
            session["user_id"]
        ))

        cursor.execute("""
            INSERT INTO notifications (user_id, message)
            VALUES (%s, %s)
        """, (
            interview["candidate_id"],
            "Your scheduled interview has been cancelled."
        ))

        connection.commit()

        return redirect(
            url_for("employer_interviews", success="cancelled")
        )

    except mysql.connector.Error as error:
        if connection:
            connection.rollback()

        print("Cancel interview error:", error)
        return "Unable to cancel interview."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# JOB SEEKER INTERVIEW SCHEDULE
# ==========================================

@app.route("/my-interviews")
def my_interviews():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "job_seeker":
        return "Access denied!"

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                interviews.*,
                jobs.job_title,
                jobs.company_name,
                users.full_name AS employer_name
            FROM interviews
            JOIN applications
                ON interviews.application_id =
                   applications.application_id
            JOIN jobs
                ON applications.job_id = jobs.job_id
            JOIN users
                ON interviews.employer_id = users.user_id
            WHERE interviews.candidate_id = %s
            ORDER BY interviews.interview_date DESC
        """, (session["user_id"],))

        interviews_list = add_location_aliases(cursor.fetchall())

        return render_template(
            "my_interviews.html",
            interviews=interviews_list
        )

    except mysql.connector.Error as error:
        print("My interviews error:", error)
        return "Unable to load your interviews."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# ==========================================
# INTERVIEW MANAGEMENT - EMPLOYER
# ==========================================

@app.route("/interview-management", methods=["GET", "POST"])
def interview_management():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "employer":
        return redirect(url_for("dashboard"))

    employer_id = session["user_id"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        application_id = request.form.get("application_id")
        interview_date = request.form.get("interview_date")
        interview_mode = request.form.get("interview_mode")
        meeting_link = request.form.get("meeting_link", "").strip()
        location = (
            request.form.get("location")
            or request.form.get("interview_location")
            or ""
        ).strip()
        notes = request.form.get("notes", "").strip()

        try:
            selected_date = datetime.strptime(
                interview_date, "%Y-%m-%dT%H:%M"
            )

            if interview_mode not in ["Online", "Phone", "In-person"]:
                return "Invalid interview mode!"

            # Verify that this application belongs to the employer
            cursor.execute("""
                SELECT a.application_id, a.user_id, j.job_title
                FROM applications a
                JOIN jobs j ON a.job_id = j.job_id
                WHERE a.application_id = %s
                AND j.employer_id = %s
            """, (application_id, employer_id))

            application = cursor.fetchone()

            if not application:
                return "Application not found or access denied!"

            column = interview_location_column(cursor)

            cursor.execute(f"""
                INSERT INTO interviews
                (application_id, employer_id, candidate_id, interview_date,
                 interview_mode, meeting_link, {column}, notes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                application_id,
                employer_id,
                application["user_id"],
                selected_date,
                interview_mode,
                meeting_link or None,
                location or None,
                notes or None
            ))

            # Notify the candidate
            cursor.execute("""
                INSERT INTO notifications (user_id, message)
                VALUES (%s, %s)
            """, (
                application["user_id"],
                f"Your interview for {application['job_title']} "
                "has been scheduled."
            ))

            conn.commit()

        except (ValueError, TypeError):
            return "Please select a valid interview date and time!"

        except mysql.connector.Error as error:
            conn.rollback()
            print("Interview scheduling error:", error)
            return "Unable to schedule the interview."

        finally:
            cursor.close()
            conn.close()

        return redirect(url_for("interview_management"))

    # Fetch applications belonging to this employer
    cursor.execute("""
        SELECT
            a.application_id,
            u.full_name,
            u.email,
            j.job_title,
            j.company_name
        FROM applications a
        JOIN jobs j ON a.job_id = j.job_id
        JOIN users u ON a.user_id = u.user_id
        WHERE j.employer_id = %s
        ORDER BY a.applied_at DESC
    """, (employer_id,))

    applications = cursor.fetchall()

    # Fetch scheduled interviews
    cursor.execute("""
        SELECT
            i.*,
            u.full_name,
            u.email,
            j.job_title,
            j.company_name
        FROM interviews i
        JOIN users u ON i.candidate_id = u.user_id
        JOIN applications a ON i.application_id = a.application_id
        JOIN jobs j ON a.job_id = j.job_id
        WHERE i.employer_id = %s
        ORDER BY i.interview_date DESC
    """, (employer_id,))

    interviews = add_location_aliases(cursor.fetchall())

    cursor.close()
    conn.close()

    return render_template(
        "interview_management.html",
        applications=applications,
        interviews=interviews
    )


# ==========================================
# UPDATE INTERVIEW STATUS - EMPLOYER
# ==========================================

@app.route("/update-interview/<int:interview_id>", methods=["POST"])
def update_interview(interview_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "employer":
        return redirect(url_for("dashboard"))

    employer_id = session["user_id"]
    new_status = request.form.get("status")

    allowed_statuses = ["Scheduled", "Completed", "Cancelled"]

    if new_status not in allowed_statuses:
        return redirect(url_for("interview_management"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT candidate_id
        FROM interviews
        WHERE interview_id = %s
        AND employer_id = %s
    """, (interview_id, employer_id))

    interview = cursor.fetchone()

    if interview:

        cursor.execute("""
            UPDATE interviews
            SET status = %s
            WHERE interview_id = %s
            AND employer_id = %s
        """, (new_status, interview_id, employer_id))

        cursor.execute("""
            INSERT INTO notifications (user_id, message)
            VALUES (%s, %s)
        """, (
            interview["candidate_id"],
            f"Your interview status has been updated to {new_status}."
        ))

        conn.commit()

    cursor.close()
    conn.close()

    return redirect(url_for("interview_management"))

# ==========================================
# HIRENOVA AI CAREER ASSISTANT
# ==========================================

@app.route("/ai-career-assistant")
def ai_career_assistant():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "job_seeker":
        return redirect(url_for("dashboard"))

    return render_template(
        "ai_career_assistant.html",
        full_name=session.get("full_name", "there")
    )


@app.route("/ai-career-assistant/chat", methods=["POST"])
def ai_career_assistant_chat():

    if "user_id" not in session:
        return jsonify({
            "reply": "Please log in to use the AI Career Assistant."
        }), 401

    if session.get("user_type") != "job_seeker":
        return jsonify({
            "reply": "This assistant is available for job seekers."
        }), 403

    data = request.get_json(silent=True) or {}
    user_message = str(data.get("message") or "").strip()

    if not user_message:
        return jsonify({
            "reply": "Please enter a question."
        }), 400

    if len(user_message) > 3000:
        return jsonify({
            "reply": "Your message is too long. Please keep it under 3000 characters."
        }), 400

    api_key = os.environ.get("GEMINI_API_KEY")

    if not api_key:
        return jsonify({
            "reply": "Gemini API key is missing. Please check your .env file."
        }), 503

    try:
        from google import genai

        client = genai.Client(api_key=api_key)

        prompt = f"""
You are HireNova AI Career Assistant.

Your role is to help students, freshers and job seekers
build successful careers in the IT industry.

Help users with:
1. Career guidance and career suggestions.
2. Technical and non-technical skill recommendations.
3. Interview preparation and practice.
4. Resume and CV improvement.
5. Internship and job preparation.
6. Learning roadmaps.
7. AI, Machine Learning, Python, Java and Web Development.

Instructions:
- Give clear, friendly and professional answers.
- Explain difficult concepts in simple language.
- Provide practical steps and examples.
- Recommend relevant skills for the user's career goals.
- Never invent job openings or claim that you have applied for a job.
- If information is missing, ask a relevant question.

User question:
{user_message}
"""

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt
        )

        reply = response.text

        if not reply:
            reply = "Sorry, I couldn't generate a response. Please try again."

        return jsonify({
            "reply": reply
        })

    except Exception as e:

        app.logger.exception("Gemini API error")

        return jsonify({
            "reply": "Sorry, the AI assistant is temporarily unavailable. Please try again."
        }), 500




# ==========================================
# SKILL GAP SIMULATOR
# ==========================================

KNOWN_SKILLS = [
    "python", "java", "javascript", "typescript", "c++", "c#", "php",
    "html", "css", "react", "angular", "vue", "node.js", "django", "flask",
    "spring boot", "sql", "mysql", "postgresql", "mongodb", "git", "docker",
    "kubernetes", "aws", "azure", "linux", "machine learning",
    "deep learning", "data analysis", "excel", "power bi", "tableau",
    "rest api", "communication", "testing", "selenium", "figma"
]


@app.route("/skill-gap")
def skill_gap():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "job_seeker":
        return redirect(url_for("dashboard"))

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT skills FROM users WHERE user_id = %s",
            (session["user_id"],)
        )
        row = cursor.fetchone() or {}
        user_skills = sorted({
            skill.strip().lower()
            for skill in (row.get("skills") or "").split(",")
            if skill.strip()
        })

        cursor.execute("""
            SELECT job_title, company_name, location, job_description
            FROM jobs
            ORDER BY job_id DESC
            LIMIT 100
        """)

        vocabulary = sorted(set(KNOWN_SKILLS) | set(user_skills))
        jobs_data = []

        for job in cursor.fetchall():
            required = skill_matches(
                vocabulary,
                f"{job['job_title']} {job['job_description']}"
            )

            if required:
                jobs_data.append({
                    "title": job["job_title"],
                    "company": job["company_name"],
                    "location": job["location"],
                    "required": required
                })

        return render_template(
            "skill_gap.html",
            data={"skills": user_skills, "jobs": jobs_data}
        )

    except mysql.connector.Error as error:
        print("Skill gap error:", error)
        return "Unable to load the Skill Gap Simulator."

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# SKILL VIDEO LEARNING (YouTube Data API)
# ==========================================
# Only skills in KNOWN_SKILLS can be searched, so users
# cannot use this page to search for unrelated videos.

youtube_cache = {}

# Clearer search words for skill buttons that have more than one meaning
VIDEO_SEARCH_TERMS = {
    "react": "react js",
    "angular": "angular framework",
    "vue": "vue js",
    "git": "git version control",
    "excel": "microsoft excel",
    "testing": "software testing",
    "communication": "communication skills",
    "azure": "microsoft azure",
    "aws": "aws cloud"
}

# Other spellings of a skill
SKILL_ALIASES = {
    "node.js": ["nodejs", "node js"],
    "rest api": ["rest apis", "restful api", "restful apis"],
    "javascript": ["java script", "js"],
    "react": ["reactjs"],
    "c++": ["cpp"],
    "c#": ["c sharp"],
    "postgresql": ["postgres"]
}

# Used only to tell YouTube which language to prefer
VIDEO_LANGUAGES = {
    "english": "en", "tamil": "ta", "hindi": "hi", "telugu": "te",
    "kannada": "kn", "malayalam": "ml", "bengali": "bn",
    "marathi": "mr", "gujarati": "gu", "punjabi": "pa", "urdu": "ur"
}

LEARNING_WORDS = re.compile(
    r"tutorial|course|learn|beginner|advanc|explain|guide|lesson|class|"
    r"introduction|basics|interview|training|crash|full|project|program|coding",
    re.IGNORECASE
)


def skills_in(text):
    return [
        skill for skill in KNOWN_SKILLS
        if skill_matches([skill] + SKILL_ALIASES.get(skill, []), text)
    ]


def fetch_skill_videos(query):
    key = query.lower()
    cached = youtube_cache.get(key)

    # Cache for 24 hours: the free daily search limit is small
    if cached and time.time() - cached["time"] < 86400:
        return cached["videos"]

    params = {
        "key": YOUTUBE_API_KEY,
        "part": "snippet",
        "type": "video",
        "q": query,                  # exactly what the student asked for
        "maxResults": 24,
        "safeSearch": "strict",
        "videoEmbeddable": "true"
    }

    for name, code in VIDEO_LANGUAGES.items():
        if name in key.split():
            params["relevanceLanguage"] = code

    response = requests.get(
        "https://www.googleapis.com/youtube/v3/search",
        params=params,
        timeout=15
    )
    response.raise_for_status()

    wanted = skills_in(query)
    videos = []

    # YouTube's order is kept
    for item in response.json().get("items", []):
        video_id = item.get("id", {}).get("videoId")
        snippet = item.get("snippet", {})
        title = html.unescape(snippet.get("title", ""))
        text = title + " " + html.unescape(snippet.get("description", ""))

        # Drop only results that are clearly not lessons on this skill
        related = set(wanted) & set(skills_in(text))

        if video_id and related and LEARNING_WORDS.search(text):
            videos.append({
                "id": video_id,
                "title": title,
                "channel": html.unescape(snippet.get("channelTitle", "")),
                "thumbnail": snippet.get("thumbnails", {})
                                    .get("medium", {}).get("url", "")
            })

    youtube_cache[key] = {"time": time.time(), "videos": videos}
    return videos


@app.route("/video-learning")
def video_learning():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("user_type") != "job_seeker":
        return redirect(url_for("dashboard"))

    connection = None
    cursor = None
    user_skills = []
    missing = []

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT skills FROM users WHERE user_id = %s",
            (session["user_id"],)
        )
        row = cursor.fetchone() or {}
        owned = {
            skill.strip().lower()
            for skill in (row.get("skills") or "").split(",")
            if skill.strip()
        }
        user_skills = [skill for skill in KNOWN_SKILLS if skill in owned]

        cursor.execute("""
            SELECT job_title, job_description
            FROM jobs
            ORDER BY job_id DESC
            LIMIT 100
        """)

        demand = {}

        for job in cursor.fetchall():
            text = f"{job['job_title']} {job['job_description']}"

            for skill in skill_matches(KNOWN_SKILLS, text):
                if skill not in owned:
                    demand[skill] = demand.get(skill, 0) + 1

        missing = sorted(demand, key=demand.get, reverse=True)[:8]

    except mysql.connector.Error as error:
        # The videos still work without recommendations
        print("Video learning error:", error)

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

    return render_template(
        "video_learning.html",
        data={
            "userId": session["user_id"],
            "recommended": missing,
            "mine": user_skills,
            "all": KNOWN_SKILLS
        }
    )


@app.route("/video-learning/videos")
def video_learning_videos():

    if "user_id" not in session or session.get("user_type") != "job_seeker":
        return jsonify({"error": "Please log in as a job seeker."}), 401

    query = " ".join(request.args.get("q", "").split())

    if not query or len(query) > 100:
        return jsonify({"error": "Please type what you want to learn (up to 100 characters)."}), 400

    # Only searches that name a skill are allowed
    skills = skills_in(query)

    if not skills:
        return jsonify({
            "error": "Please include a skill, for example: "
                     "python advanced course in tamil"
        }), 400

    # A skill button sends just the skill name
    if query.lower() in KNOWN_SKILLS:
        query = f"{VIDEO_SEARCH_TERMS.get(query.lower(), query)} tutorial"

    language = request.args.get("language", "").lower()

    # Add the dropdown language unless the student already typed one
    if language in VIDEO_LANGUAGES and not (
        set(query.lower().split()) & set(VIDEO_LANGUAGES)
    ):
        query += f" in {language}"

    if not YOUTUBE_API_KEY:
        return jsonify({"error": "YOUTUBE_API_KEY is missing from the .env file."}), 503

    try:
        return jsonify({"videos": fetch_skill_videos(query)})

    except (requests.RequestException, ValueError) as error:
        # Do not print the error itself: its web address contains the API key
        status = getattr(getattr(error, "response", None), "status_code", None)
        print("YouTube API error:", type(error).__name__, status)

        return jsonify({
            "error": "Videos are unavailable. The API key may be wrong "
                     "or today's limit may be used up."
        }), 502


# Run Application
if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")