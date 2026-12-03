# For God so loved the world that he gave his one and only Son, that whoever believes in him shall not perish
# but have eternal life.

from flask import Flask, render_template, request, redirect, url_for, session, make_response, jsonify
from datetime import *
from dataclasses import dataclass
import pytz
import bcrypt
import uuid
import random
import math
import secrets
import string
import re
from db import *

# python liftingTracker/lsdapp.py
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY")
app.permanent_session_lifetime = timedelta(days=30)

DATE_FORMATS = {
    0: "%m-%d-%Y", # Month-Day-Year   -> 07-29-2026
    1: "%m/%d/%Y",
    2: "%d-%m-%Y", # Day-Month-Year   -> 29-07-2026
    3: "%d/%m/%Y",
    4: "%Y-%m-%d", # Year-Month-Day   -> 2026-07-29 (same as ISO)
    5: "%Y/%m/%d",
}

ALLOWED_TEXT = re.compile(r"[A-Za-z0-9 .,!?'-/=+]*")

def iso_to_display(iso_str: str, fmt: int) -> str:
    d = datetime.strptime(iso_str, "%Y-%m-%d")
    return d.strftime(DATE_FORMATS[int(fmt)])

def display_to_iso(display_str: str, fmt: int) -> str:
    d = datetime.strptime(display_str, DATE_FORMATS[int(fmt)])
    return d.strftime("%Y-%m-%d")

def hashPassword(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def isOpen(exercises, order):
    for i in range(len(exercises)):
        if exercises[i]['order'] == order:
            return False
    return True

# check helper functions

def check_date(date_string, fmt):
    # print("foiewiewioew")
    # print(fmt)
    # print(date_string)
    # print(DATE_FORMATS[1])
    fmt = DATE_FORMATS[int(fmt)]
    if not date_string:
        return False
    try:
        datetime.strptime(date_string, fmt)
        return True
    except ValueError:
        return False

def check_ranges1(min, max):
    if (not min) or (not max):
        # print(f"1: {min}, {max}")
        return False
    elif (min[-1] == ",") or (max[-1] == ","):
        # print(f"2: {min[-1]}, {max[-1]}")
        return False
    else:
        for i in range(len(min)):
            if (not min[i].isdigit()) and (min[i] != ","):
                # print(f"3: {min[i]}")
                return False

        for i in range(len(max)):
            if (not max[i].isdigit()) and (max[i] != ","):
                # print(f"3: {max[i]}")
                return False

    return True

def check_rep_range(repRange, numSets):
    try:
        parts = [int(x.strip()) for x in str(repRange).split(",")]

        if len(parts) >= numSets:
            return parts[:numSets]
        else:
            return parts + [parts[-1]] * (numSets - len(parts))
    except ValueError:
        return []

def check_ranges2(min, max):
    if len(min) != 0 and len(max) != 0:
        for i in range(len(min)):
            if min[i] > max[i]:
                return False
    return True

def check_text(text, max_length=100):
    """Return True if text is non-empty, short enough, and uses only allowed characters."""
    if not isinstance(text, str):
        return False
    text = text.strip()
    if len(text) > max_length:
        return False

    return ALLOWED_TEXT.fullmatch(text) is not None

def check_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))

# get helper functions

def get_best_entry(data, program, exercise, set_num):
    best_1rm = 0

    for row in data:
        if (row["program_name"] == program and row["exercise_name"] == exercise and
                int(row["set_num"]) == int(set_num)):
            if row["one_rm"] > best_1rm:
                best_1rm = row["one_rm"]

    return best_1rm

def get_occurrences(data, program, exercise, set_num, direction=0):
    if direction == 2:
        acc = 1
        for row in reversed(data):
            if (row["program_name"] == program and row["exercise_name"] == exercise and
                    int(row["set_num"]) == int(set_num)):
                if row["diff_weight"] == 0:
                    acc += 1
                else:
                    return acc

    else:
        acc = 0
        for row in reversed(data):
            if (row["program_name"] == program and row["exercise_name"] == exercise and
                    int(row["set_num"]) == int(set_num)):

                if direction == -1: # if 1rm is regressing
                    if row["diff"] < 0:
                        acc += 1
                    else:
                        return acc
                elif direction == 0: # if 1rm is stagnating
                    if row["diff"] == 0:
                        acc += 1
                    else:
                        return acc
                elif direction == 1: # if 1rm is improving
                    if row["diff"] > 0:
                        acc += 1
                    else:
                        return acc

    return acc

def get_last_entry(data, program, exercise, set_num, back = 0):
    acc = 0
    for row in reversed(data):
        if row["program_name"] == program and row["exercise_name"] == exercise:
            if set_num == -1 or int(row["set_num"]) == set_num:
                if acc == back:
                    return row
                acc += 1

    return None

def get_date_entry(data, program, exercise, set_num, date):
    for row in reversed(data):
        if (row["program_name"] == program and row["exercise_name"] == exercise and
                int(row["set_num"]) == int(set_num) and row["date"] == date):
            return row

    return None

def get_last_entered_log(user_id, program=None):
    query = supabase.table("logs").select("*").eq("user_id", user_id)
    if program:
        query = query.eq("program_name", program)
    data = query.order("id", desc=True).limit(1).execute().data
    return data[0] if data else None

def get_date(data, updated_id, direction=1):
    if direction == 1: # gets the row made after id call
        prev = None
        for row in reversed(data):
            if row["id"] == updated_id:
                return prev
            prev = row
        return None
    else: # gets the row made before id call
        acc = 0
        for row in reversed(data):
            if acc == 1:
                return row
            if row["id"] == updated_id:
                acc += 1
        return None

def get_open_id(data):
    # id = 1
    id = data[-1]["id"] + 1

    # for i in data:
    #     if i["id"] == id:
    #         id += 1
    #     else:
    #         break

    return id

def get_diff(data, program, exercise, set_num, current, max=0):
    for row in reversed(data):
        if (row["program_name"] == program and
                row["exercise_name"] == exercise and
                int(row["set_num"]) == int(set_num) and max == 0):
            return round(current - float(row["one_rm"]), 3)
        elif (row["program_name"] == program and
                row["exercise_name"] == exercise and
                int(row["set_num"]) == int(set_num) and max == 1):
            return round(current - float(row["weight"]), 3)
    return 0

def get_1rm(weight: float, reps: int, formula=0) -> float:
    if formula == 0: # epley
        return weight * (1 + (float(reps) / 30))
    elif formula == 1: # brzycki
        return weight * (36 / (37 - float(reps)))
    elif formula == 2: # lombardi
        return weight * (float(reps) ** 0.1)
    elif formula == 3: # O'Conner
        return weight * (1 + (float(reps) / 40))
    elif formula == 4: # Mayhew
        return (100 * weight) / (52.2 + 41.9 * math.exp(-0.055 * float(reps)))
    else: # volume
        return weight * float(reps)

def get_weight_1rm(one_rm: float, reps: int, formula=0) -> float:
    if formula == 0: # epley
        return one_rm / (1 + (float(reps) / 30))
    elif formula == 1: # brzycki
        return one_rm / (36 / (37 - float(reps)))
    elif formula == 2: # lombardi
        return one_rm / (float(reps) ** 0.1)
    elif formula == 3: # O'Conner
        return one_rm / (1 + (float(reps) / 40))
    elif formula == 4: # Mayhew
        return (one_rm * (52.2 + 41.9 * math.exp(-0.055 * float(reps)))) / 100
    else: # volume
        return one_rm / float(reps)

# generate helper functions

