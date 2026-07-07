from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash
from predict import get_prediction
from scheduler import generate_schedule, generate_multi_day_schedule
from database import db
from auth import login_required, get_current_user
import os
import json
from datetime import datetime

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

@app.route('/')
def index():
    """Home page - redirects to dashboard if logged in, else to login"""
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    """User registration"""
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        # Validation
        if not username or not email or not password:
            flash('All fields are required', 'error')
            return render_template('register.html')
        
        if password != confirm_password:
            flash('Passwords do not match', 'error')
            return render_template('register.html')
        
        if len(password) < 6:
            flash('Password must be at least 6 characters', 'error')
            return render_template('register.html')
        
        # Create user
        result = db.create_user(username, email, password)
        
        if result['success']:
            flash('Registration successful! Please login.', 'success')
            return redirect(url_for('login'))
        else:
            flash(result.get('error', 'Registration failed'), 'error')
            return render_template('register.html')
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    """User login"""
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        if not username or not password:
            flash('Username and password are required', 'error')
            return render_template('login.html')
        
        result = db.verify_user(username, password)
        
        if result['success']:
            session['user_id'] = result['user']['id']
            session['username'] = result['user']['username']
            flash(f'Welcome back, {result["user"]["username"]}!', 'success')
            
            # Redirect to next page if provided, else dashboard
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('dashboard'))
        else:
            flash(result.get('error', 'Invalid credentials'), 'error')
            return render_template('login.html')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    """User logout"""
    session.clear()
    flash('You have been logged out', 'info')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    """User dashboard - main schedule interface with task insights"""
    user = get_current_user()
    if user is None:
        flash('Session expired. Please login again.', 'error')
        return redirect(url_for('login'))
    
    # Get tasks with progress for statistics
    tasks = db.get_tasks_with_progress(user['id'], include_expired=False)
    
    # Calculate statistics
    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t.get('remaining_hours', t['estimated_hours']) < 0.1)
    in_progress_tasks = sum(1 for t in tasks if 0.1 <= t.get('remaining_hours', t['estimated_hours']) < t['estimated_hours'])
    not_started_tasks = total_tasks - completed_tasks - in_progress_tasks
    
    # Tasks by type
    tasks_by_type = {}
    for task in tasks:
        task_type = task.get('task_type', 'Other')
        tasks_by_type[task_type] = tasks_by_type.get(task_type, 0) + 1
    
    # Tasks by subject
    tasks_by_subject = {}
    for task in tasks:
        subject = task.get('subject', 'Other')
        tasks_by_subject[subject] = tasks_by_subject.get(subject, 0) + 1
    
    # Time statistics
    total_estimated_hours = sum(t['estimated_hours'] for t in tasks)
    total_completed_hours = sum(t.get('completed_hours', 0) for t in tasks)
    total_remaining_hours = sum(t.get('remaining_hours', t['estimated_hours']) for t in tasks)
    
    # Progress percentage
    overall_progress = (total_completed_hours / total_estimated_hours * 100) if total_estimated_hours > 0 else 0
    
    stats = {
        'total_tasks': total_tasks,
        'completed_tasks': completed_tasks,
        'in_progress_tasks': in_progress_tasks,
        'not_started_tasks': not_started_tasks,
        'tasks_by_type': tasks_by_type,
        'tasks_by_subject': tasks_by_subject,
        'total_estimated_hours': round(total_estimated_hours, 1),
        'total_completed_hours': round(total_completed_hours, 1),
        'total_remaining_hours': round(total_remaining_hours, 1),
        'overall_progress': round(overall_progress, 1)
    }
    
    # Convert stats to JSON for template
    stats_json = json.dumps(stats)
    
    return render_template('dashboard.html', user=user, stats=stats, stats_json=stats_json, tasks=tasks)

