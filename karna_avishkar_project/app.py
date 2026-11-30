
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import mysql.connector
from mysql.connector import Error
import os
import uuid

app = Flask(__name__)
app.secret_key = "karna-avishkar-secret-key"


# DATABASE CONNECTION
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Dbms@123",
        database="karna_avishkar"
    )


# IMAGE UPLOAD SETTINGS
UPLOAD_FOLDER = os.path.join("static", "uploads")
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# HOME PAGE
@app.route("/")
def home():
    return render_template("index.html")


@app.route("/login")
def login():
    return redirect(url_for("donor_login"))


@app.route("/register")
def register():
    return redirect(url_for("donor_register"))


# DONOR REGISTRATION
@app.route("/donor_register", methods=["GET", "POST"])
def donor_register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        phone = request.form["phone"]
        password = generate_password_hash(request.form["password"])

        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO users (name, email, phone, password_hash)
                VALUES (%s, %s, %s, %s)
            """, (name, email, phone, password))

            conn.commit()
            flash("Donor registration successful!")
            return redirect(url_for("donor_login"))

        except Error as e:
            conn.rollback()
            print("DONOR REGISTRATION ERROR:", e)
            flash("Email already registered or registration failed.")

        finally:
            cursor.close()
            conn.close()

    return render_template("donor_register.html")


# DONOR LOGIN
@app.route("/donor_login", methods=["GET", "POST"])
def donor_login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM users WHERE email = %s",
            (email,)
        )
        user = cursor.fetchone()

        cursor.close()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["role"] = "donor"

            return redirect(url_for("donor_dashboard"))

        flash("Invalid donor email or password.")

    return render_template("donor_login.html")


# DONOR DASHBOARD
@app.route("/donor_dashboard")
def donor_dashboard():
    if "user_id" not in session:
        flash("Please login as a donor first.")
        return redirect(url_for("donor_login"))

    return render_template("donor_dashboard.html")


# RECEIVER REGISTRATION
@app.route("/receiver_register", methods=["GET", "POST"])
def receiver_register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        phone = request.form["phone"]
        password = generate_password_hash(request.form["password"])
        address = request.form["address"]

        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO receivers
                (name, email, phone, password, address)
                VALUES (%s, %s, %s, %s, %s)
            """, (name, email, phone, password, address))

            conn.commit()
            flash("Receiver registration successful!")
            return redirect(url_for("receiver_login"))

        except Error as e:
            conn.rollback()
            print("RECEIVER REGISTRATION ERROR:", e)
            flash("Email already registered or registration failed.")

        finally:
            cursor.close()
            conn.close()

    return render_template("receiver_register.html")


# RECEIVER LOGIN
@app.route("/receiver_login", methods=["GET", "POST"])
def receiver_login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM receivers WHERE email = %s",
            (email,)
        )
        receiver = cursor.fetchone()

        cursor.close()
        conn.close()

        password_ok = False

        if receiver:
            try:
                password_ok = check_password_hash(
                    receiver["password"], password
                )
            except (ValueError, TypeError):
                password_ok = receiver["password"] == password

        if receiver and password_ok:
            session["receiver_id"] = receiver["id"]
            session["receiver_name"] = receiver["name"]
            session["role"] = "receiver"

            return redirect(url_for("receiver_dashboard"))

        flash("Invalid receiver email or password.")

    return render_template("receiver_login.html")