def generate_report(user_data, exercises, selected, last_entries, prev_entries, newPRs, highlight, highlight_per,
                    heaviest, date_last, date_format, narrator):
    import random

    prd = newPRs
    exercise_names = [ex["exercise_name"] for ex in exercises]

    declined = []
    improved = []
    stagnant = []
    increased = []
    decreased = []

    for ex in exercises:
        key = f"{ex['exercise_name']}_1"
        last = last_entries.get(key)
        prev = prev_entries.get(key)

        if not last or not prev:
            continue

        delta = last["diff"]
        weight_change = last["diff_weight"]
        if delta > 0:
            improved.append(last)
        elif delta < 0:
            declined.append(last)
        else:
            stagnant.append(last)

        if weight_change > 0:
            increased.append(last)
        elif weight_change < 0:
            decreased.append(last)

    total = len(exercise_names)
    numQuality = 1.0 - (len(declined) / total) + (len(improved) / total)
    if numQuality >= .75:
        quality = "excellent"
    elif numQuality >= .5:
        quality = "good"
    elif numQuality >= .25:
        quality = "okay"
    else:
        quality = "poor"

    excellent = ["a marked", "a substantial", "a significant", "a considerable", "a notable"]
    good = ["a clear", "a meaningful", "a visible", "a distinct", "a measurable"]
    okay = ["some", "a moderate", "a partial", "a mild", "a slight"]
    poor = ["a minor", "a marginal", "a negligible", "a barely noticeable", "a trivial"]
    bad = ["an imperceptible", "a questionable", "a dubious", "a supposed", "an alleged"]

    def pick_adj(count, total):
        ratio = count / total
        if ratio >= .8:
            return random.choice(excellent)
        elif ratio >= .6:
            return random.choice(good)
        elif ratio >= .4:
            return random.choice(okay)
        elif ratio >= .2:
            return random.choice(poor)
        else:
            return random.choice(bad)

    def list_exercises(lst):
        if len(lst) == 1:
            return f"{lst[0]['exercise_name']} for {lst[0]['weight']} lbs and {lst[0]['reps']} reps"
        elif len(lst) == 2:
            return (f"{lst[0]['exercise_name']} for {lst[0]['weight']} lbs and {lst[0]['reps']} reps "
                    f"and {lst[1]['exercise_name']} for {lst[1]['weight']} lbs and {lst[1]['reps']} reps")
        else:
            parts = [f"{entry['exercise_name']} for {entry['weight']} lbs and {entry['reps']} reps" for entry in lst]
            return ", ".join(parts[:-1]) + f", and {parts[-1]}" # haha

    reports = []
    report = ""

    # Opening
    pr_ratio = len(prd) / total if total > 0 else 0

    # Overall + highlight + heaviest
    highlight_name = highlight["exercise_name"] if highlight else None
    highlight_weight = highlight["weight"] if highlight else None
    highlight_reps = highlight["reps"] if highlight else None
    heaviest_name = heaviest["exercise_name"] if heaviest else None
    heaviest_weight = heaviest["weight"] if heaviest else None
    heaviest_reps = heaviest["reps"] if heaviest else None

    overall = f"Overall {selected} on {date_last} was {'an' if quality == 'excellent' else 'a'} {quality} {selected} day"
    details = []
    if highlight_name:
        details.append(f"{highlight_name} was the highlight today, improving by {round(highlight_per * 100, 1)}% at {highlight_weight} lbs for {highlight_reps} reps")
    if heaviest_name and heaviest_weight:
        details.append(f"{heaviest_name} was the heaviest exercise at {heaviest_weight} lbs for {heaviest_reps} reps")

    if details:
        overall += ", " + " and ".join(details) + "."
    else:
        overall += "."

    if report:
        connector = " And" if pr_ratio > 0 else " But"
        report += f"{connector} {overall} "
    else:
        report += f"{overall} "
    reports.append(report)

    # Regression
    if declined:
        report = f"There was {pick_adj(len(declined), total)} amount of regression compared to last session, "
        report += f"as {'1 exercise declined' if len(declined) == 1 else f'{len(declined)} exercises declined'} "
        report += f"in the first set out of {total} total — {list_exercises(declined)} {'regressed' if len(declined) > 1 else 'regressed'}."
        streaks = []

        for exercise in declined:
            streak = get_occurrences(user_data, selected, exercise["exercise_name"], 1, -1)

            if streak > 1:
                streaks.append((exercise["exercise_name"], streak))

        if len(streaks) == 1:
            report += f" Worth noting, {streaks[0][0]} has now declined for {streaks[0][1]} straight sessions."
        elif len(streaks) == 2:
            report += (f" Both {streaks[0][0]} and {streaks[1][0]} have been recurring regressors, "
                       f"declining for {streaks[0][1]} and {streaks[1][1]} sessions respectively.")
        elif len(streaks) > 2:
            streak_parts = [f"{ex} ({n} sessions)" for ex, n in streaks]
            joined = ", ".join(streak_parts[:-1]) + f", and {streak_parts[-1]}"
            report += f" Several exercises have been on a declining streak: {joined}."
        reports.append(report)

    # Stagnation
    if stagnant:
        if declined:
            report = "There was also"
        else:
            report = "There was"
        report += f" {pick_adj(len(stagnant), total)} amount of stagnation compared to last session, "
        report += f"as {'1 exercise was' if len(stagnant) == 1 else f'{len(stagnant)} exercises were'} flat "
        report += f"in the first set out of {total} — {list_exercises(stagnant)} didn't move."

        streaks = []
        for exercise in stagnant:
            streak = get_occurrences(user_data, selected, exercise["exercise_name"], 1, 0)
            if streak > 1:
                streaks.append((exercise["exercise_name"], streak))

        if len(streaks) == 1:
            report += f" Worth noting, {streaks[0][0]} has now been stagnant for {streaks[0][1]} straight sessions."
        elif len(streaks) == 2:
            report += (f" Both {streaks[0][0]} and {streaks[1][0]} have been stagnant, "
                       f"being so for {streaks[0][1]} and {streaks[1][1]} sessions respectively.")
        elif len(streaks) > 2:
            streak_parts = [f"{ex} ({n} sessions)" for ex, n in streaks]
            joined = ", ".join(streak_parts[:-1]) + f", and {streak_parts[-1]}"
            report += f" Several exercises have been on a stagnation streak: {joined}."
        reports.append(report)

    # Improvement
    if improved:
        if declined and stagnant:
            report = "However there was"
        elif declined or stagnant:
            report = "But there was also"
        else:
            report = "There was"
        report += f" {pick_adj(len(improved), total)} amount of improvement compared to last session, "
        report += f"as {'1 exercise improved' if len(improved) == 1 else f'{len(improved)} exercises improved'} "
        report += f"in the first set out of {total} — {list_exercises(improved)} improved."

        streaks = []
        for exercise in improved:
            streak = get_occurrences(user_data, selected, exercise["exercise_name"], 1, 1)
            if streak > 1:
                streaks.append((exercise["exercise_name"], streak))

        if len(streaks) == 1:
            report += f" Good work, {streaks[0][0]} has now been improving for {streaks[0][1]} straight sessions."
        elif len(streaks) == 2:
            report += (f" Both {streaks[0][0]} and {streaks[1][0]} have been improving, "
                       f"being so for {streaks[0][1]} and {streaks[1][1]} sessions respectively.")
        elif len(streaks) > 2:
            streak_parts = [f"{ex} ({n} sessions)" for ex, n in streaks]
            joined = ", ".join(streak_parts[:-1]) + f", and {streak_parts[-1]}"
            report += f" Several exercises have been on an improvement streak: {joined}."
        reports.append(report)

    if increased or decreased:
        if declined and stagnant:
            report = "However there was"
        elif declined or stagnant:
            report = "But there was also"
        else:
            report = "There was"

        total_changed = len(increased) + len(decreased)
        report += f" {pick_adj(total_changed, total)} instances of weight change compared to last session, "
        report += f"as {'1 exercise changed' if total_changed == 1 else f'{total_changed} exercises changed'} "
        report += f"in the first set out of {total}"

        if increased and decreased:
            report += f" — {list_exercises(increased)} increased in weight and {list_exercises(decreased)} decreased in weight."
        elif increased:
            report += f" — {list_exercises(increased)} increased in weight."
        else:
            report += f" — {list_exercises(decreased)} decreased in weight."

        dni = []
        ind = []

        for exercise in increased:
            if exercise in declined:
                ind.append(exercise)

        for exercise in decreased:
            if exercise in improved:
                dni.append(exercise)

        if ind:
            report += (f" Do note that out of the exercises that declined in 1RM values, {list_exercises(declined)}, "
                       f"{len(ind)} of them also increased in weight — {list_exercises(ind)}, which you may wish to dismiss.")

        if dni:
            report += (f" Do note that out of the exercises that improved in 1RM values, {list_exercises(improved)}, "
                       f"{len(dni)} of them also decreased in weight — {list_exercises(dni)}, which you may wish to dismiss.")

        streaks = []
        for exercise in improved:
            streak = get_occurrences(user_data, selected, exercise["exercise_name"], 1, 1)
            if streak > 1:
                streaks.append((exercise["exercise_name"], streak))

        if len(streaks) == 1:
            report += f" Good work, {streaks[0][0]} has now been improving for {streaks[0][1]} straight sessions."
        elif len(streaks) == 2:
            report += (f" Both {streaks[0][0]} and {streaks[1][0]} have been improving, "
                       f"being so for {streaks[0][1]} and {streaks[1][1]} sessions respectively.")
        elif len(streaks) > 2:
            streak_parts = [f"{ex} ({n} sessions)" for ex, n in streaks]
            joined = ", ".join(streak_parts[:-1]) + f", and {streak_parts[-1]}"
            report += f" Several exercises have been on an improvement streak: {joined}."
        reports.append(report)

    # Notes
    notes = []
    for ex in exercises:
        for s in range(1, int(ex["num_sets"]) + 1):
            key = f"{ex['exercise_name']}_{s}"
            last = last_entries.get(key)
            if last and last["notes"] != "":
                notes.append(last)

    if notes:
        report = " Some notes were made this session —"
        for i, entry in enumerate(notes):
            note_text = f" on {entry['exercise_name']} where you lifted {entry['weight']} lbs for {entry['reps']} reps, you wrote \"{entry['notes']}\""
            if i < len(notes) - 1:
                report += note_text + ","
            else:
                report += note_text + "."
        reports.append(report)

    # Closing

    return reports

def generate_recommendation(max_rep_range: int, min_rep_range: int, last_weight: float, last_reps: int,
                            last_one_rm: float, base: float, increment: float, imprv_coef: float, formula: int) -> tuple:
    if last_reps >= (max_rep_range * (1 + imprv_coef)):
        return max(round((get_weight_1rm(last_one_rm, min_rep_range, formula) - last_weight) / increment)
                     * increment + last_weight, base), min_rep_range
    elif last_reps < ((min_rep_range - 1) * (1 - imprv_coef)):
        return max(round((get_weight_1rm(last_one_rm, max_rep_range, formula) - last_weight) / increment)
                     * increment + last_weight, base), max_rep_range
    elif last_reps >= max_rep_range:
        return last_weight + increment, min_rep_range
    elif last_reps < min_rep_range - 1:
        return last_weight - increment, max_rep_range
    else:
        return last_weight, last_reps + 1

def generate_weight_breakdown(weight, base):
    if base == 0:
        return f"{weight / 2} lbs on each side."
    elif (weight - base) == 0:
        return "Only the bar."
    else:
        plates = [45.0, 25.0, 10.0, 5.0, 2.5]
        acc = []
        weight = (weight - base) / 2

        for i in range(len(plates)):
            count = weight // plates[i]
            if count > 0:
                acc.append(f'{int(weight // plates[i])} x {plates[i]}')
                if (count * plates[i]) == weight:
                    break
                else:
                    weight = weight % plates[i]

        if len(acc) == 2:
            acc.append(None)
            acc[1], acc[2] = " and ", acc[1]

        elif len(acc) > 1:
            for i in range(len(acc)):
                if i != len(acc) - 1:
                    acc[i] = acc[i] + ", "
                else:
                    acc[i] = "and " + acc[i]
        else:
            return "Weight too small."

        acc.append(" on each side.")

        return f"{base} lb bar + " + "".join(acc)

def generate_code(id):
    suffix1 = "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(3))
    suffix2 = "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(3))
    return f"{id:x}-{suffix1}-{suffix2}"

@app.route("/", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("home"))

    error_message = None
    success_message = None

    if request.method == "POST":
        action = request.form.get("action")
        users = getAllUsers()

        if action == "login":
            username = request.form.get("username")
            password = request.form.get("password")

            user = next((u for u in users if u["username"] == username), None)
            if not check_text(username):
                error_message = "Invalid character(s) in username input."
            elif not check_text(password):
                error_message = "Invalid character(s) in password input."
            elif user and check_password(password, user["password"]):
                session.permanent = True
                session["user_id"] = user["user_id"]
                session["username"] = user["username"]
                session["settings"] = {
                    "narrator": user.get("narrator", "default"),
                    "quick_indexing": bool(int(user.get("quick_indexing", 1))),
                }
                return redirect(url_for("home"))
            else:
                error_message = "Invalid username or password."

        elif action == "register":
            new_username = request.form.get("new_username")
            new_password = request.form.get("new_password")
            confirm = request.form.get("confirm_password")

            if not check_text(new_username):
                error_message = "Invalid character(s) in username input."
            elif not check_text(new_password):
                error_message = "Invalid character(s) in password input."
            elif not check_text(confirm):
                error_message = "Invalid character(s) in confirm password input."
            elif not new_username or not new_password:
                error_message = "Please fill in all fields."
            elif new_password != confirm:
                error_message = "Passwords don't match."
            elif any(u["username"] == new_username for u in users):
                error_message = "Username already taken."
            else:
                new_id = getNextUserId()
                appendUser({
                    "username": new_username,
                    "password": hashPassword(new_password),
                    "user_id": new_id,
                    "narrator": "default",
                    "quick_indexing": 1,
                    "quick_resume": 1,
                    "date_format": 1,
                    "show_rep": 1,
                    "show_last": 1,
                    "show_last_breakdown": 0,
                    "show_rec": 1,
                    "show_rec_breakdown": 0,
                    "show_streak": 1,
                    "show_streak_weight": 0,
                    "weight_autofill": 1,
                    "reps_autofill": 1,
                    "weight_autofill_absent": 1,
                    "reps_autofill_absent": 1,
                    "improvement_coef":0.25,
                    "log_all_preference":2
                })
                success_message = "Account created! You can now log in."

    return render_template("login.html", error_message=error_message, success_message=success_message)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/settings", methods=["GET", "POST"])
