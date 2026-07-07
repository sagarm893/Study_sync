"""
Database models for user authentication and schedule preferences
Using MongoDB for data storage
"""
import os
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from bson import ObjectId
from bson.errors import InvalidId


class Database:
    def __init__(self, connection_string=None, db_name=None):
        """Initialize MongoDB connection"""
        # Get connection string from environment or use default
        if connection_string is None:
            connection_string = os.environ.get('MONGODB_URI', 'mongodb://localhost:27017/')
        
        # Get database name from environment or use default
        if db_name is None:
            db_name = os.environ.get('MONGODB_DB_NAME', 'studysync')
        
        self.connection_string = connection_string
        self.db_name = db_name
        self.client = None
        self.db = None
        
        try:
            # Set a shorter timeout for initial connection
            self.client = MongoClient(connection_string, serverSelectionTimeoutMS=2000)
            # Test connection
            self.client.admin.command('ping')
            self.db = self.client[db_name]
            self.init_database()
            print("✓ MongoDB connected successfully!")
        except Exception as e:
            print(f"\n❌ Error connecting to MongoDB: {e}")
            print("\n" + "="*60)
            print("MongoDB is not running or not accessible!")
            print("="*60)
            print("\nTo start MongoDB:")
            print("  macOS:  brew services start mongodb-community")
            print("  Linux:  sudo systemctl start mongodb")
            print("  Or run: mongod (in a separate terminal)")
            print("\nTo verify MongoDB is running:")
            print("  mongosh --eval \"db.adminCommand('ping')\"")
            print("="*60 + "\n")
            # Don't raise - allow app to start but operations will fail gracefully
            # This allows the app to show a helpful error page instead of crashing
    
    def init_database(self):
        """Initialize MongoDB collections and indexes"""
        if self.db is None:
            return
        
        try:
            # Create indexes for better query performance
            # Users collection
            self.db.users.create_index("username", unique=True)
            self.db.users.create_index("email", unique=True)
            
            # Fixed commitments collection
            self.db.fixed_commitments.create_index([("user_id", 1), ("day_of_week", 1)])
            
            # User preferences collection
            self.db.user_preferences.create_index("user_id", unique=True)
            
            # Tasks collection
            self.db.tasks.create_index([("user_id", 1), ("due_date_calculated", 1)])
            
            # Task progress collection
            self.db.task_progress.create_index([("user_id", 1), ("task_id", 1), ("date", 1)], unique=True)
        except Exception as e:
            print(f"Warning: Could not create indexes: {e}")
    
    def _check_connection(self):
        """Check if MongoDB connection is available"""
        if self.client is None or self.db is None:
            raise ConnectionError("MongoDB is not connected. Please start MongoDB server.")
        try:
            self.client.admin.command('ping')
        except Exception:
            raise ConnectionError("MongoDB connection lost. Please check if MongoDB is running.")
    
    def _to_object_id(self, id_value):
        """Convert string or int ID to ObjectId"""
        if id_value is None:
            return None
        if isinstance(id_value, ObjectId):
            return id_value
        if isinstance(id_value, str):
            try:
                return ObjectId(id_value)
            except InvalidId:
                return None
        # If it's an int (from old SQLite data), convert to string then ObjectId
        try:
            return ObjectId(str(id_value))
        except:
            return None
    
    def _object_id_to_str(self, obj):
        """Convert ObjectId to string in a document"""
        if isinstance(obj, dict):
            result = {}
            for key, value in obj.items():
                if key == '_id' and isinstance(value, ObjectId):
                    result['id'] = str(value)
                elif isinstance(value, ObjectId):
                    result[key] = str(value)
                elif isinstance(value, dict):
                    result[key] = self._object_id_to_str(value)
                elif isinstance(value, list):
                    result[key] = [self._object_id_to_str(item) if isinstance(item, (dict, ObjectId)) else item for item in value]
                else:
                    result[key] = value
            return result
        return obj
    
    # User methods
    def create_user(self, username, email, password):
        """Create a new user"""
        self._check_connection()
        try:
            password_hash = generate_password_hash(password)
            
            user_doc = {
                'username': username,
                'email': email,
                'password_hash': password_hash,
                'created_at': datetime.now()
            }
            
            result = self.db.users.insert_one(user_doc)
            user_id = str(result.inserted_id)
            
            # Create default preferences for new user
            preferences_doc = {
                'user_id': user_id,
                'max_study_hours': 8,
                'buffer_minutes': 15,
                'preferred_start_time': '05:00',
                'preferred_end_time': '23:00',
                'energy_pattern': 'standard',
                'created_at': datetime.now(),
                'updated_at': datetime.now()
            }
            self.db.user_preferences.insert_one(preferences_doc)
            
            return {'success': True, 'user_id': user_id}
        except DuplicateKeyError as e:
            return {'success': False, 'error': 'Username or email already exists'}
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def verify_user(self, username, password):
        """Verify user credentials"""
        self._check_connection()
        try:
            user = self.db.users.find_one({'username': username})
            
            if user and check_password_hash(user['password_hash'], password):
                return {
                    'success': True,
                    'user': {
                        'id': str(user['_id']),
                        'username': user['username'],
                        'email': user['email']
                    }
                }
            return {'success': False, 'error': 'Invalid username or password'}
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def get_user_by_id(self, user_id):
        """Get user by ID"""
        self._check_connection()
        try:
            obj_id = self._to_object_id(user_id)
            if not obj_id:
                return None
            
            user = self.db.users.find_one({'_id': obj_id})
            
            if user:
                return {
                    'id': str(user['_id']),
                    'username': user['username'],
                    'email': user['email']
                }
            return None
        except Exception as e:
            return None
    
    # Fixed commitments methods
    def add_fixed_commitment(self, user_id, title, type, start_time, end_time, day_of_week=None):
        """Add a fixed commitment for a user"""
        self._check_connection()
        try:
            commitment_doc = {
                'user_id': str(user_id),  # Store as string for consistency
                'title': title,
                'type': type,
                'start_time': start_time,
                'end_time': end_time,
                'day_of_week': day_of_week,
                'created_at': datetime.now()
            }
            
            result = self.db.fixed_commitments.insert_one(commitment_doc)
            return {'success': True, 'commitment_id': str(result.inserted_id)}
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def get_fixed_commitments(self, user_id, day_of_week=None):
        """Get fixed commitments for a user"""
        self._check_connection()
        try:
            query = {'user_id': str(user_id)}
            if day_of_week:
                query['$or'] = [
                    {'day_of_week': day_of_week},
                    {'day_of_week': None}
                ]
            
            commitments = self.db.fixed_commitments.find(query).sort('start_time', 1)
            
            result = []
            for commitment in commitments:
                doc = self._object_id_to_str(commitment)
                result.append({
                    'id': doc.get('id', str(commitment['_id'])),
                    'title': commitment['title'],
                    'type': commitment['type'],
                    'start_time': commitment['start_time'],
                    'end_time': commitment['end_time'],
                    'day_of_week': commitment.get('day_of_week')
                })
            
            return result
        except Exception as e:
            return []
    
    def delete_fixed_commitment(self, user_id, commitment_id):
        """Delete a fixed commitment"""
        self._check_connection()
        try:
            obj_id = self._to_object_id(commitment_id)
            if not obj_id:
                return {'success': False, 'error': 'Invalid commitment ID'}
            
            result = self.db.fixed_commitments.delete_one({
                '_id': obj_id,
                'user_id': str(user_id)
            })
            
            deleted = result.deleted_count > 0
            return {'success': deleted, 'error': None if deleted else 'Commitment not found'}
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    # User preferences methods
    def get_user_preferences(self, user_id):
        """Get user preferences"""
        # Don't check connection here - return defaults if not connected
        if self.db is None:
            return {
                'max_study_hours': 8,
                'buffer_minutes': 15,
                'preferred_start_time': '05:00',
                'preferred_end_time': '23:00',
                'energy_pattern': 'standard'
            }
        try:
            prefs = self.db.user_preferences.find_one({'user_id': str(user_id)})
            
            if prefs:
                return {
                    'max_study_hours': prefs.get('max_study_hours', 8),
                    'buffer_minutes': prefs.get('buffer_minutes', 15),
                    'preferred_start_time': prefs.get('preferred_start_time', '05:00'),
                    'preferred_end_time': prefs.get('preferred_end_time', '23:00'),
                    'energy_pattern': prefs.get('energy_pattern', 'standard')
                }
            
            # Return defaults if not found
            return {
                'max_study_hours': 8,
                'buffer_minutes': 15,
                'preferred_start_time': '05:00',
                'preferred_end_time': '23:00',
                'energy_pattern': 'standard'
            }
        except Exception as e:
            # Return defaults on error
            return {
                'max_study_hours': 8,
                'buffer_minutes': 15,
                'preferred_start_time': '05:00',
                'preferred_end_time': '23:00',
                'energy_pattern': 'standard'
            }
    
    # Tasks methods
    def _calculate_due_date(self, due_date_str):
        """Calculate actual due date from due_date string"""
        from datetime import timedelta
        
        due_date_map = {
            'Today/Tomorrow': 1,
            '2-3 days': 3,
            '4-7 days': 7,
            '1-2 weeks': 14,
            '2+ weeks': 21
        }
        
        days = due_date_map.get(due_date_str, 7)
        due_date = datetime.now().date() + timedelta(days=days)
        return due_date.isoformat()
    
    def add_task(self, user_id, title, task_type, subject, complexity, estimated_hours, 
                 due_date, confidence='medium', size_metric=None, team_size=None):
        """Add a task for a user"""
        self._check_connection()
        try:
            # Calculate actual due date from due_date string
            due_date_calculated = self._calculate_due_date(due_date)
            
            task_doc = {
                'user_id': str(user_id),
                'title': title,
                'task_type': task_type,
                'subject': subject,
                'complexity': complexity,
                'estimated_hours': estimated_hours,
                'due_date': due_date,
                'due_date_calculated': due_date_calculated,
                'confidence': confidence,
                'size_metric': size_metric,
                'team_size': team_size,
                'created_at': datetime.now()
            }
            
            result = self.db.tasks.insert_one(task_doc)
            return {'success': True, 'task_id': str(result.inserted_id)}
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def get_user_tasks(self, user_id, include_expired=False):
        """Get all active tasks for a user"""
        self._check_connection()
        try:
            query = {'user_id': str(user_id)}
            
            if not include_expired:
                today = datetime.now().date().isoformat()
                query['due_date_calculated'] = {'$gte': today}
            
            tasks = self.db.tasks.find(query).sort([
                ('due_date_calculated', 1),
                ('created_at', 1)
            ])
            
            result = []
            for task in tasks:
                doc = self._object_id_to_str(task)
                result.append({
                    'id': doc.get('id', str(task['_id'])),
                    'title': task['title'],
                    'task_type': task['task_type'],
                    'subject': task['subject'],
                    'complexity': task['complexity'],
                    'estimated_hours': task['estimated_hours'],
                    'due_date': task['due_date'],
                    'due_date_calculated': task.get('due_date_calculated'),
                    'confidence': task.get('confidence', 'medium'),
                    'size_metric': task.get('size_metric'),
                    'team_size': task.get('team_size')
                })
            
            return result
        except Exception as e:
            return []
    
    def delete_task(self, user_id, task_id):
        """Delete a task"""
        self._check_connection()
        try:
            obj_id = self._to_object_id(task_id)
            if not obj_id:
                return {'success': False, 'error': 'Invalid task ID'}
            
            result = self.db.tasks.delete_one({
                '_id': obj_id,
                'user_id': str(user_id)
            })
            
            deleted = result.deleted_count > 0
            
            # Also delete related progress records
            if deleted:
                self.db.task_progress.delete_many({'task_id': str(task_id)})
            
            return {'success': deleted, 'error': None if deleted else 'Task not found'}
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def cleanup_expired_tasks(self, user_id=None):
        """Remove tasks that have passed their due date"""
        if self.db is None:
            return {'success': True, 'deleted_count': 0}
        try:
            today = datetime.now().date().isoformat()
            query = {'due_date_calculated': {'$lt': today}}
            
            if user_id:
                query['user_id'] = str(user_id)
            
            result = self.db.tasks.delete_many(query)
            deleted_count = result.deleted_count
            
            return {'success': True, 'deleted_count': deleted_count}
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    # Task progress methods
    def record_task_progress(self, user_id, task_id, date, hours_completed, notes=None, checked=False):
        """Record progress on a task for a specific date"""
        self._check_connection()
        try:
            progress_doc = {
                'user_id': str(user_id),
                'task_id': str(task_id),
                'date': date,
                'hours_completed': hours_completed,
                'notes': notes,
                'checked': checked,  # Mark if task was checked/completed for this day
                'updated_at': datetime.now()
            }
            
            # Use upsert to update if exists, insert if not
            result = self.db.task_progress.update_one(
                {
                    'user_id': str(user_id),
                    'task_id': str(task_id),
                    'date': date
                },
                {
                    '$set': progress_doc,
                    '$setOnInsert': {'created_at': datetime.now()}
                },
                upsert=True
            )
            
            return {'success': True, 'progress_id': str(result.upserted_id) if result.upserted_id else 'updated'}
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def get_task_progress(self, user_id, task_id=None, date=None):
        """Get progress for a task or all tasks"""
        self._check_connection()
        try:
            query = {'user_id': str(user_id)}
            
            if task_id and date:
                query['task_id'] = str(task_id)
                query['date'] = date
                result = self.db.task_progress.find_one(query)
                if result:
                    doc = self._object_id_to_str(result)
                    return {
                        'id': doc.get('id', str(result['_id'])),
                        'task_id': result['task_id'],
                        'date': result['date'],
                        'hours_completed': result['hours_completed'],
                        'notes': result.get('notes'),
                        'checked': result.get('checked', False)
                    }
                return None
            elif task_id:
                query['task_id'] = str(task_id)
                results = self.db.task_progress.find(query).sort('date', -1)
            else:
                results = self.db.task_progress.find(query).sort([('date', -1), ('task_id', 1)])
            
            progress_list = []
            for result in results:
                doc = self._object_id_to_str(result)
                progress_list.append({
                    'id': doc.get('id', str(result['_id'])),
                    'task_id': result['task_id'],
                    'date': result['date'],
                    'hours_completed': result['hours_completed'],
                    'notes': result.get('notes'),
                    'checked': result.get('checked', False)
                })
            
            return progress_list
        except Exception as e:
            return []
    
    def get_remaining_hours_for_task(self, user_id, task_id):
        """Calculate remaining hours for a task based on progress"""
        self._check_connection()
        try:
            # Get task's estimated hours
            obj_id = self._to_object_id(task_id)
            if not obj_id:
                return 0.0
            
            task = self.db.tasks.find_one({
                '_id': obj_id,
                'user_id': str(user_id)
            })
            
            if not task:
                return 0.0
            
            estimated_hours = task['estimated_hours']
            
            # Get total hours completed
            progress_records = self.db.task_progress.find({
                'user_id': str(user_id),
                'task_id': str(task_id)
            })
            
            total_completed = sum(record['hours_completed'] for record in progress_records)
            remaining = max(0.0, estimated_hours - total_completed)
            
            return remaining
        except Exception as e:
            return 0.0
    
    def get_tasks_with_progress(self, user_id, include_expired=False):
        """Get tasks with their remaining hours calculated"""
        tasks = self.get_user_tasks(user_id, include_expired)
        
        for task in tasks:
            task['remaining_hours'] = self.get_remaining_hours_for_task(user_id, task['id'])
            task['completed_hours'] = task['estimated_hours'] - task['remaining_hours']
            task['progress_percentage'] = (task['completed_hours'] / task['estimated_hours'] * 100) if task['estimated_hours'] > 0 else 0
        
        return tasks
    
    def mark_task_checked(self, user_id, task_id, date, hours_completed=None, checked=True):
        """Mark a task as checked/completed for a specific date, optionally with hours_completed"""
        self._check_connection()
        try:
            update_data = {
                'checked': checked,
                'updated_at': datetime.now()
            }
            
            # If hours_completed is provided, set it
            if hours_completed is not None:
                update_data['hours_completed'] = hours_completed
            
            # If unchecking, also set hours_completed to 0
            if not checked:
                update_data['hours_completed'] = 0
            
            result = self.db.task_progress.update_one(
                {
                    'user_id': str(user_id),
                    'task_id': str(task_id),
                    'date': date
                },
                {
                    '$set': update_data,
                    '$setOnInsert': {'created_at': datetime.now()}
                },
                upsert=True
            )
            return {'success': result.modified_count > 0 or result.matched_count > 0 or result.upserted_id is not None}
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def get_incomplete_tasks_for_date(self, user_id, date):
        """Get tasks that were scheduled for a date but not checked/completed"""
        self._check_connection()
        try:
            # Get all progress records for this date
            progress_records = self.db.task_progress.find({
                'user_id': str(user_id),
                'date': date,
                '$or': [
                    {'checked': {'$exists': False}},
                    {'checked': False}
                ]
            })
            
            incomplete_tasks = []
            for record in progress_records:
                # Get task details
                obj_id = self._to_object_id(record['task_id'])
                if obj_id:
                    task = self.db.tasks.find_one({
                        '_id': obj_id,
                        'user_id': str(user_id)
                    })
                    if task:
                        # Check if task still has remaining hours
                        remaining = self.get_remaining_hours_for_task(user_id, record['task_id'])
                        if remaining > 0.1:
                            incomplete_tasks.append({
                                'task_id': record['task_id'],
                                'task_title': task.get('title', task.get('task_type', 'Task')),
                                'date': date,
                                'scheduled_hours': record.get('hours_completed', 0),
                                'remaining_hours': remaining
                            })
            
            return incomplete_tasks
        except Exception as e:
            return []
    
    def get_missed_tasks(self, user_id, before_date=None):
        """Get tasks that were scheduled but not checked for dates before the given date"""
        self._check_connection()
        try:
            if before_date is None:
                before_date = datetime.now().date().isoformat()
            
            # Get all progress records before the given date that are not checked
            progress_records = self.db.task_progress.find({
                'user_id': str(user_id),
                'date': {'$lt': before_date},
                '$or': [
                    {'checked': {'$exists': False}},
                    {'checked': False}
                ]
            }).sort('date', 1)
            
            missed_tasks = []
            seen_tasks = set()
            
            for record in progress_records:
                task_key = (record['task_id'], record['date'])
                if task_key in seen_tasks:
                    continue
                seen_tasks.add(task_key)
                
                # Get task details
                obj_id = self._to_object_id(record['task_id'])
                if obj_id:
                    task = self.db.tasks.find_one({
                        '_id': obj_id,
                        'user_id': str(user_id)
                    })
                    if task:
                        # Check if task still has remaining hours
                        remaining = self.get_remaining_hours_for_task(user_id, record['task_id'])
                        if remaining > 0.1:
                            missed_tasks.append({
                                'task_id': record['task_id'],
                                'task_title': task.get('title', task.get('task_type', 'Task')),
                                'missed_date': record['date'],
                                'scheduled_hours': record.get('hours_completed', 0),
                                'remaining_hours': remaining,
                                'due_date': task.get('due_date_calculated')
                            })
            
            return missed_tasks
        except Exception as e:
            return []
    
    def update_user_preferences(self, user_id, **preferences):
        """Update user preferences"""
        self._check_connection()
        try:
            allowed_fields = ['max_study_hours', 'buffer_minutes', 'preferred_start_time', 
                           'preferred_end_time', 'energy_pattern']
            
            update_doc = {}
            for field in allowed_fields:
                if field in preferences:
                    update_doc[field] = preferences[field]
            
            if not update_doc:
                return {'success': False, 'error': 'No valid fields to update'}
            
            update_doc['updated_at'] = datetime.now()
            
            result = self.db.user_preferences.update_one(
                {'user_id': str(user_id)},
                {'$set': update_doc},
                upsert=True  # Create if doesn't exist
            )
            
            return {'success': True}
        except Exception as e:
            return {'success': False, 'error': str(e)}


# Global database instance
db = Database()