@app.route('/predict_tasks', methods=['GET', 'POST'])
@login_required
def predict_tasks():
    """Predict task time using ML model"""
    user = get_current_user()
    if user is None:
        flash('Session expired. Please login again.', 'error')
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        # Get form data
        form_data = {
            'task_type': request.form.get('task_type', '').strip(),
            'subject': request.form.get('subject', '').strip(),
            'complexity': request.form.get('complexity', '').strip(),
            'size_metric': request.form.get('size_metric', '').strip(),
            'team_size': request.form.get('team_size', '').strip(),
            'due_date': request.form.get('due_date', '').strip()
        }
        
        task_title = request.form.get('task_title', '').strip()
        
        # Validate required fields
        required_fields = ['task_type', 'subject', 'complexity', 'size_metric', 'team_size', 'due_date']
        missing = [field for field in required_fields if not form_data[field]]
        
        if missing:
            flash(f'Missing required fields: {", ".join(missing)}', 'error')
            return render_template('predict_tasks.html', user=user)
        
        # Get ML prediction
        result = get_prediction(form_data)
        
        if result.get('success'):
            # Store prediction in session for display
            if 'predictions' not in session:
                session['predictions'] = []
            
            prediction_data = {
                'title': task_title or form_data['task_type'],
                'task_type': form_data['task_type'],
                'subject': form_data['subject'],
                'complexity': form_data['complexity'],
                'estimated_hours': result['estimated_hours'],
                'due_date': form_data['due_date'],
                'confidence': result.get('confidence', 'medium'),
                'breakdown': result.get('breakdown', {})
            }
            
            session['predictions'].append(prediction_data)
            session.modified = True
            
            flash(f'Prediction successful! Estimated time: {result["estimated_hours"]} hours', 'success')
        else:
            flash(f'Prediction failed: {result.get("error", "Unknown error")}', 'error')
        
        return redirect(url_for('predict_tasks'))
    
    # GET request - show prediction form and stored predictions
    predictions = session.get('predictions', [])
    return render_template('predict_tasks.html', user=user, predictions=predictions)

@app.route('/add_to_schedule', methods=['POST'])
@login_required
def add_to_schedule():
    """Add a predicted task directly to schedule generation"""
    # Store task in session to pre-fill schedule form
    task_data = {
        'title': request.form.get('task_title', ''),
        'task_type': request.form.get('task_type', ''),
        'subject': request.form.get('subject', ''),
        'complexity': request.form.get('complexity', ''),
        'estimated_hours': float(request.form.get('estimated_hours', 0)),
        'due_date': request.form.get('due_date', '4-7 days')
    }
    
    if 'schedule_tasks' not in session:
        session['schedule_tasks'] = []
    
    session['schedule_tasks'].append(task_data)
    session.modified = True
    
    flash('Task added to schedule!', 'success')
    return redirect(url_for('generate_schedule_endpoint'))

@app.route('/clear_predictions', methods=['POST'])
@login_required
def clear_predictions():
    """Clear stored predictions"""
    session.pop('predictions', None)
    session.pop('schedule_tasks', None)
    flash('Predictions cleared', 'info')
    return redirect(url_for('predict_tasks'))