def settings():
    users = getAllUsers()
    user = next((u for u in users if u["user_id"] == session["user_id"]), None)

    success_message = None
    error_message = None

    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST" and request.form.get("action") == "save_settings":
        narrator = request.form.get("narrator", "default")
        show_rep = 1 if request.form.get("show_rep") else 0
        show_last = 1 if request.form.get("show_last") else 0
        show_last_breakdown = 1 if request.form.get("show_last_breakdown") else 0
        show_rec = 1 if request.form.get("show_rec") else 0
        show_rec_breakdown = 1 if request.form.get("show_rec_breakdown") else 0
        show_streak = 1 if request.form.get("show_streak") else 0
        show_streak_weight = 1 if request.form.get("show_streak_weight") else 0
        quick_indexing = 1 if request.form.get("quick_indexing") else 0
        quick_resume = 1 if request.form.get("quick_resume") else 0
        date_format = request.form.get("date_format", 1)
        weight_autofill = request.form.get("weight_autofill", 1)
        reps_autofill = request.form.get("reps_autofill", 1)
        weight_autofill_absent = request.form.get("weight_autofill_absent", 1)
        reps_autofill_absent = request.form.get("reps_autofill_absent", 1)
        improvement_coef = request.form.get("improvement_coef", 0.25).replace(" ", "")
        log_all_preference = request.form.get("log_all_preference", 2)

        if not improvement_coef:
            error_message = "Missing value for improvement coefficient."
        else:
            updateUser(session["user_id"], {
                "narrator": narrator,
                "quick_indexing": quick_indexing,
                "quick_resume": quick_resume,
                "date_format": date_format,
                "show_rep": show_rep,
                "show_last": show_last,
                "show_last_breakdown": show_last_breakdown,
                "show_rec": show_rec,
                "show_rec_breakdown": show_rec_breakdown,
                "show_streak": show_streak,
                "show_streak_weight":show_streak_weight,
                "weight_autofill": int(weight_autofill),
                "reps_autofill": int(reps_autofill),
                "weight_autofill_absent": int(weight_autofill_absent),
                "reps_autofill_absent": int(reps_autofill_absent),
                "improvement_coef": float(improvement_coef),
                "log_all_preference":int(log_all_preference)
            })

            session["settings"] = {
                "narrator": narrator,
                "quick_indexing": quick_indexing,
                "quick_resume": quick_resume,
                "date_format": date_format,
                "show_rep": show_rep,
                "show_last": show_last,
                "show_last_breakdown": show_last_breakdown,
                "show_rec": show_rec,
                "show_rec_breakdown": show_rec_breakdown,
                "show_streak": show_streak,
                "show_streak_weight":show_streak_weight,
                "weight_autofill": int(weight_autofill),
                "reps_autofill": int(reps_autofill),
                "weight_autofill_absent": int(weight_autofill_absent),
                "reps_autofill_absent": int(reps_autofill_absent),
                "improvement_coef": float(improvement_coef),
                "log_all_preference":int(log_all_preference)
            }

            return redirect(url_for("settings", success=1))

        success_message = "Settings saved!" if request.args.get("success") else None

    elif request.method == "POST" and request.form.get("action") == "save_password":
        old_password = request.form.get("old_password")
        new_password = request.form.get("new_password")
        confirm_new_password = request.form.get("confirm_password")

        if not check_text(old_password):
            error_message="Invalid character(s) in old password input."
        elif not check_text(new_password):
            error_message = "Invalid character(s) in new password input."
        elif not check_text(confirm_new_password):
            error_message = "Invalid character(s) in confirm new password input."
        elif not old_password or not new_password or not confirm_new_password:
            error_message = "Please fill in all fields."
        elif not check_password(old_password, user["password"]):
            error_message = "Incorrect password."
        elif new_password != confirm_new_password:
            error_message = "Passwords don't match."
        else:
            updateUser(session["user_id"], {
                "password": hashPassword(new_password)
            })

            session["settings"] = {
                "password": hashPassword(new_password)
            }

        success_message = "Password Updated!" if request.args.get("success") else None

    elif request.method == "POST" and request.form.get("action") == "save_account":
        password = request.form.get("password")
        username = request.form.get("username")

        if not check_text(username):
            error_message="Invalid character(s) in username input."
        elif not check_text(password):
            error_message = "Invalid character(s) in password input."
        elif not check_password(password, user["password"]):
            error_message = "Incorrect password."
        elif any(u["username"] == username for u in users):
            error_message = "Username already taken."
        else:
            session['username'] = username
            updateUser(session["user_id"], {
                "username": username
            })

            session["settings"] = {
                "username": username
            }

        success_message = "Username Updated!" if request.args.get("success") else None

    users = getAllUsers()
    user = next((u for u in users if str(u["user_id"]) == str(session["user_id"])), None)

    settings = {
        "narrator": user.get("narrator", "default") if user else "default",
        "quick_indexing": bool(int(user.get("quick_indexing", 1))) if user else True,
        "quick_resume": bool(int(user.get("quick_resume", 1))) if user else True,
        "date_format": user.get("date_format", 1) if user else 1,
        "show_rep": bool(int(user.get("show_rep", 1))) if user else True,
        "show_last": bool(int(user.get("show_last", 1))) if user else True,
        "show_last_breakdown": bool(int(user.get("show_last_breakdown", 1))) if user else True,
        "show_rec": bool(int(user.get("show_rec", 1))) if user else True,
        "show_rec_breakdown": bool(int(user.get("show_rec_breakdown", 1))) if user else True,
        "show_streak": bool(int(user.get("show_streak", 1))) if user else True,
        "show_streak_weight": bool(int(user.get("show_streak_weight", 1))) if user else True,
        "weight_autofill": user.get("weight_autofill", 1) if user else 1,
        "reps_autofill": user.get("reps_autofill", 1) if user else 1,
        "weight_autofill_absent": user.get("weight_autofill_absent", 1) if user else 1,
        "reps_autofill_absent": user.get("reps_autofill_absent", 1) if user else 1,
        "improvement_coef": float(user.get("improvement_coef", 0.25)) if user else 0.25,
        "log_all_preference":int(user.get("log_all_preference", 2)) if user else 2
    }

    return render_template("settings.html",
                           settings=settings,
                           success_message=success_message,
                           error_message=error_message)

@app.route("/home")
def home():
    if "user_id" not in session:
        return redirect(url_for("login"))

    ex_data = getAllExercises()
    user_ex = [row for row in ex_data if str(row["user_id"]) == str(session["user_id"])]
    user_data = getUserLogs(session["user_id"])
    prog_data = getAllPrograms()
    my_programs = [row["program_name"] for row in prog_data if (str(row["user_id"]) == str(session["user_id"])) and (row["active"] == 1)]
    # my_programs.sort(key=lambda row: row["exercise_order"])
    # num_prog = len(my_programs)
    timezone = pytz.timezone("America/Chicago")
    now = datetime.now(timezone)
    today = now.strftime("%Y-%m-%d")

    # print(my_programs)
    # my_programs = my_programs.reverse()

    log_cap_warning = len(user_data) >= 1000
    #print(f"Total logs fetched: {len(getAllLogs())}, User logs: {len(user_data)}")
    forced_home = request.args.get("home") == "1"

    narrator = session.get("settings", {}).get("narrator", "default")
    if narrator == "mommy":
        welcome_message = f"Mommy is so happy to see you again!"
    elif narrator == "hard":
        welcome_message = f"Surprised to see you here again fatso."
    elif narrator == "goth":
        welcome_message = f"Look who came back for more."
    elif narrator == "mort":
        welcome_message = f"ALL HAIL KING JULIEN!"
    else:
        welcome_message = f"Welcome back {session['username']}"

    last = user_data[-1] if user_data else None
    exercises_for_last_program = [row for row in user_ex if last and row["program_name"] == last["program_name"]]
    last_exercise_in_program = sorted(
        exercises_for_last_program,
        key=lambda x: int(x["exercise_order"])
    )[-1] if exercises_for_last_program else None

    workout_incomplete = last and last_exercise_in_program and (
            (last["exercise_name"] != last_exercise_in_program["exercise_name"]) or
            (last["set_num"] != last_exercise_in_program["num_sets"])
    ) and last["date"] == today
    quick_resume = session.get("settings", {}).get("quick_resume", 1)
    show_link = {}

    if workout_incomplete and not forced_home and quick_resume == 1:
        return redirect(url_for("run"))
    date = iso_to_display(last["date"], session.get("settings", {}).get("date_format", 1)) if last else None

    last_entered = []

    for prog in my_programs:
        last_log = get_last_entered_log(session["user_id"], prog)
        if last_log:
            last_entered.append(last_log)
        else:
            last_entered.append({"program_name": prog, "date": None})

    # Never-logged programs first, then oldest -> newest
    last_entered.sort(key=lambda x: (x["date"] is not None, x["date"] or ""))

    # print("this is to test")
    # for i in last_entered:
    #     print(i)

    # print(f" final list {last_entered}")

    return render_template("home.html",
                           username=session["username"],
                           user_ex=user_ex,
                           my_programs=my_programs,
                           programs_sorted=last_entered,
                           user_data=user_data,
                           log_cap_warning=log_cap_warning,
                           welcome_message=welcome_message,
                           date=date,
                           show_link=show_link
                           )

@dataclass
class WorkoutAnalysis:
    rep_ranges: dict
    last_entries: dict
    last_entries_breakdown: dict
    recommendations: dict
    recommendations_breakdown: dict
    streaks_1rm: dict
    streaks_weight: dict
    rec_weights: dict
    rec_reps: dict
    prev_entries: dict
    log_all_toggle: dict