# RECEIVER DASHBOARD
@app.route("/receiver_dashboard")
def receiver_dashboard():
    if "receiver_id" not in session:
        return redirect(url_for("receiver_login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    receiver_id = session["receiver_id"]

    try:
        # SHOW ITEM STATUS FOR THIS RECEIVER
        cursor.execute("""
            SELECT
                donations.*,
                users.name AS donor_name,

                CASE
                    WHEN EXISTS (
                        SELECT 1
                        FROM item_requests
                        WHERE item_requests.donation_id = donations.id
                          AND item_requests.requester_id = %s
                          AND item_requests.status = 'Accepted'
                    )
                    THEN 'Received'

                    WHEN donations.status = 'Available'
                    THEN 'Available'

                    ELSE 'Not Available'
                END AS display_status

            FROM donations

            JOIN users
                ON donations.donor_id = users.id

            WHERE donations.category IN ('Books', 'Clothes')

            ORDER BY donations.id DESC
        """, (receiver_id,))

        donations = cursor.fetchall()

        # ITEMS COLLECTED BY THIS RECEIVER
        cursor.execute("""
            SELECT
                item_requests.*,
                donations.title,
                donations.category,
                donations.image,
                users.name AS donor_name,
                users.phone AS donor_phone

            FROM item_requests

            JOIN donations
                ON item_requests.donation_id = donations.id

            JOIN users
                ON donations.donor_id = users.id

            WHERE item_requests.requester_id = %s
              AND item_requests.status = 'Accepted'

            ORDER BY item_requests.id DESC
        """, (receiver_id,))

        my_requests = cursor.fetchall()

        # COUNT COLLECTED ITEMS
        cursor.execute("""
            SELECT COUNT(DISTINCT donation_id) AS total
            FROM item_requests
            WHERE requester_id = %s
              AND status = 'Accepted'
        """, (receiver_id,))

        result = cursor.fetchone()
        collected_count = result["total"]

    finally:
        cursor.close()
        conn.close()

    return render_template(
        "receiver_dashboard.html",
        donations=donations,
        my_requests=my_requests,
        collected_count=collected_count,
        remaining_items=max(0, 2 - collected_count)
    )


# DONATE AN ITEM
@app.route("/donate", methods=["GET", "POST"])
def donate():
    if "user_id" not in session:
        return redirect(url_for("donor_login"))

    if request.method == "POST":
        title = request.form["title"]
        category = request.form["category"]
        description = request.form["description"]
        item_condition = request.form["item_condition"]
        location = request.form["location"]
        contact = request.form["contact"]

        if category not in ["Books", "Clothes"]:
            flash("Please select Books or Clothes only.")
            return redirect(url_for("donate"))

        image_file = request.files.get("item_image")

        if not image_file or image_file.filename == "":
            flash("Please upload an item photo.")
            return redirect(url_for("donate"))

        original_name = secure_filename(image_file.filename)
        extension = os.path.splitext(original_name)[1].lower()
        image_name = str(uuid.uuid4()) + extension

        image_path = os.path.join(
            app.config["UPLOAD_FOLDER"], image_name
        )
        image_file.save(image_path)

        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO donations
                (donor_id, title, category, description,
                 item_condition, location, contact, status, image)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                session["user_id"],
                title,
                category,
                description,
                item_condition,
                location,
                contact,
                "Available",
                image_name
            ))

            conn.commit()
            flash("Donation posted successfully!")
            return redirect(url_for("my_donations"))

        except Error as e:
            conn.rollback()
            print("DONATION ERROR:", e)
            flash("Donation could not be posted.")

        finally:
            cursor.close()
            conn.close()

    return render_template("donate.html")