@app.route('/my_schedule', methods=['GET', 'POST'])
@login_required
def my_schedule():
    """Main schedule interface: Add tasks and generate multi-day schedule until deadlines"""
    user = get_current_user()
    
    # Safety check - should not happen due to decorator, but handle gracefully
    if user is None:
        flash('Session expired. Please login again.', 'error')
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'add_task':
            # Get task details from form
            task_type = request.form.get('task_type', '').strip()
            subject = request.form.get('subject', '').strip()
            complexity = request.form.get('complexity', '').strip()
            size_metric = request.form.get('size_metric', '').strip()
            team_size = request.form.get('team_size', '').strip()
            due_date = request.form.get('due_date', '').strip()
            task_title = request.form.get('task_title', '').strip()
            
            # Validate
            required_fields = ['task_type', 'subject', 'complexity', 'size_metric', 'team_size', 'due_date']
            missing = [f for f in required_fields if not request.form.get(f, '').strip()]
            
            if missing:
                flash(f'Missing required fields: {", ".join(missing)}', 'error')
                return redirect(url_for('my_schedule'))
            
            # Get ML prediction
            prediction_result = get_prediction({
                'task_type': task_type,
                'subject': subject,
                'complexity': complexity,
                'size_metric': size_metric,
                'team_size': team_size,
                'due_date': due_date
            })
            
            if prediction_result.get('success'):
                # Store task in database (persistent until due date)
                result = db.add_task(
                    user_id=user['id'],
                    title=task_title or task_type,
                    task_type=task_type,
                    subject=subject,
                    complexity=complexity,
                    estimated_hours=prediction_result['estimated_hours'],
                    due_date=due_date,
                    confidence=prediction_result.get('confidence', 'medium'),
                    size_metric=size_metric,
                    team_size=team_size
                )
                
                if result['success']:
                    flash(f'Task "{task_title or task_type}" added! Predicted time: {prediction_result["estimated_hours"]} hours. Task will remain active until due date.', 'success')
                else:
                    flash(f'Failed to save task: {result.get("error", "Unknown error")}', 'error')
            else:
                flash(f'Prediction failed: {prediction_result.get("error", "Unknown error")}', 'error')
            
            return redirect(url_for('my_schedule'))
        
        elif action == 'generate_schedule':
            # Generate schedule (today or until deadline)
            # Load tasks from database with progress (active tasks only)
            db_tasks = db.get_tasks_with_progress(user['id'], include_expired=False)
            
            # Clean up expired tasks
            db.cleanup_expired_tasks(user['id'])
            
            if not db_tasks:
                flash('Please add at least one task first', 'error')
                return redirect(url_for('my_schedule'))
            
            # Convert database tasks to scheduler format, using remaining hours
            tasks = []
            for db_task in db_tasks:
                # Use remaining hours instead of estimated hours for incomplete tasks
                remaining = db_task.get('remaining_hours', db_task['estimated_hours'])
                if remaining > 0.1:  # Only include tasks with remaining work
                    tasks.append({
                        'id': db_task['id'],  # Include task ID for progress tracking
                        'title': db_task['title'],
                        'task_type': db_task['task_type'],
                        'subject': db_task['subject'],
                        'complexity': db_task['complexity'],
                        'estimated_hours': remaining,  # Use remaining hours
                        'due_date': db_task['due_date']
                    })
            
            schedule_type = request.form.get('schedule_type', 'deadline')
            
            # Get user's fixed commitments
            user_commitments = db.get_fixed_commitments(user['id'])
            fixed_commitments = []
            for c in user_commitments:
                fixed_commitments.append({
                    'type': c['type'],
                    'title': c['title'],
                    'start': c['start_time'],
                    'end': c['end_time'],
                    'day_of_week': c.get('day_of_week')
                })
            
            # Get user preferences
            user_prefs = db.get_user_preferences(user['id'])
            user_preferences = {
                'max_study_hours': user_prefs['max_study_hours'],
                'buffer_minutes': user_prefs['buffer_minutes'],
                'preferred_start_time': user_prefs['preferred_start_time'],  # Day start (when sleep ends)
                'preferred_end_time': user_prefs['preferred_end_time']      # Day end (when sleep starts)
            }
            
            if schedule_type == 'today':
                # Generate today's schedule only
                today = datetime.now().strftime('%Y-%m-%d')
                day_name = datetime.now().strftime('%A')
                
                # Get today's fixed commitments
                today_commitments = db.get_fixed_commitments(user['id'], day_name)
                today_fixed = [
                    {
                        'type': c['type'],
                        'title': c['title'],
                        'start': c['start_time'],
                        'end': c['end_time']
                    }
                    for c in today_commitments
                ]
                
                result = generate_schedule(
                    tasks=tasks,
                    fixed_commitments=today_fixed,
                    date=today,
                    user_preferences=user_preferences
                )
                
                if result.get('success'):
                    # Check for missed tasks before showing schedule
                    missed_tasks = db.get_missed_tasks(user['id'], before_date=today)
                    if missed_tasks:
                        missed_count = len(missed_tasks)
                        missed_list = ', '.join([t['task_title'] for t in missed_tasks[:3]])
                        if missed_count > 3:
                            missed_list += f' and {missed_count - 3} more'
                        flash(f'⚠️ Note: {missed_count} incomplete task(s) from previous days have been included: {missed_list}', 'info')
                    # Format as single day schedule for display
                    result['schedules'] = {
                        today: {
                            'date': today,
                            'day_name': day_name,
                            'schedule': result['schedule'],
                            'total_study_hours': result['total_study_hours'],
                            'tasks_scheduled': result['tasks_scheduled']
                        }
                    }
                    result['start_date'] = today
                    result['end_date'] = today
                    result['total_days'] = 1
                    return render_template('multi_day_schedule.html', user=user, result=result, tasks=tasks)
                else:
                    flash(f'Schedule generation failed: {result.get("error")}', 'error')
                    return redirect(url_for('my_schedule'))
            else:
                # Generate multi-day schedule until deadline
                result = generate_multi_day_schedule(
                    tasks=tasks,
                    fixed_commitments=fixed_commitments,
                    start_date='today',
                    user_preferences=user_preferences
                )
                
                if result.get('success'):
                    # Check for missed tasks before showing schedule
                    today = datetime.now().date().isoformat()
                    missed_tasks = db.get_missed_tasks(user['id'], before_date=today)
                    if missed_tasks:
                        missed_count = len(missed_tasks)
                        missed_list = ', '.join([t['task_title'] for t in missed_tasks[:3]])
                        if missed_count > 3:
                            missed_list += f' and {missed_count - 3} more'
                        flash(f'⚠️ Note: {missed_count} incomplete task(s) from previous days have been included: {missed_list}', 'info')
                    return render_template('multi_day_schedule.html', user=user, result=result, tasks=tasks)
                else:
                    flash(f'Schedule generation failed: {result.get("error")}', 'error')
                    return redirect(url_for('my_schedule'))
        
        elif action == 'remove_task':
            task_id = request.form.get('task_id', '').strip()
            if task_id:
                result = db.delete_task(user['id'], task_id)
                if result['success']:
                    flash('Task removed successfully', 'info')
                else:
                    flash(f'Failed to remove task: {result.get("error", "Unknown error")}', 'error')
            else:
                flash('Invalid task ID', 'error')
            return redirect(url_for('my_schedule'))
        
        elif action == 'clear_all':
            # Delete all tasks for user
            db_tasks = db.get_user_tasks(user['id'], include_expired=True)
            deleted_count = 0
            for task in db_tasks:
                result = db.delete_task(user['id'], task['id'])
                if result['success']:
                    deleted_count += 1
            flash(f'Removed {deleted_count} task(s)', 'info')
            return redirect(url_for('my_schedule'))
    
    # GET request - show task list and form
    # Load tasks from database with progress
    db.cleanup_expired_tasks(user['id'])  # Clean up expired tasks
    db_tasks = db.get_tasks_with_progress(user['id'], include_expired=False)
    
    # Check for missed tasks from previous days
    today = datetime.now().date().isoformat()
    missed_tasks = db.get_missed_tasks(user['id'], before_date=today)
    
    # Show warning if there are missed tasks
    if missed_tasks:
        missed_count = len(missed_tasks)
        missed_list = ', '.join([t['task_title'] for t in missed_tasks[:3]])
        if missed_count > 3:
            missed_list += f' and {missed_count - 3} more'
        flash(f'⚠️ Warning: {missed_count} task(s) were not completed on scheduled days: {missed_list}. These tasks have been moved forward.', 'warning')
    
    # Convert to format expected by template
    tasks = []
    for db_task in db_tasks:
        tasks.append({
            'id': db_task['id'],
            'title': db_task['title'],
            'task_type': db_task['task_type'],
            'subject': db_task['subject'],
            'complexity': db_task['complexity'],
            'estimated_hours': db_task['estimated_hours'],
            'remaining_hours': db_task.get('remaining_hours', db_task['estimated_hours']),
            'completed_hours': db_task.get('completed_hours', 0.0),
            'progress_percentage': db_task.get('progress_percentage', 0.0),
            'due_date': db_task['due_date'],
            'due_date_calculated': db_task['due_date_calculated'],
            'confidence': db_task['confidence']
        })
    
    return render_template('my_schedule.html', user=user, tasks=tasks, missed_tasks=missed_tasks)