def parse_logs(user_data, exercises, selected, today, log_all_preference, date_format, imprv_coef=0.25):
    rep_ranges = {}
    last_entries = {}
    last_entries_breakdown = {}
    recommendations = {}
    recommendations_breakdown = {}
    streaks_1rm = {}
    streaks_weight = {}
    rec_weights = {}
    rec_reps = {}
    log_all_toggle = {}

    for ex in exercises:
        minRepRange = [int(x.strip()) for x in str(ex["min_reps"]).split(",")]
        maxRepRange = [int(x.strip()) for x in str(ex["max_reps"]).split(",")]

        for s in range(1, int(ex["num_sets"]) + 1):
            key = f"{ex['exercise_name']}_{s}"
            # date_format = session.get("settings", {}).get("date_format", 1)
            last_entries[key] = get_last_entry(user_data, selected, ex["exercise_name"], s)
            if last_entries[key]:
                last_entries[key]["date"] = iso_to_display(last_entries[key]["date"], date_format)

            last = last_entries[key]

            if (maxRepRange[s - 1] == 0) or (session.get("settings", {}).get("show_rep", 1) == 0):
                rep_ranges[key] = None
            elif minRepRange[s - 1] == maxRepRange[s - 1]:
                rep_ranges[key] = f"Target for set {s} is {minRepRange[s - 1]} {ex['unit']}s."
            else:
                rep_ranges[
                    key] = f"Range for set {s} is {minRepRange[s - 1]}-{maxRepRange[s - 1]} {ex['unit']}s."  # here

            if log_all_preference == 0:
                log_all_toggle[key] = False
            elif log_all_preference == 1:
                log_all_toggle[key] = True

            if last:
                if log_all_preference == 2:
                    if last["date"] == iso_to_display(today, date_format):
                        log_all_toggle[key] = False
                    else:
                        log_all_toggle[key] = True

                last_entries_breakdown[key] = "Last Load: " + generate_weight_breakdown(last["weight"], ex["base"])

                if last["diff"] > 0:
                    streak_1rm = 1
                elif last["diff"] < 0:
                    streak_1rm = -1
                else:
                    streak_1rm = 0

                occur_1rm = get_occurrences(user_data, selected, ex["exercise_name"], s, streak_1rm)
                occur_weight = get_occurrences(user_data, selected, ex["exercise_name"], s, 2)

                if occur_1rm:
                    streak_1rm_message = f"Effort Metric Streak: {occur_1rm} session "
                    if streak_1rm == -1:
                        streak_1rm_message += f"regression streak."
                    elif streak_1rm == 0:
                        streak_1rm_message += f"stagnation streak."
                    elif streak_1rm == 1:
                        streak_1rm_message += f"improvement streak."
                    streaks_1rm[key] = streak_1rm_message

                if occur_weight:
                    streaks_weight[
                        key] = f"Weight Streak: {last_entries[key]['weight']} lbs for {occur_weight} {'sessions' if occur_weight != 1 else 'session'}."

                # imprv_coef = session.get('settings', {}).get('improvement_coef', 0.25)

                if maxRepRange[s - 1] == 0:
                    recommendations[key] = None
                    recommendations_breakdown[key] = None
                else:
                    generated_recommendation = generate_recommendation(int(maxRepRange[s - 1]), int(minRepRange[s - 1]),
                                                                       float(last['weight']), int(last['reps']),
                                                                       float(last["one_rm"]), ex["base"],
                                                                       float(ex["increment"]), float(imprv_coef),
                                                                       int(ex["one_rm_formula"]))
                    rec_weights[key] = generated_recommendation[0]
                    rec_reps[key] = generated_recommendation[1]
                    recommendations[key] = f"Recommended: {rec_weights[key]} lbs for {rec_reps[key]} {ex['unit']}s"

                    recommendations_breakdown[key] = "Rec Load: " + generate_weight_breakdown(rec_weights[key], ex['base'])

    prev_entries = {}
    for ex in exercises:
        key = f"{ex['exercise_name']}"
        prev_entries[key] = get_last_entry(user_data, selected, ex["exercise_name"], -1)

    return WorkoutAnalysis(
        rep_ranges=rep_ranges,
        last_entries=last_entries,
        last_entries_breakdown=last_entries_breakdown,
        recommendations=recommendations,
        recommendations_breakdown=recommendations_breakdown,
        streaks_1rm=streaks_1rm,
        streaks_weight=streaks_weight,
        rec_weights=rec_weights,
        rec_reps=rec_reps,
        prev_entries=prev_entries,
        log_all_toggle=log_all_toggle
    )

@app.route("/run", methods=["GET", "POST"])
def run():
    if "user_id" not in session:
        return redirect(url_for("login"))

    timezone = pytz.timezone("America/Chicago")
    now = datetime.now(timezone)
    today = now.strftime("%Y-%m-%d")

    user_id = int(session["user_id"])
    all_users = getAllUsers()
    user_settings = [user for user in all_users if user["user_id"] == user_id][0]
    date_format = user_settings["date_format"]

    ex_data = getAllExercises()
    user_ex = [row for row in ex_data if str(row["user_id"]) == str(user_id)]
    program_data = getAllPrograms()
    user_programs = sorted(
        [row for row in program_data if str(row["user_id"]) == str(user_id)],
        key=lambda x: int(x["id"])
    )
    my_programs = [row["program_name"] for row in user_programs]
    # print(program_data)

    user_data = getUserLogs(user_id)
    log_cap_warning = len(user_data) >= 1000

    if not my_programs:
        return render_template("run.html",
                               my_programs=None,
                               exercises=[],
                               user_data=[],
                               selected=None,
                               today=today
                               )

    selected = request.args.get("program_name") or request.form.get("selected_program")
    if not selected or selected not in my_programs:
        last_program = user_data[-1]["program_name"] if user_data else None
        selected = last_program if last_program in my_programs else my_programs[0]

    selected_prog = [row for row in user_programs if row["program_name"] == selected][0]

    exercises = sorted(
        [row for row in user_ex if row["program_name"] == selected],
        key=lambda x: int(x["exercise_order"])
    )

    if not exercises:
        return render_template("run.html",
                               my_programs=my_programs,
                               exercises=[],
                               user_data=[],
                               ex_index=-1,
                               selected=None,
                               today=""
                               )
    success_message = None
    error_message = ""
    ex_index = request.args.get("ex_index", type=int)

    if ex_index is None:
        programLogs = [row for row in user_data if row["program_name"] == selected]
        last = programLogs[-1] if programLogs else None

        if last and (today == last["date"]):
            last_ex = last["exercise_name"]
            match = next((e for e in exercises if e["exercise_name"] == last_ex), None)
            if match:
                current_index = int(match["exercise_order"]) - 1
                if int(last["set_num"]) >= int(match["num_sets"]):
                    if int(match["exercise_order"]) == int(exercises[-1]["exercise_order"]):
                        ex_index = 0
                    else:
                        ex_index = current_index + 1
                else:
                    ex_index = current_index
            else:
                ex_index = 0
        else:
            ex_index = 0

    if request.method == "POST" and request.form.get("action") == "log_set":
        set_num = int(request.form.get(f"set_num"))
        workout_date = (request.form.get(f"workout_date_{set_num}") or "").replace(" ", "")
        weight = (request.form.get(f"weight_{set_num}") or "").replace(" ", "")
        reps = (request.form.get(f"reps_{set_num}") or "").replace(" ", "")
        exercise_name = request.form.get(f"exercise_name")
        notes = request.form.get(f"notes_{set_num}", "")
        selected = request.form.get("selected_program")

        match = next((e for e in exercises if e["exercise_name"] == exercise_name), None)

        if not check_date(workout_date, date_format):
            error_message = (f"Invalid date format! Please use the format matching your settings "
                             f"(e.g., {iso_to_display(today, date_format)}).")
        elif not check_text(notes):
            error_message = "Invalid character(s) in notes."
        elif not weight:
            error_message = "Missing value for weight."
        elif not reps:
            error_message = "Missing value for reps."
        else:
            weight = float(weight)
            reps = int(reps)

            if reps > 1:
                one_rm = round(get_1rm(weight, reps, match["one_rm_formula"]), 3)
            else:
                one_rm = weight * reps

            diff = get_diff(user_data, selected, exercise_name, set_num, one_rm)
            diff_weight = get_diff(user_data, selected, exercise_name, set_num, weight, 1)

            appendLog({
                "user_id": user_id,
                "program_name": selected,
                "status": 1,
                "date": display_to_iso(workout_date, date_format),
                "exercise_name": exercise_name,
                "set_num": set_num,
                "weight": weight,
                "reps": reps,
                "one_rm": one_rm,
                "diff": diff,
                "notes": notes,
                "diff_weight": diff_weight
            })

            user_data = getUserLogs(user_id)

            narrator = session.get("settings", {}).get("narrator", "default")
            if narrator == "mommy":
                success_message = f"Good job sweetie! Set {set_num} logged — Effort Metric: {one_rm} | Diff: {diff} — Weight: {weight} | Diff: {diff_weight}"
            elif narrator == "hard":
                success_message = f"Alright I wrote that down, but don't get your hopes up. Set {set_num} logged — Effort Metric: {one_rm} | Diff: {diff} — Weight: {weight} | Diff: {diff_weight}"
            elif narrator == "goth":
                success_message = f"You like this, don't you baby? Set {set_num} logged — Effort Metric: {one_rm} | Diff: {diff} — Weight: {weight} | Diff: {diff_weight}"
            elif narrator == "mort":
                success_message = f"Yay! I love you King King Julien. Set {set_num} logged — Effort Metric: {one_rm} | Diff: {diff} — Weight: {weight} | Diff: {diff_weight}"
            else:
                success_message = f"Logged {exercise_name} Set {set_num} — Effort Metric: {one_rm} | Diff: {diff} — Weight: {weight} | Diff: {diff_weight}"

            quick_index = user_settings["quick_indexing"]

            if quick_index == 1:
                if match:
                    current_index = int(match["exercise_order"]) - 1
                    if set_num >= int(match["num_sets"]):
                        if int(match["exercise_order"]) == int(exercises[-1]["exercise_order"]):
                            ex_index = current_index
                        else:
                            ex_index = current_index + 1
                    else:
                        ex_index = current_index
                else:
                    ex_index = 0
    elif request.method == "POST" and request.form.get("action") == "log_all_sets":
        exercise_name = request.form.get("exercise_name")
        selected = request.form.get("selected_program")
        exercise = next((i for i in exercises if i["exercise_name"] == exercise_name), None)
        lastSet = False

        if not exercise:
            error_message = "Could not find that exercise. Please try again."
        else:
            num_sets = int(exercise["num_sets"])
            count = 0

            for i in range(num_sets):
                confirm_log = request.form.get(f"confirm_{i + 1}", "")

                if not confirm_log:
                    continue

                if i + 1 == num_sets:
                    lastSet = True

                workout_date = (request.form.get(f"workout_date_{i + 1}") or "").replace(" ", "")
                weight = (request.form.get(f"weight_{i + 1}") or "").replace(" ", "")
                reps = (request.form.get(f"reps_{i + 1}") or "").replace(" ", "")
                notes = request.form.get(f"notes_{i + 1}", "")

                if not check_date(workout_date, date_format):
                    error_message = (f"Invalid date format for set {i + 1} "
                                     f"(e.g., {iso_to_display(today, date_format)}).")
                    break
                elif not check_text(notes):
                    error_message = "Invalid character(s) in notes."
                elif not weight:
                    error_message = f"Missing value for weight for set {i + 1}."
                    break
                elif not reps:
                    error_message = f"Missing value for reps for set {i + 1}."
                    break
                else:
                    weight = float(weight)
                    reps = int(reps)

                    if reps > 1:
                        one_rm = round(weight * (1 + float(reps) / 30), 3)
                    else:
                        one_rm = weight * reps

                    diff = get_diff(user_data, selected, exercise_name, i + 1, one_rm)
                    diff_weight = get_diff(user_data, selected, exercise_name, i + 1, weight, 1)


                    appendLog({
                        "user_id": user_id,
                        "program_name": selected,
                        "status": 1,
                        "date": display_to_iso(workout_date, date_format),
                        "exercise_name": exercise_name,
                        "set_num": i + 1,
                        "weight": weight,
                        "reps": reps,
                        "one_rm": one_rm,
                        "diff": diff,
                        "notes": notes,
                        "diff_weight": diff_weight
                    })

                    count += 1

                    user_data = getUserLogs(user_id)

            if not error_message:
                if count > 1:
                    success_message = f"Successful mass log, {count} logs added." #add count that displays number of lgos updates
                elif count == 1:
                    success_message = f"Successful mass log, {count} log added."

                exercises = sorted(
                    [row for row in user_ex if row["program_name"] == selected],
                    key=lambda x: int(x["exercise_order"])
                )

                quick_index = session.get("settings", {}).get("quick_indexing", 1) # if only the first couple logs are logged, dont go to the next page
                match = next((e for e in exercises if e["exercise_name"] == exercise_name), None)
                if quick_index == 1:
                    if match:
                        current_index = int(match["exercise_order"]) - 1
                        if lastSet:
                            if int(match["exercise_order"]) == int(exercises[-1]["exercise_order"]):
                                ex_index = current_index
                            else:
                                ex_index = current_index + 1
                        else:
                            ex_index = current_index
                    else:
                        ex_index = 0

    ex_index = max(0, min(ex_index, len(exercises) - 1))
    log_all_preference = user_settings["log_all_preference"]
    improvement_coef = user_settings["improvement_coef"]

    # show preferences
    show_rep = user_settings["show_rep"]
    show_last = user_settings["show_last"]
    show_streak = user_settings["show_streak"]
    show_streak_weight = user_settings["show_streak_weight"]
    show_last_bd = user_settings["show_last_breakdown"]
    show_rec_bd = user_settings["show_rec_breakdown"]
    show_rec = user_settings["show_rec"]

    print(f"rep {show_rep}, last {show_last}, streak {show_streak}, weight {show_streak_weight}, last bd {show_last_bd}, rec bd {show_rec_bd}, rec {show_rec}")

    result = parse_logs(user_data, exercises, selected, today, log_all_preference, date_format, improvement_coef)

    formated_date = iso_to_display(today, date_format)
    response = make_response(render_template("run.html",
                                             my_programs=my_programs, # program data (data)
                                             selected=selected, # selected exercise (string)
                                             exercises=exercises,# list of exercises (data)
                                             ex_index=ex_index, # what exercise the user is on
                                             today=formated_date, # date
                                             last_entries=result.last_entries, # data from previous session
                                             last_entries_breakdown=result.last_entries_breakdown,
                                             prev_entries=result.prev_entries, # for last log only
                                             recommendations=result.recommendations, # recommendations (dict of strings)
                                             recommendations_breakdown=result.recommendations_breakdown,
                                             streaks_1rm=result.streaks_1rm, # streaks (dict of strings)
                                             streaks_weight=result.streaks_weight,
                                             rep_ranges=result.rep_ranges, # rep ranges for the sets (dict of strings)
                                             rec_weights=result.rec_weights, # recommended weight (dict of floats)
                                             rec_reps=result.rec_reps, # recommended rep amounts (dict of ints)
                                             log_all_toggle=result.log_all_toggle,
                                             user_data=user_data, # user logs (data)
                                             log_cap_warning=log_cap_warning,
                                             error_message=error_message,
                                             success_message=success_message,
                                             show_rep=show_rep,
                                             show_last=show_last,
                                             show_streak=show_streak,
                                             show_weight_streak=show_streak_weight,
                                             show_last_bd = show_last_bd,
                                             show_rec_bd = show_rec_bd,
                                             show_link=selected_prog["show_links"],
                                             show_rec=show_rec,
                                             program_notes=selected_prog["notes"],
                                             weight_autofill=user_settings["weight_autofill"],
                                             reps_autofill=user_settings["reps_autofill"],
                                             weight_autofill_absent=user_settings["weight_autofill_absent"],
                                             reps_autofill_absent=user_settings["reps_autofill_absent"]
                                             ))
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

