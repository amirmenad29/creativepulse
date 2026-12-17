# VALIDO

A Flask + SQLite team performance platform for photography and content-creation teams.

## Features
- Admin and member login roles
- Dashboard with team metrics
- Create, edit and delete projects
- Assign and update project team members
- Deleting a project also deletes its related assignments and evaluations
- Score project contributions out of 10,000
- Personal performance profiles and evaluation history
- Team leaderboard
- Responsive interface with Chart.js

## Run locally (Windows)
1. Install Python 3.10 or newer.
2. Open a terminal in this folder.
3. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   ```
4. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
5. Start the app:
   ```bash
   python app.py
   ```
6. Open http://127.0.0.1:5000

## First login
- Email: `admin@creativepulse.local`
- Password: `Admin123!`

Change the default password immediately from **Settings**. Before deployment, set a strong `SECRET_KEY` environment variable and turn off Flask debug mode.

## Scoring criteria (maximum 10,000 points)
- Quality: 4,000 points
- Participation: 2,500 points
- Creativity: 1,500 points
- Commitment: 1,000 points
- Teamwork: 1,000 points

The limits live in `SCORE_LIMITS` at the top of `app.py`. On first start, evaluations saved on the old /100 scale are multiplied by 100 automatically (one time).

An evaluation is currently unique per member per project. Admins can edit project details and team assignments, or delete a project. Deleting a project permanently removes its related evaluations and assignments. Re-evaluation/editing, password reset, email notifications, file uploads and deployment configuration are sensible next steps.

## Member applications and admin approval (VALIDO)

- Visitors can choose **Create a member account** from the sign-in page.
- Applicants submit contact details, specialty, experience, skills, an equipment checklist, notes, and up to six equipment photos (JPG, PNG, or WEBP).
- Applications appear in the admin-only **Applications** section.
- Admins can inspect all submitted details and photos, then accept or reject an application.
- Accepting creates the member account. Pending and rejected applicants cannot sign in.
- Application records and equipment photos remain available to admins after a decision.

Equipment photos are stored in `static/uploads/equipment/`. Keep this folder when backing up the application and database.

## Team members page
Admins can add a member with full details: account (name, email, temporary password, specialty), contact and background (phone, location, portfolio link, experience, skills) and equipment (checklist, notes, up to six photos). Accepted applications carry all their details over to the new member. Details are shown on each member's profile. Existing databases are upgraded automatically on start.