@app.route('/record_progress', methods=['POST'])
@login_required
def record_progress():
    """Record progress on a scheduled task"""
    try:
        user = get_current_user()
        if user is None:
            return jsonify({'success': False, 'error': 'Session expired. Please login again.'}), 401
        
        data = request.json if request.is_json else request.form.to_dict()
        
        task_id = str(data.get('task_id', '')).strip()
        date = data.get('date', datetime.now().date().isoformat())
        hours_completed = float(data.get('hours_completed', 0))
        notes = data.get('notes', '').strip()
        
        if not task_id:
            return jsonify({'success': False, 'error': 'Invalid task ID'}), 400
        
        if hours_completed < 0:
            return jsonify({'success': False, 'error': 'Hours completed must be non-negative'}), 400
        
        # Check if task should be marked as checked (if hours completed > 0)
        checked = hours_completed > 0
        
        result = db.record_task_progress(
            user_id=user['id'],
            task_id=task_id,
            date=date,
            hours_completed=hours_completed,
            notes=notes if notes else None,
            checked=checked
        )
        
        if result['success']:
            # Get updated remaining hours
            remaining = db.get_remaining_hours_for_task(user['id'], task_id)
            
            # Check for missed tasks from previous days
            missed_tasks = db.get_missed_tasks(user['id'])
            
            return jsonify({
                'success': True,
                'remaining_hours': remaining,
                'checked': checked,
                'message': f'Progress recorded: {hours_completed} hours completed',
                'missed_tasks_count': len(missed_tasks) if missed_tasks else 0
            })
        else:
            return jsonify({'success': False, 'error': result.get('error', 'Failed to record progress')}), 500
            
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/get_task_progress', methods=['GET'])
@login_required
def get_task_progress():
    """Get progress for a specific task and date"""
    try:
        user = get_current_user()
        if user is None:
            return jsonify({'success': False, 'error': 'Session expired. Please login again.'}), 401
        
        task_id = request.args.get('task_id', '').strip()
        date = request.args.get('date', datetime.now().date().isoformat())
        
        if not task_id:
            return jsonify({'success': False, 'error': 'Invalid task ID'}), 400
        
        progress = db.get_task_progress(user['id'], task_id=task_id, date=date)
        
        if progress:
            return jsonify({
                'success': True,
                'progress': progress
            })
        else:
            return jsonify({
                'success': True,
                'progress': None
            })
            
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/mark_task_checked', methods=['POST'])
@login_required
def mark_task_checked():
    """Mark a task as checked/completed for a specific date, or uncheck it"""
    try:
        user = get_current_user()
        if user is None:
            return jsonify({'success': False, 'error': 'Session expired. Please login again.'}), 401
        
        data = request.json if request.is_json else request.form.to_dict()
        
        task_id = str(data.get('task_id', '')).strip()
        date = data.get('date', datetime.now().date().isoformat())
        checked = data.get('checked', True)  # Default to True for backward compatibility
        hours_completed = data.get('hours_completed', None)  # Optional: if provided, use it
        
        if not task_id:
            return jsonify({'success': False, 'error': 'Invalid task ID'}), 400
        
        result = db.mark_task_checked(user['id'], task_id, date, hours_completed=hours_completed, checked=checked)
        
        if result['success']:
            # Get updated remaining hours
            remaining = db.get_remaining_hours_for_task(user['id'], task_id)
            
            return jsonify({
                'success': True,
                'message': 'Task marked as completed for this day' if checked else 'Task unchecked',
                'remaining_hours': remaining,
                'checked': checked
            })
        else:
            return jsonify({'success': False, 'error': result.get('error', 'Failed to mark task as checked')}), 500
            
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    """User settings - manage fixed commitments and preferences"""
    user = get_current_user()
    
    # Safety check
    if user is None:
        flash('Session expired. Please login again.', 'error')
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'add_commitment':
            title = request.form.get('title', '').strip()
            type = request.form.get('type', 'other')
            start_time = request.form.get('start_time', '')
            end_time = request.form.get('end_time', '')
            day_of_week = request.form.get('day_of_week', '')
            
            if title and start_time and end_time:
                result = db.add_fixed_commitment(
                    user['id'], title, type, start_time, end_time, 
                    day_of_week if day_of_week else None
                )
                if result['success']:
                    flash('Fixed commitment added successfully', 'success')
                else:
                    flash(result.get('error', 'Failed to add commitment'), 'error')
            else:
                flash('All fields are required', 'error')
        
        elif action == 'delete_commitment':
            commitment_id = request.form.get('commitment_id')
            if commitment_id:
                result = db.delete_fixed_commitment(user['id'], commitment_id)
                if result['success']:
                    flash('Commitment deleted successfully', 'success')
                else:
                    flash(result.get('error', 'Failed to delete'), 'error')
        
        elif action == 'update_preferences':
            max_study_hours = request.form.get('max_study_hours')
            buffer_minutes = request.form.get('buffer_minutes')
            preferred_start_time = request.form.get('preferred_start_time')
            preferred_end_time = request.form.get('preferred_end_time')
            
            prefs = {}
            if max_study_hours:
                try:
                    prefs['max_study_hours'] = int(max_study_hours)
                except:
                    pass
            if buffer_minutes:
                try:
                    prefs['buffer_minutes'] = int(buffer_minutes)
                except:
                    pass
            if preferred_start_time:
                prefs['preferred_start_time'] = preferred_start_time
            if preferred_end_time:
                prefs['preferred_end_time'] = preferred_end_time
            
            if prefs:
                result = db.update_user_preferences(user['id'], **prefs)
                if result['success']:
                    flash('Preferences updated successfully', 'success')
                else:
                    flash(result.get('error', 'Failed to update preferences'), 'error')
        
        return redirect(url_for('settings'))
    
    # GET request - show settings
    fixed_commitments = db.get_fixed_commitments(user['id'])
    preferences = db.get_user_preferences(user['id'])
    
    return render_template('settings.html', 
                         user=user, 
                         fixed_commitments=fixed_commitments,
                         preferences=preferences)