@app.route("/run/results")
def run_results():
    if "user_id" not in session:
        return redirect(url_for("login"))

    ex_data = getAllExercises()
    user_ex = [row for row in ex_data if str(row["user_id"]) == str(session["user_id"])]
    my_programs = list(set(row["program_name"] for row in user_ex if row["program_name"] != " "))
    date_format = session.get("settings", {}).get("date_format", 1)

    user_data = getUserLogs(session["user_id"])

    selected = request.args.get("program_name")
    if not selected or selected not in my_programs:
        selected = user_data[-1]["program_name"] if user_data else None
    if not selected:
        return redirect(url_for("run"))

    exercises = sorted(
        [row for row in user_ex if row["program_name"] == selected],
        key=lambda x: int(x["exercise_order"])
    )

    # Get all unique dates for this program, sorted newest first
    program_dates = sorted(
        list(set(row["date"] for row in user_data if row["program_name"] == selected)),
        reverse=True
    )

    if (not program_dates or not exercises) or (len(program_dates) == 1):
        # print(program_dates)
        if len(program_dates) == 1:
            message = "Come back when you have another session to compare."
        else:
            message = "No data logged."

        return render_template("results.html",
                               selected=selected,
                               my_programs=my_programs,
                               exercises=exercises,
                               last_entries={},
                               prev_entries={},
                               highlight=None,
                               heaviest=None,
                               newPRs=[],
                               report=None,
                               program_dates=[],
                               date_last=None,
                               date_prev=None,
                               message=message,
                               narrator=session.get("settings", {}).get("narrator", "default"))

    timezone = pytz.timezone("America/Chicago")
    # now = datetime.now(timezone)
    # today = now.strftime(date_format)

    # Default: two most recent dates
    date_last = request.args.get("date_last", program_dates[0] if len(program_dates) > 0 else None)
    date_prev = request.args.get("date_prev", program_dates[1] if len(program_dates) > 1 else None)

    user_data = getUserLogsByDates(session["user_id"], selected, date_last, date_prev)

    last_entries = {}
    prev_entries = {}
    currentImprov = 0
    currentHvy = 0
    highlight = None
    heaviest = None
    newPRs = []

    for ex in exercises:
        for s in range(1, int(ex["num_sets"]) + 1):
            key = f"{ex['exercise_name']}_{s}"

            last = get_date_entry(user_data, selected, ex["exercise_name"], s, date_last) if date_last else None
            prev = get_date_entry(user_data, selected, ex["exercise_name"], s, date_prev) if date_prev else None

            last_entries[key] = last
            # last_entries[key]["date"] = iso_to_display(last_entries[key]["date"], date_format)
            prev_entries[key] = prev
            # prev_entries[key]["date"] = iso_to_display(prev_entries[key]["date"], date_format)

            if not last or not prev:
                continue

            if last["one_rm"] != 0:
                newImprov = 1.0 - (prev["one_rm"] / last["one_rm"])
            else:
                newImprov = 0


            newHvy = last["weight"]
            if newImprov > currentImprov:
                currentImprov = newImprov
                highlight = last

            if newHvy > currentHvy:
                currentHvy = newHvy
                heaviest = last

            if s == 1:
                all_time_best = get_best_entry(user_data, selected, ex['exercise_name'], 1)
                if last["one_rm"] >= all_time_best:
                    newPRs.append(ex['exercise_name'])
    narrator = session.get("settings", {}).get("narrator", "default")
    date_format = session.get("settings", {}).get("date_format", 1)
    date_last_visual, date_prev_visual = iso_to_display(date_last, date_format), iso_to_display(date_prev, date_format)
    report = generate_report(user_data, exercises, selected, last_entries, prev_entries, newPRs, highlight,
                             currentImprov, heaviest, date_last_visual, date_format, narrator)

    program_dates_display = {d: iso_to_display(d, date_format) for d in program_dates}

    return render_template("results.html",
                           selected=selected,
                           my_programs=my_programs,
                           exercises=exercises,
                           last_entries=last_entries,
                           prev_entries=prev_entries,
                           highlight=highlight,
                           heaviest=heaviest,
                           newPRs=newPRs,
                           report=report,
                           program_dates=program_dates,
                           program_dates_display=program_dates_display,
                           date_last=date_last,
                           date_last_visual=date_last_visual,
                           date_prev=date_prev,
                           date_prev_visual=date_prev_visual,
                           message=None,
                           narrator=narrator)

def get_open_orders(user_programs: list, user_ex: list) -> dict:
    open_orders = {}

    for prog in user_programs:
        open_order = 1
        prog_exercises = [row for row in user_ex if row["program_name"] == prog["program_name"]]
        print(f"Program exercises : {prog['program_name']}")
        print(prog_exercises)

        for ex in user_ex:  # this needs to store the value for each program
            if ex["program_name"] == prog["program_name"]:
                print(f"exercise : {ex['exercise_name']} order : {ex['exercise_order']}")
                # print(f"exercise {ex['exercise_name']} order {ex['exercise_order']}")
                if ex["exercise_order"] == open_order:
                    print(f"exercise dwqdwq {ex['exercise_name']}")
                    open_order += 1
                    print(open_order)
                else:
                    print(f"breaking at exercise {ex['exercise_name']} order ")
                    break
            print()
        key = prog["program_name"]
        print(f"key : {key} is {open_order}")
        open_orders[key] = open_order

    return open_orders


def get_max_orders(user_programs: list, user_ex: list) -> dict:
    max_orders = {}

    for prog in user_programs:
        prog_exercises = [row for row in user_ex if row["program_name"] == prog["program_name"]]
        key = prog["program_name"]
        max_orders[key] = len(prog_exercises) + 1

    return max_orders


