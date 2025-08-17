import os
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, time

# --- App Initialization ---
app = Flask(__name__)

# --- Database Configuration ---
# Use the absolute path for the database file to avoid issues.
project_dir = os.path.dirname(os.path.abspath(__file__))
database_file = f"sqlite:///{os.path.join(project_dir, 'medication.db')}"
app.config['SQLALCHEMY_DATABASE_URI'] = database_file
app.config['SECRET_KEY'] = 'your_super_secret_key' # Change this for production
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# --- Database Models ---
class Patient(db.Model):
    """Represents a patient in the database."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    medications = db.relationship('Medication', backref='patient', lazy=True, cascade="all, delete-orphan")

    def __repr__(self):
        return f'<Patient {self.name}>'

class Medication(db.Model):
    """Represents a medication prescribed to a patient."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    dosage = db.Column(db.String(100), nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    doses = db.relationship('Dose', backref='medication', lazy=True, cascade="all, delete-orphan")

    def __repr__(self):
        return f'<Medication {self.name}>'

class Dose(db.Model):
    """Represents a single dose of a medication to be taken at a specific time."""
    id = db.Column(db.Integer, primary_key=True)
    medication_id = db.Column(db.Integer, db.ForeignKey('medication.id'), nullable=False)
    scheduled_time = db.Column(db.Time, nullable=False)
    taken_at = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), nullable=False, default='Pending') # Pending, Taken, Missed

    def __repr__(self):
        return f'<Dose {self.id} for Medication {self.medication_id}>'


# --- Routes ---
@app.route('/')
def index():
    """Home page."""
    return render_template('index.html')

@app.route('/add', methods=['GET', 'POST'])
def add_medication():
    """Handles adding a new patient and their medication schedule."""
    if request.method == 'POST':
        patient_name = request.form.get('patient_name').strip()
        medication_name = request.form.get('medication_name').strip()
        dosage = request.form.get('dosage').strip()
        reminder_times = request.form.getlist('reminder_times')

        # Basic validation
        if not all([patient_name, medication_name, dosage, reminder_times]):
            flash('All fields are required.', 'danger')
            return redirect(url_for('add_medication'))

        # Find or create patient
        patient = Patient.query.filter_by(name=patient_name).first()
        if not patient:
            patient = Patient(name=patient_name)
            db.session.add(patient)
            db.session.commit() # Commit to get patient.id

        # Create medication
        new_medication = Medication(
            name=medication_name,
            dosage=dosage,
            patient_id=patient.id
        )
        db.session.add(new_medication)
        db.session.commit() # Commit to get medication.id

        # Create doses for the medication
        for t in reminder_times:
            if t: # Ensure time string is not empty
                try:
                    reminder_time_obj = datetime.strptime(t, '%H:%M').time()
                    dose = Dose(
                        medication_id=new_medication.id,
                        scheduled_time=reminder_time_obj
                    )
                    db.session.add(dose)
                except ValueError:
                    flash(f"Invalid time format for '{t}'. Please use HH:MM.", 'danger')
                    # Rollback changes if a time is invalid
                    db.session.rollback()
                    return redirect(url_for('add_medication'))

        db.session.commit()
        flash('Medication schedule added successfully!', 'success')
        return redirect(url_for('patients'))

    return render_template('add_medication.html')


@app.route('/patients')
def patients():
    """Displays all patients and their medication schedules."""
    all_patients = Patient.query.order_by(Patient.name).all()
    return render_template('patients.html', patients=all_patients)


@app.route('/update_dose/<int:dose_id>/<string:status>')
def update_dose(dose_id, status):
    """Marks a dose as 'Taken' or 'Missed'."""
    dose = Dose.query.get_or_404(dose_id)
    if status.lower() == 'taken':
        dose.status = 'Taken'
        dose.taken_at = datetime.utcnow()
        flash(f"{dose.medication.name} marked as taken.", 'success')
    elif status.lower() == 'missed':
        dose.status = 'Missed'
        dose.taken_at = None # Clear taken_at if marked as missed
        flash(f"{dose.medication.name} marked as missed.", 'warning')
    else:
        flash('Invalid status update.', 'danger')

    db.session.commit()
    return redirect(url_for('patients'))

@app.route('/history/<int:patient_id>')
def history(patient_id):
    """Displays the adherence history for a specific patient."""
    patient = Patient.query.get_or_404(patient_id)
    
    total_doses = 0
    taken_doses = 0
    all_med_doses = []

    for med in patient.medications:
        doses = Dose.query.filter_by(medication_id=med.id).all()
        med_total = len(doses)
        med_taken = len([d for d in doses if d.status == 'Taken'])
        
        total_doses += med_total
        taken_doses += med_taken
        all_med_doses.extend(doses)

    adherence_percentage = (taken_doses / total_doses * 100) if total_doses > 0 else 0
    
    # Sort all doses by time for display
    all_med_doses.sort(key=lambda x: x.scheduled_time)

    return render_template(
        'history.html',
        patient=patient,
        adherence=adherence_percentage,
        doses=all_med_doses
    )

@app.route('/delete_patient/<int:patient_id>', methods=['POST'])
def delete_patient(patient_id):
    """Deletes a patient and all their associated data."""
    patient = Patient.query.get_or_404(patient_id)
    db.session.delete(patient)
    db.session.commit()
    flash(f'Patient {patient.name} and all their data have been deleted.', 'success')
    return redirect(url_for('patients'))


# --- Main Execution ---
if __name__ == '__main__':
    with app.app_context():
        # This will create the database file and tables if they don't exist.
        db.create_all()
    app.run(debug=True)