@app.route('/predict', methods=['POST'])
def predict():
    try:
        form_data = {
            'task_type': request.json.get('task_type'),
            'subject': request.json.get('subject'),
            'complexity': request.json.get('complexity'),
            'size_metric': request.json.get('size_metric'),
            'team_size': request.json.get('team_size'),
            'due_date': request.json.get('due_date')
        }
        
        required_fields = ['task_type', 'subject', 'complexity', 'size_metric', 'team_size', 'due_date']
        for field in required_fields:
            if not form_data[field]:
                return jsonify({'success': False, 'error': f'Missing field: {field}'}), 400
        
        result = get_prediction(form_data)
        # Also print the prediction and input to the server terminal for debugging/visibility
        try:
            if result.get('success'):
                # Support both shapes: nested `prediction` or flat keys
                if 'prediction' in result and isinstance(result['prediction'], dict):
                    pred = result['prediction']
                else:
                    pred = {
                        'estimated_hours': result.get('estimated_hours'),
                        'breakdown': result.get('breakdown'),
                        'confidence': result.get('confidence'),
                        'method': result.get('method', 'ml')
                    }

                print(f"[PREDICT] input={form_data} -> estimated_hours={pred.get('estimated_hours')} confidence={pred.get('confidence')} method={pred.get('method','ml')}")
            else:
                print(f"[PREDICT] input={form_data} -> ERROR: {result.get('error')}")
        except Exception as log_e:
            # Don't let logging break the response flow
            print(f"[PREDICT] logging failed: {log_e}")
        
        if result['success']:
            return jsonify({
                'success': True,
                'prediction': {
                    'estimated_hours': result['estimated_hours'],
                    'breakdown': result['breakdown'],
                    'confidence': result['confidence'],
                    'method': result.get('method', 'ml')
                }
            })
        else:
            return jsonify({'success': False, 'error': result['error']}), 500
            
    except Exception as e:
        return jsonify({'success': False, 'error': f'Prediction failed: {str(e)}'}), 500