@app.route("/manage", methods=["GET", "POST"])
def manage():
    if "user_id" not in session:
        return redirect(url_for("login"))

    ex_data = getAllExercises()
    user_ex = sorted(
        [row for row in ex_data if str(row["user_id"]) == str(session["user_id"])],
        key=lambda x: int(x["exercise_order"])
    )

    program_data = getAllPrograms()
    user_programs = sorted(
        [row for row in program_data if str(row["user_id"]) == str(session["user_id"])],
        key=lambda x: int(x["id"])
    )
    my_programs = [row["program_name"] for row in user_programs]

    user_data = getUserLogs(session["user_id"])
    log_cap_warning = len(user_data) >= 1000

    max_exercises = 25
    success_message = None
    error_message = None

    if request.method == "POST":
        selected_edit = request.form.get("selected_program") or request.args.get("program_name")
    else:
        selected_edit = request.args.get("program_name")

    if not selected_edit or selected_edit not in my_programs:
        selected_edit = my_programs[0] if my_programs else None

    if user_programs:
        selected_prog = [row for row in user_programs if row["program_name"] == selected_edit][0]
        show_link = int(selected_prog["show_links"])
        active = int(selected_prog["active"])
        code = selected_prog["code"]
        prog_notes = selected_prog["notes"]
    else:
        show_link = 1
        active = 1
        code = None
        prog_notes = None

    action = request.form.get("action")

    edit_exercises = sorted(
        [row for row in user_ex if row["program_name"] == selected_edit],
        key=lambda x: int(x["exercise_order"])
    )

    open_orders = get_open_orders(user_programs, user_ex)
    max_orders = get_max_orders(user_programs, user_ex)


    if request.method == "POST":
        if action == "create_program":
            new_program_name = request.form.get("new_program_name", "").strip()
            if not new_program_name:
                error_message = "Please enter a program name."
            elif new_program_name in my_programs:
                error_message = "A program with that name already exists."
            elif not check_text(new_program_name):
                # print(f"The program name '{new_program_name}' is not valid.")
                error_message = "Invalid character(s) in program name input."
            else:
                id = get_open_id(program_data)
                code = generate_code(id)
                appendProgram({
                    "id": id,
                    "user_id": int(session["user_id"]),
                    "program_name": new_program_name,
                    "notes": "",
                    "active": 1,
                    "show_links": 0,
                    "repeats": 0,
                    "code": code
                })
                my_programs.append(new_program_name)
                selected_edit = new_program_name
                success_message = f"Program '{new_program_name}' created! Now add exercises to it."
                open_orders["new_program_name"] = 1

        elif action == "delete_program":
            rows_to_delete = [row for row in user_ex
                              if str(row["user_id"]) == str(session["user_id"])
                              and row["program_name"] == selected_edit]
            for row in rows_to_delete:
                deleteExercise(row["id"])

            program_row = next((row for row in user_programs if row["program_name"] == selected_edit), None)
            if program_row:
                deleteProgram(program_row["id"])

            logs_to_update = [row for row in user_data
                              if row["program_name"] == selected_edit]
            for row in logs_to_update:
                updateLog(row["id"], {"status": 0})

            success_message = f"Deleted program '{selected_edit}'!"
            my_programs = [p for p in my_programs if p != selected_edit]
            selected_edit = my_programs[0] if my_programs else None
            prog_ex = getAllExercises()
            user_ex = [row for row in prog_ex if str(row["user_id"]) == str(session["user_id"])]

        elif action == "edit_program":
            my_programs = [p for p in my_programs if p != selected_edit]
            new_name = request.form.get("new_program_name", "").strip()
            notes = request.form.get("new_program_notes", "").strip()
            active = 1 if request.form.get("new_program_active") == "1" else 0
            show_links = 1 if request.form.get("new_show_links") == "1" else 0

            if not check_text(new_name):
                error_message = "Invalid character(s) in program name input."
            elif not check_text(notes):
                error_message = "Invalid character(s) in notes input."
            elif not new_name:
                error_message = "Please enter a program name."
            elif new_name in my_programs:
                error_message = "A program with that name already exists."
            else:
                program_row = next((row for row in user_programs if row["program_name"] == selected_edit), None)

                if program_row:
                    updateProgram(program_row["id"], {
                        "program_name": new_name,
                        "notes": notes,
                        "active": active,
                        "show_links": show_links
                    })
                exercises_to_update = [row for row in user_ex if row["program_name"] == selected_edit]

                for row in exercises_to_update:
                    updateExercise(row["id"], {"program_name": new_name})

                renameLogsProgram(session["user_id"], selected_edit, new_name)
                my_programs.append(new_name)
                selected_edit = new_name
                success_message = f"Updated '{new_name}'"
                ex_data = getAllExercises()
                user_ex = [row for row in ex_data if str(row["user_id"]) == str(session["user_id"])]
                program_data = getAllPrograms()
                user_programs = sorted(
                    [row for row in program_data if str(row["user_id"]) == str(session["user_id"])],
                    key=lambda x: int(x["id"])
                )
                selected_prog = [row for row in user_programs if row["program_name"] == selected_edit][0]

                show_link = int(selected_prog["show_links"])
                active = int(selected_prog["active"])

        elif action == "add_exercise":
            new_exercise = request.form.get("new_exercise", "Exercise")
            new_sets = request.form.get("new_sets", 1).replace(" ", "")
            new_inc = request.form.get("new_inc", 5.0).replace(" ", "")
            new_base = request.form.get("new_base", 0.0).replace(" ", "")
            new_min = request.form.get("new_min", "6,2").replace(" ", "")
            new_max = request.form.get("new_max", "8,4").replace(" ", "")
            new_notes = request.form.get("new_notes", "")
            new_order = request.form.get("new_order", open_orders[selected_edit]).replace(" ", "")
            new_unit = request.form.get("new_unit", "rep")
            new_formula = request.form.get("new_formula", 0)
            new_link = request.form.get("new_link", "")

            if not check_text(new_exercise):
                error_message = "Invalid character(s) in exercise name input."
            elif not check_text(new_notes):
                error_message = "Invalid character(s) in notes input."
            # elif not check_text(new_link):
            #     print("feiownfoeiwnfoeiwnfoweinf")
            #     print(new_link)
            #     error_message = "Invalid character(s) in link input."
            elif not new_exercise:
                error_message = "Please enter an exercise name."
            elif not new_sets:
                error_message = "Missing value for number of sets."
            elif not new_inc:
                error_message = "Missing value for increment."
            elif not new_order:
                error_message = "Missing value for order."
            elif not check_ranges1(new_min, new_max):
                error_message = "Invalid rep range format."
            else:
                new_sets = int(new_sets)
                new_inc = float(new_inc)
                new_base = float(new_base)
                new_order = int(new_order)
                print(f"open order is {open_orders['selected_edit']}")

                new_min = check_rep_range(new_min, new_sets)
                new_max = check_rep_range(new_max, new_sets)

                if not check_ranges2(new_min, new_max):
                    error_message = "Each set needs to have the max range to be more than or equal to the min range."
                else:
                    if new_order != open_orders['selected_edit']:
                        for ex in edit_exercises:
                            if int(ex["exercise_order"]) >= new_order:
                                # next_order = max(int(e["exercise_order"]) for e in edit_exercises) + 1
                                updateExercise(ex["id"], {"exercise_order": ex["exercise_order"] + 1})
                        open_orders['selected_edit'] += 1

                    appendExercise({
                        "user_id": int(session["user_id"]),
                        "program_name": selected_edit,
                        "exercise_name": new_exercise,
                        "num_sets": new_sets,
                        "increment": new_inc,
                        "base": new_base,
                        "min_reps": ",".join(str(x) for x in new_min),
                        "max_reps": ",".join(str(x) for x in new_max),
                        "exercise_order": new_order,
                        "notes": new_notes,
                        "unit": new_unit,
                        "one_rm_formula": new_formula,
                        "link": new_link
                    })

                    logs_to_update = [row for row in user_data
                                      if row["program_name"] == selected_edit
                                      and row["exercise_name"] == new_exercise
                                      and int(row["status"]) == 0]
                    for row in logs_to_update:
                        updateLog(row["id"], {"status": 1})

                    success_message = f"Added {new_exercise} to {selected_edit}!"
                    ex_data = getAllExercises()
                    user_ex = [row for row in ex_data if str(row["user_id"]) == str(session["user_id"])]

                    edit_exercises = sorted(
                        [row for row in user_ex if row["program_name"] == selected_edit],
                        key=lambda x: int(x["exercise_order"])
                    )

                    max_orders["selected_edit"] += 1

        elif action == "delete_exercise":
            exercise_name = request.form.get("exercise_name")
            deleted_order = next((int(row["exercise_order"]) for row in edit_exercises
                                  if row["exercise_name"] == exercise_name), None)

            for row in edit_exercises:
                if row["exercise_name"] == exercise_name:
                    deleteExercise(row["id"])

            if deleted_order is not None:
                for row in edit_exercises:
                    if int(row["exercise_order"]) > deleted_order:
                        updateExercise(row["id"], {"exercise_order": int(row["exercise_order"]) - 1})

            logs_to_update = [row for row in user_data
                              if row["program_name"] == selected_edit
                              and row["exercise_name"] == exercise_name]
            for row in logs_to_update:
                updateLog(row["id"], {"status": 0})

            success_message = f"Deleted {exercise_name}!"
            ex_data = getAllExercises()
            user_ex = [row for row in ex_data if str(row["user_id"]) == str(session["user_id"])]
            open_orders['selected_edit'] -= 1
            max_orders['selected_edit'] -= 1

        elif action == "save_exercise":
            exercise_name = request.form.get("exercise_name")
            upd_name = request.form.get("upd_name", exercise_name)
            upd_sets = request.form.get("upd_sets").replace(" ", "")
            upd_inc = request.form.get("upd_inc").replace(" ", "")
            upd_base = request.form.get("upd_base").replace(" ", "")
            upd_min = request.form.get("upd_min").replace(" ", "")
            upd_max = request.form.get("upd_max").replace(" ", "")
            upd_notes = request.form.get("upd_notes", "")
            upd_order = request.form.get("upd_order").replace(" ", "")
            upd_unit = request.form.get("upd_unit")
            upd_formula = request.form.get("upd_formula")
            upd_link = request.form.get("upd_link", "")
            edit_exercises = [row for row in user_ex if row["program_name"] == selected_edit]

            if not check_text(upd_name):
                error_message = "Invalid character(s) in exercise name input."
            elif not check_text(upd_notes):
                error_message = "Invalid character(s) in notes input."
            # elif not check_text(upd_link):
            #     print("feiownfoeiwnfoeiwnfoweinf")
            #     print(upd_link)
            #     error_message = "Invalid character(s) in link input."
            elif not upd_name:
                error_message = "Please enter an exercise name."
            elif not upd_sets:
                error_message = "Missing value for number of sets."
            elif not upd_inc:
                error_message = "Missing value for increment."
            elif not upd_order:
                error_message = "Missing value for order."
            elif not check_ranges1(upd_min, upd_max):
                error_message = "Invalid rep range format."
            else:
                upd_sets = int(upd_sets)
                upd_inc = float(upd_inc)
                upd_base = float(upd_base)
                upd_order = int(upd_order)

                upd_min = check_rep_range(upd_min, upd_sets)
                upd_max = check_rep_range(upd_max, upd_sets)

                if not check_ranges2(upd_min, upd_max):
                    error_message = "Each set needs to have the max range to be more than or equal to the min range."
                else:

                    orig_order = next(e["exercise_order"] for e in edit_exercises if e["exercise_name"] == exercise_name)
                    for ex in edit_exercises:
                        if ex["exercise_name"] == exercise_name:
                            continue
                        elif (int(ex["exercise_order"]) <= upd_order) and (int(ex["exercise_order"]) > orig_order):
                            updateExercise(ex["id"], {"exercise_order": ex["exercise_order"] - 1})
                        elif (int(ex["exercise_order"]) >= upd_order) and (int(ex["exercise_order"]) < orig_order):
                            updateExercise(ex["id"], {"exercise_order": ex["exercise_order"] + 1})

                    target = next((row for row in edit_exercises if row["exercise_name"] == exercise_name), None)
                    if target:
                        updateExercise(target["id"], {
                            "exercise_name": upd_name,
                            "num_sets": upd_sets,
                            "increment": upd_inc,
                            "base": upd_base,
                            "min_reps": ",".join(str(x) for x in upd_min),
                            "max_reps": ",".join(str(x) for x in upd_max),
                            "exercise_order": upd_order,
                            "notes": upd_notes,
                            "unit": upd_unit,
                            "one_rm_formula": upd_formula,
                            "link": upd_link
                        })

                    if upd_name != exercise_name:
                        logs_to_update = [row for row in user_data
                                          if row["program_name"] == selected_edit
                                          and row["exercise_name"] == exercise_name]
                        for row in logs_to_update:
                            updateLog(row["id"], {"exercise_name": upd_name})

                        logs_to_update = [row for row in user_data
                                          if row["program_name"] == selected_edit
                                          and row["exercise_name"] == upd_name
                                          and int(row["status"]) == 0]
                        for row in logs_to_update:
                            updateLog(row["id"], {"status": 1})

                    success_message = f"Saved changes to {upd_name}!"
                    ex_data = getAllExercises()
                    user_ex = [row for row in ex_data if str(row["user_id"]) == str(session["user_id"])]

    edit_exercises = sorted(
        [row for row in user_ex if row["program_name"] == selected_edit],
        key=lambda x: int(x["exercise_order"])
    ) if selected_edit else []

    print(f"open_orders is {open_orders}")
    print(f"max orders is {max_orders}")

    return render_template("manage.html",
                           my_programs=my_programs,
                           selected_edit=selected_edit,
                           edit_exercises=edit_exercises,
                           open_orders=open_orders,
                           max_orders=max_orders,
                           show_link=show_link,
                           code=code,
                           prog_notes=prog_notes,
                           active=active,
                           max_exercises=max_exercises,
                           log_cap_warning=log_cap_warning,
                           success_message=success_message,
                           error_message=error_message
                           )