# MY DONATIONS
@app.route("/my_donations")
@app.route("/my_donations/<category>")
def my_donations(category=None):
    if "user_id" not in session:
        return redirect(url_for("donor_login"))

    categories = ["Books", "Clothes"]

    if category is None:
        return render_template(
            "my_donations.html",
            categories=categories,
            donations=[],
            selected_category=None
        )

    if category not in categories:
        flash("Invalid donation category.")
        return redirect(url_for("my_donations"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM donations
            WHERE donor_id = %s
              AND category = %s
            ORDER BY id DESC
        """, (session["user_id"], category))

        donations = cursor.fetchall()

    finally:
        cursor.close()
        conn.close()

    return render_template(
        "my_donations.html",
        categories=categories,
        donations=donations,
        selected_category=category
    )


# OLD RECEIVER REQUESTS PAGE
# DIRECT COLLECTION IS USED NOW
@app.route("/receiver_requests")
def receiver_requests():
    if "user_id" not in session:
        return redirect(url_for("donor_login"))

    return redirect(url_for("track_history"))


# DONOR TRACK HISTORY
@app.route("/track_history")
def track_history():

    if "user_id" not in session:
        return redirect(url_for("donor_login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                item_requests.id AS request_id,
                item_requests.status,

                COALESCE(
                    item_requests.decision_at,
                    item_requests.requested_at
                ) AS requested_at,

                donations.title,
                donations.category,

                receivers.name AS receiver_name,
                receivers.phone AS phone,
                receivers.address AS address

            FROM item_requests

            JOIN donations
                ON item_requests.donation_id = donations.id

            JOIN receivers
                ON item_requests.requester_id = receivers.id

            WHERE donations.donor_id = %s
              AND item_requests.status = 'Accepted'

            ORDER BY item_requests.id DESC
        """, (session["user_id"],))

        history = cursor.fetchall()

    except Error as e:
        print("TRACK HISTORY ERROR:", e)
        flash("Unable to load donation tracking history.")
        history = []

    finally:
        cursor.close()
        conn.close()

    return render_template(
        "track_history.html",
        history=history
    )


# GET THIS ITEM - DIRECT COLLECTION
# MAXIMUM 2 ITEMS PER RECEIVER
@app.route("/request_donation/<int:donation_id>", methods=["POST"])
def request_donation(donation_id):

    if "receiver_id" not in session:
        return redirect(url_for("receiver_login"))

    conn = get_db_connection()
    cursor = conn.cursor()

    receiver_id = session["receiver_id"]

    try:
        # LOCK RECEIVER ROW
        cursor.execute("""
            SELECT id
            FROM receivers
            WHERE id = %s
            FOR UPDATE
        """, (receiver_id,))

        receiver = cursor.fetchone()

        if not receiver:
            conn.rollback()
            flash("Receiver account not found.")
            return redirect(url_for("receiver_login"))

        # COUNT ALREADY COLLECTED ITEMS
        cursor.execute("""
            SELECT COUNT(DISTINCT donation_id)
            FROM item_requests
            WHERE requester_id = %s
              AND status = 'Accepted'
        """, (receiver_id,))

        result = cursor.fetchone()
        collected_count = result[0] if result else 0

        # MAXIMUM 2 ITEMS TOTAL
        if collected_count >= 2:
            conn.rollback()
            flash(
                "You have already collected 2 items. "
                "Please give others a chance."
            )
            return redirect(url_for("receiver_dashboard"))

        # LOCK SELECTED DONATION
        cursor.execute("""
            SELECT id
            FROM donations
            WHERE id = %s
              AND category IN ('Books', 'Clothes')
              AND status = 'Available'
            FOR UPDATE
        """, (donation_id,))

        donation = cursor.fetchone()

        if not donation:
            conn.rollback()
            flash("Sorry! This item is Not Available.")
            return redirect(url_for("receiver_dashboard"))

        # CHECK EXISTING ROW
        cursor.execute("""
            SELECT id
            FROM item_requests
            WHERE donation_id = %s
              AND requester_id = %s
            FOR UPDATE
        """, (donation_id, receiver_id))

        existing_request = cursor.fetchone()

        # MARK DONATION AS DONATED
        cursor.execute("""
            UPDATE donations
            SET status = 'Donated'
            WHERE id = %s
              AND status = 'Available'
        """, (donation_id,))

        if cursor.rowcount != 1:
            conn.rollback()
            flash("Sorry! This item is Not Available.")
            return redirect(url_for("receiver_dashboard"))

        # ASSIGN ITEM TO THIS RECEIVER
        if existing_request:
            cursor.execute("""
                UPDATE item_requests
                SET status = 'Accepted',
                    decision_at = NOW()
                WHERE id = %s
            """, (existing_request[0],))

        else:
            cursor.execute("""
                INSERT INTO item_requests
                (donation_id, requester_id, status, decision_at)
                VALUES (%s, %s, 'Accepted', NOW())
            """, (donation_id, receiver_id))

        # CLOSE OLD PENDING ROWS FOR OTHER RECEIVERS
        cursor.execute("""
            UPDATE item_requests
            SET status = 'Rejected',
                decision_at = NOW()
            WHERE donation_id = %s
              AND requester_id != %s
              AND status = 'Pending'
        """, (donation_id, receiver_id))

        conn.commit()

        flash("Success! This item has been collected by you.")

    except Error as e:
        conn.rollback()
        print("GET ITEM DATABASE ERROR:", e)
        flash("Something went wrong. Please try again.")

    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("receiver_dashboard"))


# OLD ACCEPT / REJECT LINKS
# NO APPROVAL PROCESS IS USED
@app.route("/update_request/<int:request_id>/<action>")
def update_request(request_id, action):

    if "user_id" not in session:
        return redirect(url_for("donor_login"))

    flash("Direct item collection is enabled. No approval is required.")
    return redirect(url_for("track_history"))


# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out successfully.")
    return redirect(url_for("home"))


if __name__ == "__main__":
    app.run(debug=True)