@app.route('/generate_schedule', methods=['GET', 'POST'])
@login_required
def generate_schedule_endpoint():
    """
    Generate optimized daily schedule from tasks with ML-predicted durations
    Uses user's stored fixed commitments and preferences
    """
    try:
        user = get_current_user()
        if user is None:
            flash('Session expired. Please login again.', 'error')
            return redirect(url_for('login'))
        
        if request.method == 'GET':
            # Check if there are tasks from predictions in session
            schedule_tasks = session.get('schedule_tasks', [])
            # Get user preferences to pre-fill the form
            user_prefs = db.get_user_preferences(user['id'])
            return render_template('generate_schedule.html', user=user, schedule_tasks=schedule_tasks, 
                                 preferences=user_prefs)
        
        # POST request - generate schedule
        data = request.json if request.is_json else request.form.to_dict()
        
        # Get tasks from form or JSON
        if request.is_json:
            tasks = data.get('tasks', [])
        else:
            # Parse tasks from form (for form-based submission)
            tasks = []
            task_count = int(data.get('task_count', 0))
            for i in range(task_count):
                title = data.get(f'task_{i}_title', '').strip()
                hours_str = data.get(f'task_{i}_hours', '').strip()
                
                # Skip empty tasks
                if not title or not hours_str:
                    continue
                
                try:
                    estimated_hours = float(hours_str)
                    if estimated_hours <= 0:
                        continue
                except (ValueError, TypeError):
                    continue
                
                task = {
                    'title': title,
                    'task_type': data.get(f'task_{i}_type', ''),
                    'subject': data.get(f'task_{i}_subject', ''),
                    'complexity': data.get(f'task_{i}_complexity', 'Intermediate'),
                    'estimated_hours': estimated_hours,
                    'due_date': data.get(f'task_{i}_due_date', '4-7 days')
                }
                tasks.append(task)
        
        if not tasks:
            if request.is_json:
                return jsonify({'success': False, 'error': 'Tasks list cannot be empty'}), 400
            else:
                flash('Please add at least one task', 'error')
                return redirect(url_for('generate_schedule_endpoint'))
        
        # Get user's fixed commitments and preferences from database
        date = data.get('date', 'today')
        day_name = None
        if date and date != 'today':
            try:
                parsed_date = datetime.strptime(date, '%Y-%m-%d')
                day_name = parsed_date.strftime('%A')
            except:
                pass
        
        user_commitments = db.get_fixed_commitments(user['id'], day_name)
        fixed_commitments = [
            {
                'type': c['type'],
                'title': c['title'],
                'start': c['start_time'],
                'end': c['end_time']
            }
            for c in user_commitments
        ]
        
        user_prefs = db.get_user_preferences(user['id'])
        # Allow override from form, but use user defaults if not provided
        user_preferences = {
            'max_study_hours': user_prefs['max_study_hours'],
            'buffer_minutes': user_prefs['buffer_minutes'],
            'preferred_start_time': data.get('preferred_start_time', user_prefs['preferred_start_time']),  # Day start (when sleep ends)
            'preferred_end_time': data.get('preferred_end_time', user_prefs['preferred_end_time'])      # Day end (when sleep starts)
        }
        
        # Generate schedule
        result = generate_schedule(
            tasks=tasks,
            fixed_commitments=fixed_commitments,
            date=date,
            user_preferences=user_preferences
        )
        
        # Log schedule generation
        if result.get('success'):
            print(f"[SCHEDULE] User {user['username']} - Generated schedule for {date}")
            print(f"  Tasks scheduled: {result.get('tasks_scheduled', 0)}/{result.get('tasks_total', 0)}")
            print(f"  Total study hours: {result.get('total_study_hours', 0)}/{result.get('max_study_hours', 8)}")
        else:
            print(f"[SCHEDULE] ERROR: {result.get('error')}")
        
        if request.is_json:
            return jsonify(result)
        else:
            # Render schedule page
            # Ensure date is in YYYY-MM-DD format
            if date == 'today':
                date = datetime.now().strftime('%Y-%m-%d')
            return render_template('schedule_result.html', 
                                 user=user, 
                                 result=result,
                                 date=date)
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Schedule generation failed: {str(e)}'
        }), 500

