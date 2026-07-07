"""
Authentication helpers for Flask sessions
"""
from functools import wraps
from flask import session, redirect, url_for, request

def login_required(f):
    """Decorator to require login for routes"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login', next=request.url))
        
        # Verify user still exists in database
        user = get_current_user()
        if user is None:
            # User doesn't exist or database error - clear session and redirect to login
            session.clear()
            from flask import flash
            flash('Session expired. Please login again.', 'error')
            return redirect(url_for('login'))
        
        return f(*args, **kwargs)
    return decorated_function

def get_current_user():
    """Get current logged-in user from session"""
    if 'user_id' not in session:
        return None
    
    try:
        from database import db
        return db.get_user_by_id(session['user_id'])
    except Exception as e:
        # If database lookup fails, return None
        # This will be handled by login_required decorator
        print(f"Error getting user: {e}")
        return None