@app.route("/templates", methods=["GET", "POST"])
def templates():
    if "user_id" not in session:
        return redirect(url_for("login"))

    ex_data = getAllExercises()
    program_data = getAllPrograms()
    user_prog = [row for row in ex_data if str(row["user_id"]) == str(session["user_id"])]
    my_programs = list({row["program_name"] for row in user_prog if row["program_name"] != " "})

    template_ex = [row for row in ex_data if str(row["user_id"]) == str(TEMPLATE_USER_ID) and row["exercise_name"] != ""]
    template_programs = list(set(row["program_name"] for row in template_ex))

    success_message = None
    error_message = None

    if request.method == "POST" and request.form.get("action") == "copy_program":
        prog_name = "Copy of " + str(request.form.get("program_name"))

        if prog_name in my_programs:
            error_message = f"You already have a program called '{prog_name}'."
        else:
            rows_to_copy = [row for row in template_ex if ("Copy of " + str(row["program_name"])) == prog_name]
            for row in rows_to_copy:
                appendExercise({
                    "user_id": int(session["user_id"]), # didnt register
                    "program_name": prog_name,
                    "exercise_name": row["exercise_name"],
                    "num_sets": row["num_sets"],
                    "increment": row["increment"],
                    "base": row["base"],
                    "min_reps": row["min_reps"],
                    "max_reps": row["max_reps"],
                    "exercise_order": row["exercise_order"],
                    "notes": row["notes"],
                    "unit": row["unit"],
                    "link": row["link"]
                })
            success_message = f"'{prog_name}' added to your programs!"
            my_programs.append(prog_name)
            id = get_open_id(program_data)
            code = generate_code(id)
            appendProgram({
                "id": id,
                "user_id": int(session["user_id"]),
                "program_name": prog_name,
                "notes": "",
                "active": 1,
                "repeats": 0,
                "repeats_duration": None,
                "show_links": 1,
                "code": code
            })

    return render_template("templates.html",
                           template_ex=template_ex,
                           template_programs=sorted(template_programs),
                           my_programs=my_programs,
                           success_message=success_message,
                           error_message=error_message)

@app.route("/find_prog", methods=["GET", "POST"])
def find_prog():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = int(session["user_id"])
    ex_data = getAllExercises()
    program_data = getAllPrograms()

    my_programs = {
        row["program_name"] for row in ex_data
        if str(row["user_id"]) == str(user_id) and row["program_name"] != " "
    }

    success_message = None
    error_message = None
    found_name = None
    found_exercises = None
    prog_code = ""

    if request.method == "POST":
        action = request.form.get("action")
        prog_code = (request.form.get("prog_code") or "").strip().lower()
        clear = False
        prog = None

        if not check_text(prog_code):
            error_message = "Invalid character(s) in input."
        else:
            clear = True
            prog = findProgram(prog_code) if prog_code else None

        if (not prog) and clear:
            error_message = "No program with that code exists."
        else:
            source_ex = [
                r for r in getUserExercises(prog["user_id"])
                if r["program_name"] == prog["program_name"]
            ]

            if action == "find_program":
                found_name = prog["program_name"]
                found_exercises = source_ex

            elif action == "copy_program":
                new_name = "Copy of " + str(prog["program_name"])
                if new_name in my_programs:
                    error_message = f"You already have a program called '{new_name}'."
                else:
                    new_id = get_open_id(program_data)
                    appendProgram({
                        "id": new_id,
                        "user_id": user_id,
                        "program_name": new_name,
                        "notes": "",
                        "active": 1,
                        "repeats": 0,
                        "repeats_duration": None,
                        "show_links": 1,
                        "code": generate_code(new_id),
                    })
                    for row in source_ex:
                        appendExercise({
                            "user_id": user_id,
                            "program_name": new_name,
                            "exercise_name": row["exercise_name"],
                            "num_sets": row["num_sets"],
                            "increment": row["increment"],
                            "base": row["base"],
                            "min_reps": row["min_reps"],
                            "max_reps": row["max_reps"],
                            "exercise_order": row["exercise_order"],
                            "notes": row["notes"],
                            "unit": row["unit"],
                            "link": row["link"],
                        })
                    success_message = f"'{new_name}' added to your programs!"
                    prog_code = ""

    return render_template("find_prog.html",
                           found_name=found_name,
                           found_exercises=found_exercises,
                           prog_code=prog_code,
                           success_message=success_message,
                           error_message=error_message)