@app.route('/predict_and_schedule', methods=['POST'])
@login_required
def predict_and_schedule():
    """
    Combined endpoint: Predict task durations using ML, then generate schedule
    
    Expected JSON payload:
    {
        "tasks": [
            {
                "title": "NLP Assignment",
                "task_type": "Programming",
                "subject": "Machine Learning",
                "complexity": "Advanced",
                "size_metric": "5-6 questions",
                "team_size": "Individual",
                "due_date": "Today/Tomorrow"
            },
            ...
        ],
        "fixed_commitments": [...],  // Optional
        "user_preferences": {...},    // Optional
        "date": "today"              // Optional
    }
    """
    try:
        data = request.json
        
        if 'tasks' not in data:
            return jsonify({'success': False, 'error': 'Missing required field: tasks'}), 400
        
        task_inputs = data.get('tasks', [])
        if not task_inputs:
            return jsonify({'success': False, 'error': 'Tasks list cannot be empty'}), 400
        
        # Step 1: Predict durations for all tasks
        tasks_with_predictions = []
        prediction_errors = []
        
        for i, task_input in enumerate(task_inputs):
            # Required fields for prediction
            required_fields = ['task_type', 'subject', 'complexity', 'size_metric', 'team_size', 'due_date']
            missing = [field for field in required_fields if field not in task_input]
            
            if missing:
                prediction_errors.append(f'Task {i+1} missing fields for prediction: {", ".join(missing)}')
                continue
            
            # Get ML prediction
            prediction_result = get_prediction({
                'task_type': task_input['task_type'],
                'subject': task_input['subject'],
                'complexity': task_input['complexity'],
                'size_metric': task_input['size_metric'],
                'team_size': task_input['team_size'],
                'due_date': task_input['due_date']
            })
            
            if prediction_result.get('success'):
                # Combine task info with prediction
                task_with_prediction = {
                    'title': task_input.get('title', task_input.get('task_type', 'Task')),
                    'task_type': task_input['task_type'],
                    'subject': task_input['subject'],
                    'complexity': task_input['complexity'],
                    'estimated_hours': prediction_result['estimated_hours'],
                    'due_date': task_input['due_date'],
                    'prediction_confidence': prediction_result.get('confidence', 'medium')
                }
                tasks_with_predictions.append(task_with_prediction)
            else:
                prediction_errors.append(f'Task {i+1} prediction failed: {prediction_result.get("error", "Unknown error")}')
        
        if not tasks_with_predictions:
            return jsonify({
                'success': False,
                'error': 'No tasks could be predicted. Errors: ' + '; '.join(prediction_errors)
            }), 400
        
        # Step 2: Generate schedule using user's stored data
        user = get_current_user()
        if user is None:
            return jsonify({'success': False, 'error': 'Session expired. Please login again.'}), 401
        
        date = data.get('date', 'today')
        
        # Get user's fixed commitments and preferences
        day_name = None
        if date and date != 'today':
            try:
                parsed_date = datetime.strptime(date, '%Y-%m-%d')
                day_name = parsed_date.strftime('%A')
            except:
                pass
        
        user_commitments = db.get_fixed_commitments(user['id'], day_name)
        fixed_commitments = [
            {
                'type': c['type'],
                'title': c['title'],
                'start': c['start_time'],
                'end': c['end_time']
            }
            for c in user_commitments
        ]
        
        # Allow override from request, but use user defaults
        user_prefs = db.get_user_preferences(user['id'])
        user_preferences = {
            'max_study_hours': data.get('user_preferences', {}).get('max_study_hours', user_prefs['max_study_hours']),
            'buffer_minutes': data.get('user_preferences', {}).get('buffer_minutes', user_prefs['buffer_minutes']),
            'preferred_start_time': data.get('user_preferences', {}).get('preferred_start_time', user_prefs['preferred_start_time']),
            'preferred_end_time': data.get('user_preferences', {}).get('preferred_end_time', user_prefs['preferred_end_time'])
        }
        
        schedule_result = generate_schedule(
            tasks=tasks_with_predictions,
            fixed_commitments=fixed_commitments,
            date=date,
            user_preferences=user_preferences
        )
        
        # Combine results
        if schedule_result.get('success'):
            schedule_result['prediction_warnings'] = prediction_errors if prediction_errors else None
            schedule_result['tasks_with_predictions'] = tasks_with_predictions
        else:
            schedule_result['prediction_errors'] = prediction_errors
        
        # Log combined operation
        if schedule_result.get('success'):
            print(f"[PREDICT_AND_SCHEDULE] Generated schedule for {date}")
            print(f"  Tasks predicted: {len(tasks_with_predictions)}/{len(task_inputs)}")
            print(f"  Tasks scheduled: {schedule_result.get('tasks_scheduled', 0)}/{schedule_result.get('tasks_total', 0)}")
            print(f"  Total study hours: {schedule_result.get('total_study_hours', 0)}/{schedule_result.get('max_study_hours', 8)}")
        
        return jsonify(schedule_result)
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Predict and schedule failed: {str(e)}'
        }), 500

if __name__ == '__main__':
    # Resolve model path relative to project root (one level up from app/)
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    model_path = os.path.join(base_dir, 'models', 'time_predictor_model.joblib')

    if not os.path.exists(model_path):
        print("❌ ML model not found! Please run: python models/train_model.py")
        exit(1)

    print("🚀 Starting StudySync ML Server...")
    app.run(debug=True, port=5000)