@app.route("/logs", methods=["GET", "POST"])
def logs():
    if "user_id" not in session:
        return redirect(url_for("login"))

    prog_data = getAllExercises() # all the programs
    user_prog = [row for row in prog_data if str(row["user_id"]) == str(session["user_id"])] # only the users programs
    my_programs = list(set(row["program_name"] for row in user_prog)) # list of the names of the users programs
    date_format = session.get("settings", {}).get("date_format", 1)
    last_overall = get_last_entered_log(session["user_id"])

    timezone = pytz.timezone("America/Chicago")
    now = datetime.now(timezone)
    today = now.strftime("%Y-%m-%d")

    success_message = None
    error_message = None

    selected_prog = request.args.get("program_name") or request.form.get("selected_prog")# selected prog
    if not selected_prog or selected_prog not in my_programs:
        if last_overall:
            selected_prog = last_overall["program_name"]
        else:
            selected_prog = my_programs[0] if my_programs else None

    selected_ex = request.args.get("exercise_name") or request.form.get("selected_ex")
    exercises = [row for row in user_prog if row["program_name"] == selected_prog]
    exercise_names = [row["exercise_name"] for row in exercises]
    if not selected_ex or selected_ex not in exercise_names:
        last_in_prog = get_last_entered_log(session["user_id"], program=selected_prog)
        if last_in_prog:
            selected_ex = last_in_prog["exercise_name"]
        else:
            selected_ex = exercise_names[0] if exercise_names else None

    exercise_data = next((row for row in exercises if row["exercise_name"] == selected_ex), None)
    num_sets = int(exercise_data["num_sets"]) if exercise_data else 1
    selected_unit  = exercise_data["unit"] if exercise_data else "rep"

    selected_set = int(request.args.get("set_num") or request.form.get("selected_set") or 1)
    if selected_set < 1:
        selected_set = 1
    if selected_set > num_sets:
        selected_set = num_sets

    user_data_exercise = getUserLogsByExercise(session["user_id"], selected_prog, selected_ex, selected_set)
    programLogs = [row for row in user_data_exercise]
    action = request.form.get("action")

    if request.method == "POST":
        if action == "delete_log":
            log_date = display_to_iso(request.form.get("log_date"), date_format)
            log_weight = request.form.get("log_weight")
            log_reps = request.form.get("log_reps")
            log_notes = request.form.get("log_notes")

            matching = [row for row in user_data_exercise
                        if str(row["user_id"]) == str(session["user_id"]) and
                        row["program_name"] == selected_prog and
                        row["exercise_name"] == selected_ex and
                        int(row["set_num"]) == selected_set and
                        row["date"] == log_date and
                        float(row["weight"]) == float(log_weight) and
                        int(row["reps"]) == int(log_reps) and
                        str(row["notes"]) == str(log_notes)]
            for row in matching:
                deleteLog(row["id"])
            success_message = "Log deleted!"
            user_data_exercise = getUserLogs(session["user_id"])


        elif action == "save_log":
            orig_date = display_to_iso(request.form.get("orig_date"), date_format)
            orig_weight = request.form.get("orig_weight")
            orig_reps = request.form.get("orig_reps")
            orig_notes = request.form.get("orig_notes")
            upd_date = request.form.get("upd_date").replace(" ", "")
            upd_weight = request.form.get("upd_weight").replace(" ", "")
            upd_reps = request.form.get("upd_reps").replace(" ", "")
            upd_notes = request.form.get("upd_notes", "")


            matching = next((row for row in user_data_exercise
                             if str(row["user_id"]) == str(session["user_id"]) and
                             row["program_name"] == selected_prog and
                             row["exercise_name"] == selected_ex and
                             int(row["set_num"]) == selected_set and
                             row["date"] == orig_date and
                             float(row["weight"]) == float(orig_weight) and
                             int(row["reps"]) == int(orig_reps) and
                             str(row["notes"]) == str(orig_notes)), None)

            if not check_text(upd_notes):
                error_message = "Invalid character(s) in notes input."
            elif not check_date(upd_date, date_format):
                error_message = (f"Invalid date format! Please use MM-DD-YYYY (e.g., "
                                 f"{iso_to_display(today, date_format)}).")
            elif not upd_weight:
                error_message = "Missing value from weight."
            elif not upd_reps:
                error_message = "Missing value from reps."
            elif matching:
                upd_date = display_to_iso(upd_date, date_format)
                upd_weight = float(upd_weight)
                upd_reps = int(upd_reps)

                if upd_reps > 1:
                    new_1rm = round(get_1rm(upd_weight, upd_reps, exercise_data["one_rm_formula"]), 3)
                else:
                    new_1rm = upd_weight * upd_reps
                before = get_date(user_data_exercise, matching["id"], direction=-1)  # chronologically earlier
                after = get_date(user_data_exercise, matching["id"], direction=1)  # chronologically later
                new_diff = round(new_1rm - before["one_rm"], 3) if before else 0
                new_diff_weight = round(upd_weight - before["weight"], 3) if before else 0

                updateLog(matching["id"], {
                    "date": upd_date,
                    "exercise_name": selected_ex,
                    "set_num": selected_set,
                    "weight": upd_weight,
                    "reps": upd_reps,
                    "one_rm": new_1rm,
                    "diff": new_diff,
                    "diff_weight": new_diff_weight,
                    "notes": upd_notes
                })

                if after:
                    updateLog(after["id"], {
                        "diff": round(after["one_rm"] - new_1rm, 3),
                        "diff_weight": round(after["weight"] - upd_weight, 3)
                    })

                success_message = "Log updated!"
                user_data_exercise = getUserLogs(session["user_id"])

        elif action == "recalculate_logs":
            prev_1rm = None
            prev_weight = None

            for log in programLogs:
                reps = int(log["reps"])
                weight = float(log["weight"])
                if reps > 1:
                    new_1rm = round(get_1rm(weight, reps, exercise_data["one_rm_formula"]), 3)
                else:
                    new_1rm = weight * reps

                if prev_1rm is not None:
                    new_diff = round(new_1rm - prev_1rm, 3)
                    new_diff_weight = round(weight - prev_weight, 3)
                else:
                    new_diff = 0
                    new_diff_weight = 0

                updateLog(log["id"], {
                    "one_rm": new_1rm,
                    "diff": new_diff,
                    "diff_weight": new_diff_weight
                })

                prev_1rm = new_1rm
                prev_weight = weight

                user_data_exercise = getUserLogs(session["user_id"])


    exercise_logs = [
        row for row in user_data_exercise
        if row["program_name"] == selected_prog
           and row["exercise_name"] == selected_ex
           and int(row["set_num"]) == selected_set
    ]
    visual_exercise_logs = [
        {**row, "date": iso_to_display(row["date"], date_format)}
        for row in exercise_logs
    ]

    stats = None
    chart_data = None
    if exercise_logs:
        import pandas as pd
        df = pd.DataFrame(exercise_logs)
        df["weight"] = pd.to_numeric(df["weight"])
        df["reps"] = pd.to_numeric(df["reps"])
        df["one_rm"] = pd.to_numeric(df["one_rm"])
        df["diff"] = pd.to_numeric(df["diff"])
        df["diff_weight"] = pd.to_numeric(df["diff_weight"])
        stats = {
            "best_1rm": round(df["one_rm"].max(), 1),
            "avg_1rm": round(df["one_rm"].mean(), 1),
            "best_weight": round(df["weight"].max(), 1),
            "avg_reps": round(df["reps"].mean(), 1),
            "count": len(df),
            "table": df[["weight", "reps", "one_rm", "diff", "diff_weight"]].agg(
                ["mean", "std", "min", "max"]).round(2).to_dict(orient="index")
        }
        df["date_display"] = df["date"].apply(lambda d: iso_to_display(d, date_format))
        chart_data = df[["date", "date_display", "weight", "reps", "one_rm", "diff", "diff_weight"]] \
            .sort_values("date").to_dict(orient="records")

    log_cap_warning = len(user_data_exercise) >= 1000

    return render_template("logs.html",
                           my_programs=my_programs,
                           selected_prog=selected_prog,
                           exercises=exercises,
                           exercise_names=exercise_names,
                           selected_ex=selected_ex,
                           num_sets=num_sets,
                           selected_unit=selected_unit,
                           selected_set=selected_set,
                           # exercise_logs=exercise_logs,
                           visual_exercise_logs=visual_exercise_logs,
                           exercise_data=exercise_data,
                           stats=stats,
                           chart_data=chart_data,
                           log_cap_warning=log_cap_warning,
                           success_message=success_message,
                           error_message=error_message)

@app.route("/logs/deleted", methods=["GET", "POST"])
def deleted_logs():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        action = request.form.get("action")
        all_logs = getUserLogsUnactive(session["user_id"])

        if action == "delete_one":
            date = request.form.get("log_date")
            program = request.form.get("log_program")
            exercise = request.form.get("log_exercise")
            set_num = request.form.get("log_set")

            matching = [row for row in all_logs
                        if str(row["user_id"]) == str(session["user_id"])
                        and int(row["status"]) == 0
                        and row["date"] == date
                        and row["program_name"] == program
                        and row["exercise_name"] == exercise
                        and str(row["set_num"]) == str(set_num)]
            if matching:
                deleteLog(matching[0]["id"])

        elif action == "clear_all":
            matching = [row for row in all_logs
                        if str(row["user_id"]) == str(session["user_id"])
                        and int(row["status"]) == 0]
            for row in matching:
                deleteLog(row["id"])

        return redirect(url_for("deleted_logs"))

    date_format = session.get("settings", {}).get("date_format", 1)

    all_logs = getAllLogs()
    deleted = [
                {**row, "date": iso_to_display(row["date"], date_format)}
               for row in all_logs
               if str(row["user_id"]) == str(session["user_id"])
               and int(row["status"]) == 0]

    return render_template("deleted_logs.html", deleted=deleted)

@app.route("/api/program_manifest")
def program_manifest():
    if "user_id" not in session:
        return jsonify({}), 401

    prog_data = getAllExercises()
    user_prog = [row for row in prog_data if str(row["user_id"]) == str(session["user_id"])]

    # Structure: { "Push": { "Bench Press": 3, "Incline DB": 4 }, "Pull": { ... } }
    manifest = {}
    for row in user_prog:
        p_name = row["program_name"]
        e_name = row["exercise_name"]
        if e_name.strip():  # Skip empty placeholder strings
            if p_name not in manifest:
                manifest[p_name] = {}
            manifest[p_name][e_name] = int(row["num_sets"])

    return jsonify(manifest)

@app.route("/api/get_comparison_data")
def get_comparison_data():
    if "user_id" not in session:
        return jsonify([]), 401

    prog = request.args.get("program_name")
    ex = request.args.get("exercise_name")
    set_num = request.args.get("set_num")

    user_data = getUserLogs(session["user_id"])

    # Filter active logs matching selection
    logs = [
        {
            "date": row["date"],
            "weight": float(row["weight"]),
            "reps": int(row["reps"]),
            "one_rm": float(row["one_rm"]),
            "diff": float(row["diff"]),
            "diff_weight": float(row["diff_weight"])
        }
        for row in user_data
        if row["program_name"] == prog
           and row["exercise_name"] == ex
           and int(row["set_num"]) == int(set_num)
           and int(row.get("status", 1)) == 1
    ]

    # Chronological sort using your custom date style
    try:
        logs.sort(key=lambda x: datetime.strptime(x["date"], "%Y-%m-%d"))
    except Exception:
        pass

    return jsonify(logs)

@app.route("/feedback", methods=["GET", "POST"])
def feedback():
    if "user_id" not in session:
        return redirect(url_for("login"))

    date_format = session.get("settings", {}).get("date_format", 1)
    timezone = pytz.timezone("America/Chicago")
    now = datetime.now(timezone)
    today = now.strftime("%Y-%m-%d")
    success_message = None
    error_message = None
    thread_list = None  # only used on the admin side

    if session["user_id"] != 1:
        allFeedback = getUserFeedback(session["user_id"])
        userFeedback = []
        adminFeedback = []

        for row in allFeedback:
            if str(row["admin"]) == "1":
                adminFeedback.append(row)
            else:
                userFeedback.append(row)

        action = request.form.get("action")

        if request.method == "POST":
            if action == "submit":
                user_id = None
                nextFeedback = 1
                message = request.form.get("message")
                message_type = request.form.get("message_type")
                message_location = request.form.get("message_location")
                anonymous = 1 if request.form.get("anonymous") else 0

                if not anonymous:
                    user_id = session["user_id"]
                    if userFeedback:
                        nextFeedback = userFeedback[-1]["message_num"] + 1

                appendFeedback({
                    "user_id": user_id,
                    "type": message_type,
                    "location": message_location,
                    "message": message,
                    "message_num": nextFeedback,
                    "status": 0,
                    "admin": 0,
                    "date": today
                })

                userFeedback = getUserFeedback(session["user_id"])

        for i in range(len(userFeedback)):
            userFeedback[i]["date"] = iso_to_display(userFeedback[i]["date"], date_format)
    else:
        allFeedback = getAllFeedback()
        userFeedback = []
        adminFeedback = []

        for row in allFeedback:
            if str(row["admin"]) == "1":
                adminFeedback.append(row)
            else:
                userFeedback.append(row)

        action = request.form.get("action")

        if request.method == "POST":
            if action == "respond":
                user_id = request.form.get("user_id")
                message_type = request.form.get("message_type")
                message_location = request.form.get("message_location")
                message_admin = request.form.get("message_admin")
                message_num = request.form.get("message_num")

                if not user_id:
                    error_message = "Cannot respond to anonymous messages."
                elif not message_admin:
                    error_message = "Please enter a response."
                else:
                    appendFeedback({
                        "user_id": user_id,
                        "type": message_type,
                        "location": message_location,
                        "message": message_admin,
                        "message_num": int(message_num),
                        "status": 0,  # status handling comes later
                        "admin": 1,
                        "date": today
                    })

                    allFeedback = getAllFeedback()
                    userFeedback = [row for row in allFeedback if str(row["user_id"]) != "1"]

        for i in range(len(userFeedback)):
            userFeedback[i]["date"] = iso_to_display(userFeedback[i]["date"], date_format)

        threads = {}
        for row in userFeedback + adminFeedback:
            key = (str(row["user_id"]), str(row["message_num"]))
            if key not in threads:
                threads[key] = {"original": None, "replies": []}
            if int(row["admin"]) == 0:
                threads[key]["original"] = row
            else:
                threads[key]["replies"].append(row)

        thread_list = [t for t in threads.values() if t["original"]]

    return render_template("feedback.html",
                           userFeedback=userFeedback,
                           adminFeedback=adminFeedback,
                           thread_list=thread_list,
                           success_message=success_message,
                           error_message=error_message)

@app.route("/about")
def about():
    return render_template("about.html")

if __name__ == "__main__":
    app.run(debug=True)


