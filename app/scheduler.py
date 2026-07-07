from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
import json

def format_12hour_time(dt: datetime) -> str:
    """Format datetime to 12-hour format (e.g., '7:00 AM', '2:30 PM')"""
    time_str = dt.strftime("%I:%M %p")
    # Remove leading zero from hour (e.g., "07:00 AM" -> "7:00 AM")
    # But keep format compatible with strptime
    if time_str.startswith('0') and time_str[1] != ':':
        time_str = time_str[1:]
    return time_str

def parse_12hour_time(time_str: str) -> datetime:
    """Parse 12-hour format time string to datetime for sorting"""
    try:
        # Handle 12-hour format with AM/PM
        if 'AM' in time_str.upper() or 'PM' in time_str.upper():
            # Normalize format: ensure hour has leading zero if single digit
            # e.g., "7:00 AM" -> "07:00 AM"
            parts = time_str.split(':')
            if len(parts) == 2:
                hour_part = parts[0].strip()
                minute_and_period = parts[1].strip()
                # If hour is single digit (1-9), add leading zero
                if hour_part.isdigit() and len(hour_part) == 1:
                    normalized_time = f"0{hour_part}:{minute_and_period}"
                    return datetime.strptime(normalized_time, "%I:%M %p")
                # Already has leading zero or is 10, 11, 12
                return datetime.strptime(time_str, "%I:%M %p")
            return datetime.strptime(time_str, "%I:%M %p")
        # Fallback to 24-hour format
        return datetime.strptime(time_str, "%H:%M")
    except Exception as e:
        # Default to midnight if parsing fails
        try:
            return datetime.strptime("12:00 AM", "%I:%M %p")
        except:
            return datetime(1900, 1, 1, 0, 0)

class ScheduleGenerator:
    """
    Advanced schedule generator with constraint satisfaction:
    - Hard constraints: Never overlap with fixed commitments
    - Soft constraints: Energy matching, buffers, max study hours
    """
    
    def __init__(self):
        self.fixed_commitments = []
        self.buffer_minutes = 15  # 15-minute buffer between tasks
        self.max_daily_study_hours = 8  # Maximum study hours per day (6-8 range)
        self.min_daily_study_hours = 6  # Minimum preferred study hours
    
    def set_fixed_schedule(self, fixed_schedule: List[Dict]):
        """Set user's fixed schedule (classes, meals, sleep, gym, etc.)"""
        self.fixed_commitments = fixed_schedule if fixed_schedule else []
    
    def _get_energy_level(self, hour: int) -> str:
        """
        Determine energy level based on time of day
        High: 7-11 AM, 5-7 PM
        Medium: 11 AM-2 PM, 7-9 PM
        Low: 2-5 PM, 9 PM+
        """
        if 7 <= hour < 11 or 17 <= hour < 19:
            return 'high'
        elif 11 <= hour < 14 or 19 <= hour < 21:
            return 'medium'
        else:
            return 'low'
    
    def _get_task_difficulty(self, task: Dict) -> str:
        """
        Determine task difficulty based on complexity
        """
        complexity = task.get('complexity', 'Intermediate')
        complexity_map = {
            'Beginner': 'low',
            'Intermediate': 'medium',
            'Advanced': 'high',
            'Expert': 'high'
        }
        return complexity_map.get(complexity, 'medium')
    
    def _calculate_priority_score(self, due_date: str) -> Tuple[int, str]:
        """
        Calculate priority score based on due date
        Returns: (score, urgency_label)
        Higher score = more urgent
        """
        urgency_map = {
            'Today/Tomorrow': (100, 'Urgent'),
            '2-3 days': (75, 'High'),
            '4-7 days': (50, 'Medium'),
            '1-2 weeks': (25, 'Low'),
            '2+ weeks': (10, 'Very Low')
        }
        return urgency_map.get(due_date, (50, 'Medium'))
    
    def _prepare_fixed_blocks(self, date: Optional[str] = None) -> List[Dict]:
        """Convert fixed commitments to time blocks"""
        fixed_blocks = []
        
        # Use only user's fixed commitments (no defaults to avoid duplicates)
        all_commitments = self.fixed_commitments
        
        for commitment in all_commitments:
            start_time = datetime.strptime(commitment['start'], "%H:%M")
            end_time = datetime.strptime(commitment['end'], "%H:%M")
            
            # Handle sleep/commitments that span midnight (e.g., 11 PM - 5 AM)
            if end_time < start_time:
                # Split into two blocks
                # First block: from start_time to end of day (23:59)
                fixed_blocks.append({
                    'type': 'fixed',
                    'title': commitment['title'],
                    'start': start_time,
                    'end': datetime.strptime("23:59", "%H:%M"),
                    'duration': (datetime.strptime("23:59", "%H:%M") - start_time).total_seconds() / 3600
                })
                # Second block: from 00:00 to end_time (next day)
                # Only add if end_time is after midnight (not at day_start)
                if end_time > datetime.strptime("00:00", "%H:%M"):
                    fixed_blocks.append({
                        'type': 'fixed',
                        'title': commitment['title'],
                        'start': datetime.strptime("00:00", "%H:%M"),
                        'end': end_time,
                        'duration': (end_time - datetime.strptime("00:00", "%H:%M")).total_seconds() / 3600
                    })
            else:
                fixed_blocks.append({
                    'type': 'fixed',
                    'title': commitment['title'],
                    'start': start_time,
                    'end': end_time,
                    'duration': (end_time - start_time).total_seconds() / 3600
                })
        
        return fixed_blocks
    
    def _find_available_slots(self, fixed_blocks: List[Dict], day_start: datetime, day_end: datetime) -> List[Dict]:
        """
        Find available time slots around fixed commitments
        This function identifies FREE time slots (excluding all fixed commitments)
        Tasks will ONLY be allocated to these free slots
        
        Day boundaries are set by user preferences:
        - Day starts at user's preferred_start_time (when sleep ends)
        - Day ends at user's preferred_end_time (when sleep starts)
        
        Returns slots with energy level information
        """
        # Filter and normalize blocks to be within day boundaries
        normalized_blocks = []
        for block in fixed_blocks:
            block_start = block['start']
            block_end = block['end']
            
            # Only consider blocks that overlap with day boundaries
            if block_end <= day_start or block_start >= day_end:
                continue
            
            # Clip block to day boundaries
            clipped_start = max(block_start, day_start)
            clipped_end = min(block_end, day_end)
            
            if clipped_start < clipped_end:
                normalized_blocks.append({
                    'start': clipped_start,
                    'end': clipped_end
                })
        
        # Sort blocks by start time
        normalized_blocks.sort(key=lambda x: x['start'])
        
        free_slots = []
        current_time = day_start
        
        # Debug: Print day boundaries and blocks
        # print(f"DEBUG: day_start={day_start.strftime('%H:%M')}, day_end={day_end.strftime('%H:%M')}")
        # print(f"DEBUG: normalized_blocks={[(b['start'].strftime('%H:%M'), b['end'].strftime('%H:%M')) for b in normalized_blocks]}")
        
        for block in normalized_blocks:
            # If there's a gap before this block, create a free slot
            if current_time < block['start']:
                duration = (block['start'] - current_time).total_seconds() / 3600
                if duration >= 0.5:  # Only include slots >= 30 minutes
                    hour = current_time.hour
                    free_slots.append({
                        'start': current_time,
                        'end': block['start'],
                        'duration': duration,
                        'energy_level': self._get_energy_level(hour)
                    })
            # Move current_time to after this block
            current_time = max(current_time, block['end'])
        
        # Add remaining time after last commitment (up to day_end)
        if current_time < day_end:
            duration = (day_end - current_time).total_seconds() / 3600
            if duration >= 0.5:
                hour = current_time.hour
                free_slots.append({
                    'start': current_time,
                    'end': day_end,
                    'duration': duration,
                    'energy_level': self._get_energy_level(hour)
                })
        
        # Debug: Print free slots
        # print(f"DEBUG: free_slots={[(s['start'].strftime('%H:%M'), s['end'].strftime('%H:%M'), f'{s[\"duration\"]:.2f}h') for s in free_slots]}")
        
        return free_slots
    
    def _sort_tasks_by_priority(self, tasks: List[Dict]) -> List[Dict]:
        """
        Sort tasks by urgency/priority
        Priority order: 24h (Today/Tomorrow) > 2-3 days > 4-7 days > 8+ days
        """
        def get_priority_key(task):
            due_date = task.get('due_date', '4-7 days')
            priority_score, _ = self._calculate_priority_score(due_date)
            # Also consider task duration (shorter tasks first if same priority)
            return (-priority_score, task.get('estimated_hours', 0))
        
        return sorted(tasks, key=get_priority_key)
    
    def _find_best_slot(self, task: Dict, available_slots: List[Dict], allocated_study_hours: float, allow_partial: bool = True) -> Optional[Tuple[Dict, float]]:
        """
        Find the best slot for a task considering:
        - Prefer larger slots first (to minimize splitting)
        - Energy level matching (hard tasks → high-energy slots)
        - Duration fitting
        - Remaining study hours capacity
        
        Args:
            allow_partial: If True, allow using slots that are smaller than task duration (partial allocation)
        """
        task_duration = task['estimated_hours']
        task_difficulty = self._get_task_difficulty(task)
        
        # Sort slots by start time first (earliest), then by duration (largest)
        # This ensures we use slots from the beginning of the day
        sorted_slots = sorted(available_slots, key=lambda x: (x['start'], -x['duration']))
        
        best_slot = None
        best_score = -1
        min_usable_duration = 0.5  # Minimum 30 minutes to be usable
        
        for slot in sorted_slots:
            # Calculate how much of the task can fit in this slot
            available_in_slot = slot['duration'] - (self.buffer_minutes / 60)
            
            # Skip slots that are too small
            if available_in_slot < min_usable_duration:
                continue
            
            # Calculate how much we can allocate (limited by task duration, slot capacity, and max daily hours)
            max_allocatable = min(
                task_duration,
                available_in_slot,
                self.max_daily_study_hours - allocated_study_hours
            )
            
            # Skip if we can't allocate at least the minimum
            if max_allocatable < min_usable_duration:
                continue
            
            # If not allowing partial, require slot to fit full task
            if not allow_partial:
                required_time = task_duration + (self.buffer_minutes / 60)
                if slot['duration'] < required_time:
                    continue
            
            # Calculate match score
            score = 0
            
            # PRIORITY: Prefer larger slots (to minimize splitting)
            # Larger slots get higher base score
            if slot['duration'] >= 3.0:  # 3+ hours
                score += 20
            elif slot['duration'] >= 2.0:  # 2-3 hours
                score += 15
            elif slot['duration'] >= 1.0:  # 1-2 hours
                score += 10
            else:  # < 1 hour
                score += 5
            
            # Energy level matching (soft constraint)
            if task_difficulty == 'high' and slot['energy_level'] == 'high':
                score += 10
            elif task_difficulty == 'high' and slot['energy_level'] == 'medium':
                score += 5
            elif task_difficulty == 'medium' and slot['energy_level'] in ['high', 'medium']:
                score += 5
            elif task_difficulty == 'low' and slot['energy_level'] == 'low':
                score += 3
            
            # Prefer slots that can fit more of the task
            if max_allocatable >= task_duration * 0.9:  # Can fit 90%+ of task
                score += 10
            elif max_allocatable >= task_duration * 0.5:  # Can fit 50%+ of task
                score += 5
            
            # Prefer earlier slots for urgent tasks
            if task.get('due_date') == 'Today/Tomorrow':
                hour = slot['start'].hour
                if 7 <= hour < 11:  # Morning high-energy slot
                    score += 5
            
            if score > best_score:
                best_score = score
                best_slot = slot
        
        if best_slot:
            # Calculate how much we can allocate
            available_in_slot = best_slot['duration'] - (self.buffer_minutes / 60)
            allocatable_duration = min(
                task_duration,
                available_in_slot,
                self.max_daily_study_hours - allocated_study_hours
            )
            return (best_slot, allocatable_duration)
        return None
    
    def _allocate_tasks(self, tasks: List[Dict], available_slots: List[Dict]) -> Tuple[List[Dict], float]:
        """
        Allocate tasks to available slots using constraint satisfaction
        Strategy: Allocate portions of multiple tasks per day to ensure variety
        Returns: (schedule_items, total_study_hours)
        """
        schedule_items = []
        allocated_study_hours = 0.0
        
        # Sort tasks by priority
        prioritized_tasks = self._sort_tasks_by_priority(tasks)
        
        # Create a copy of slots for manipulation
        remaining_slots = [slot.copy() for slot in available_slots]
        
        # Track how much of each task has been allocated today
        task_allocations = {i: {'allocated': 0.0, 'remaining': task['estimated_hours']} 
                          for i, task in enumerate(prioritized_tasks)}
        
        # Round-robin allocation: allocate portions of each task to ensure multiple tasks per day
        max_iterations = 100  # Safety limit
        iteration = 0
        any_progress = True
        
        while any_progress and allocated_study_hours < self.max_daily_study_hours and iteration < max_iterations:
            any_progress = False
            iteration += 1
            
            # Try to allocate a portion of each task in priority order
            for task_idx, task in enumerate(prioritized_tasks):
                if allocated_study_hours >= self.max_daily_study_hours:
                    break
                
                allocation_info = task_allocations[task_idx]
                remaining_task_duration = allocation_info['remaining']
                
                # Skip if task is complete
                if remaining_task_duration <= 0.1:
                    continue
                
                # Limit allocation per task per iteration to ensure multiple tasks get scheduled
                # Allocate at most 3-4 hours of a single task at a time, or whatever remains
                max_allocation_per_iteration = min(4.0, remaining_task_duration, 
                                                   self.max_daily_study_hours - allocated_study_hours)
                
                if max_allocation_per_iteration < 0.5:
                    continue
                
                # Filter out slots that are too small (< 30 minutes)
                usable_slots = [s for s in remaining_slots if s['duration'] >= 0.5]
                
                if not usable_slots:
                    # No more usable slots, move to next task
                    continue
                
                # Sort usable slots by start time (earliest first) to use slots from beginning of day
                usable_slots = sorted(usable_slots, key=lambda x: (x['start'], -x['duration']))
                
                # Try to find best slot for a portion of this task (limited to max_allocation_per_iteration)
                temp_task = {**task, 'estimated_hours': max_allocation_per_iteration}
                result = self._find_best_slot(temp_task, usable_slots, allocated_study_hours, allow_partial=True)
                
                if result:
                    best_slot, allocated_duration = result
                    # Limit to max_allocation_per_iteration to ensure multiple tasks
                    allocated_duration = min(allocated_duration, max_allocation_per_iteration)
                    start_time = best_slot['start']
                    end_time = start_time + timedelta(hours=allocated_duration)
                    
                    # Calculate priority/urgency label
                    _, urgency_label = self._calculate_priority_score(task.get('due_date', '4-7 days'))
                    task_difficulty = self._get_task_difficulty(task)
                    
                    # Add task part title if split
                    task_title = task.get('title', task.get('task_type', 'Task'))
                    original_duration = task['estimated_hours']
                    if original_duration > allocation_info['remaining'] + 0.1:  # Task is being split
                        task_part = int(allocation_info['allocated'] / 3.0) + 1  # Approximate part number
                        task_title = f"{task_title} (Part {task_part})"
                    
                    schedule_item = {
                        'type': 'task',
                        'title': task_title,
                        'subject': task.get('subject', 'General'),
                        'start': format_12hour_time(start_time),
                        'end': format_12hour_time(end_time),
                        'duration': allocated_duration,
                        'priority': urgency_label,
                        'energy_level': best_slot['energy_level'],
                        'difficulty': task_difficulty,
                        'due_date': task.get('due_date', 'N/A')
                    }
                    # Include task_id if available for progress tracking
                    if 'id' in task:
                        schedule_item['task_id'] = task['id']
                    schedule_items.append(schedule_item)
                    
                    # Update slot (account for buffer)
                    best_slot['start'] = end_time + timedelta(minutes=self.buffer_minutes)
                    best_slot['duration'] = (best_slot['end'] - best_slot['start']).total_seconds() / 3600
                    
                    allocated_study_hours += allocated_duration
                    allocation_info['allocated'] += allocated_duration
                    allocation_info['remaining'] -= allocated_duration
                    any_progress = True
                else:
                    # Can't allocate in best slot, try other slots with smaller portions
                    sorted_slots = sorted(usable_slots, key=lambda x: (x['start'], -x['duration']))
                    
                    for slot in sorted_slots:
                        if allocation_info['remaining'] <= 0.1:
                            break
                        
                        if allocated_study_hours >= self.max_daily_study_hours:
                            break
                        
                        # Calculate available capacity (limited by max_allocation_per_iteration)
                        available_capacity = min(
                            max_allocation_per_iteration,
                            self.max_daily_study_hours - allocated_study_hours,
                            slot['duration'] - (self.buffer_minutes / 60),
                            allocation_info['remaining']
                        )
                        
                        if available_capacity >= 0.5:
                            allocatable = available_capacity
                            start_time = slot['start']
                            end_time = start_time + timedelta(hours=allocatable)
                            
                            _, urgency_label = self._calculate_priority_score(task.get('due_date', '4-7 days'))
                            task_difficulty = self._get_task_difficulty(task)
                            
                            task_title = task.get('title', task.get('task_type', 'Task'))
                            original_duration = task['estimated_hours']
                            if original_duration > allocation_info['remaining'] + 0.1:
                                task_part = int(allocation_info['allocated'] / 3.0) + 1
                                task_title = f"{task_title} (Part {task_part})"
                            
                            schedule_item = {
                                'type': 'task',
                                'title': task_title,
                                'subject': task.get('subject', 'General'),
                                'start': format_12hour_time(start_time),
                                'end': format_12hour_time(end_time),
                                'duration': allocatable,
                                'priority': urgency_label,
                                'energy_level': slot['energy_level'],
                                'difficulty': task_difficulty,
                                'due_date': task.get('due_date', 'N/A')
                            }
                            # Include task_id if available for progress tracking
                            if 'id' in task:
                                schedule_item['task_id'] = task['id']
                            schedule_items.append(schedule_item)
                            
                            slot['start'] = end_time + timedelta(minutes=self.buffer_minutes)
                            slot['duration'] = (slot['end'] - slot['start']).total_seconds() / 3600
                            
                            allocated_study_hours += allocatable
                            allocation_info['allocated'] += allocatable
                            allocation_info['remaining'] -= allocatable
                            any_progress = True
                            
                            # Break after allocating a portion to allow other tasks to be scheduled
                            break
        
        return schedule_items, allocated_study_hours
    
    def generate_daily_schedule(self, tasks_with_times: List[Dict], date: str = "today", user_preferences: Optional[Dict] = None) -> Dict:
        """
        Generate optimized daily schedule
        
        Args:
            tasks_with_times: List of tasks with ML-predicted durations
            date: Date string (for future use with multi-day scheduling)
            user_preferences: Optional dict with user preferences (energy patterns, break preferences)
        
        Returns:
            Dict with success status, schedule, and metadata
        """
        try:
            # Apply user preferences if provided
            if user_preferences:
                if 'max_study_hours' in user_preferences:
                    self.max_daily_study_hours = user_preferences['max_study_hours']
                if 'buffer_minutes' in user_preferences:
                    self.buffer_minutes = user_preferences['buffer_minutes']
            
            # Define day boundaries using user preferences (when sleep ends/starts)
            # Default to 5 AM - 11 PM if not specified
            start_time_str = user_preferences.get('preferred_start_time', '05:00') if user_preferences else '05:00'
            end_time_str = user_preferences.get('preferred_end_time', '23:00') if user_preferences else '23:00'
            
            # Normalize time format (handle both "5:00" and "05:00" formats)
            if ':' in start_time_str:
                parts = start_time_str.split(':')
                if len(parts[0]) == 1:
                    start_time_str = f"0{start_time_str}"
            if ':' in end_time_str:
                parts = end_time_str.split(':')
                if len(parts[0]) == 1:
                    end_time_str = f"0{end_time_str}"
            
            day_start = datetime.strptime(start_time_str, "%H:%M")
            day_end = datetime.strptime(end_time_str, "%H:%M")
            
            # Prepare fixed blocks
            fixed_blocks = self._prepare_fixed_blocks(date)
            
            # Find available time slots
            available_slots = self._find_available_slots(fixed_blocks, day_start, day_end)
            
            # Debug output to help diagnose issues
            print(f"\n[SCHEDULER] Day boundaries: {day_start.strftime('%H:%M')} - {day_end.strftime('%H:%M')}")
            print(f"[SCHEDULER] Fixed blocks count: {len(fixed_blocks)}")
            if fixed_blocks:
                print(f"[SCHEDULER] First fixed block: {fixed_blocks[0].get('title', 'N/A')} {fixed_blocks[0]['start'].strftime('%H:%M')}-{fixed_blocks[0]['end'].strftime('%H:%M')}")
            print(f"[SCHEDULER] Available slots count: {len(available_slots)}")
            if available_slots:
                print(f"[SCHEDULER] First available slot: {available_slots[0]['start'].strftime('%H:%M')}-{available_slots[0]['end'].strftime('%H:%M')} ({available_slots[0]['duration']:.2f}h)")
            print(f"[SCHEDULER] Tasks to allocate: {len(tasks_with_times)}\n")
            
            if not available_slots:
                return {
                    'success': False,
                    'error': 'No available time slots found. Too many fixed commitments.'
                }
            
            # Allocate tasks to slots
            schedule_items, total_study_hours = self._allocate_tasks(tasks_with_times, available_slots)
            
            # Add fixed commitments to schedule (deduplicate by title and time)
            seen_fixed = set()
            for block in fixed_blocks:
                # Only add if it's within day boundaries
                if day_start <= block['start'] < day_end or day_start <= block['end'] < day_end:
                    # Create unique key to avoid duplicates
                    block_key = (block['title'], format_12hour_time(block['start']), format_12hour_time(block['end']))
                    if block_key not in seen_fixed:
                        seen_fixed.add(block_key)
                        schedule_items.append({
                            'type': 'fixed',
                            'title': block['title'],
                            'start': format_12hour_time(block['start']),
                            'end': format_12hour_time(block['end']),
                            'duration': block['duration']
                        })
            
            # Sort schedule by start time (convert 12-hour to datetime for sorting)
            schedule_items.sort(key=lambda x: parse_12hour_time(x['start']))
            
            # Format schedule for output
            formatted_schedule = self._format_schedule(schedule_items, date)
            
            return {
                'success': True,
                'date': date,
                'schedule': schedule_items,
                'formatted_schedule': formatted_schedule,
                'total_study_hours': round(total_study_hours, 1),
                'max_study_hours': self.max_daily_study_hours,
                'tasks_scheduled': len([item for item in schedule_items if item['type'] == 'task']),
                'tasks_total': len(tasks_with_times)
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': f'Schedule generation failed: {str(e)}'
            }
    
    def _format_schedule(self, schedule_items: List[Dict], date: str) -> str:
        """
        Format schedule as text output (like the example in requirements)
        """
        if not schedule_items:
            return "No schedule items to display."
        
        # Get day name
        try:
            if date.lower() == "today":
                day_name = datetime.now().strftime("%A").upper()
            else:
                # Try to parse date
                parsed_date = datetime.strptime(date, "%Y-%m-%d")
                day_name = parsed_date.strftime("%A").upper()
        except:
            day_name = "DAY"
        
        lines = [f"{day_name} SCHEDULE", ""]
        
        for item in schedule_items:
            if item['type'] == 'task':
                start = item['start']
                end = item['end']
                duration = item['duration']
                title = item['title']
                energy = item.get('energy_level', 'Medium').title()
                priority = item.get('priority', 'Medium')
                
                # Format duration
                if duration >= 1:
                    duration_str = f"{int(duration)}h" if duration == int(duration) else f"{duration:.1f}h"
                else:
                    duration_str = f"{int(duration * 60)}m"
                
                # Priority indicator
                priority_indicator = "| Urgent" if priority == "Urgent" else f"| {priority} Priority"
                
                lines.append(f"{start}-{end}: {title} ({duration_str}) [{energy} Energy {priority_indicator}]")
            
            elif item['type'] == 'fixed':
                start = item['start']
                end = item['end']
                title = item['title']
                lines.append(f"{start}-{end}: {title}")
            
            elif item['type'] == 'break':
                start = item['start']
                end = item['end']
                lines.append(f"{start}-{end}: {item.get('title', 'Break')}")
        
        return "\n".join(lines)
    
    def _parse_due_date_to_days(self, due_date: str) -> int:
        """Convert due_date string to number of days from today"""
        due_date_map = {
            'Today/Tomorrow': 1,
            '2-3 days': 3,
            '4-7 days': 7,
            '1-2 weeks': 14,
            '2+ weeks': 21
        }
        return due_date_map.get(due_date, 7)  # Default to 7 days
    
    def generate_multi_day_schedule(self, tasks_with_times: List[Dict], start_date: str = "today",
                                   user_preferences: Optional[Dict] = None) -> Dict:
        """
        Generate optimized multi-day schedule from start_date until latest deadline
        
        Args:
            tasks_with_times: List of tasks with ML-predicted durations and due_date
            start_date: Start date string (default: "today")
            user_preferences: Optional dict with user preferences
        
        Returns:
            Dict with multi-day schedule information
        """
        try:
            # Apply user preferences
            if user_preferences:
                if 'max_study_hours' in user_preferences:
                    self.max_daily_study_hours = user_preferences['max_study_hours']
                if 'buffer_minutes' in user_preferences:
                    self.buffer_minutes = user_preferences['buffer_minutes']
            
            # Get day boundaries from user preferences (when sleep ends/starts)
            # Default to 5 AM - 11 PM if not specified
            start_time_str = user_preferences.get('preferred_start_time', '05:00') if user_preferences else '05:00'
            end_time_str = user_preferences.get('preferred_end_time', '23:00') if user_preferences else '23:00'
            
            # Normalize time format (handle both "5:00" and "05:00" formats)
            if ':' in start_time_str:
                parts = start_time_str.split(':')
                if len(parts[0]) == 1:
                    start_time_str = f"0{start_time_str}"
            if ':' in end_time_str:
                parts = end_time_str.split(':')
                if len(parts[0]) == 1:
                    end_time_str = f"0{end_time_str}"
            
            # Parse start date
            if start_date == "today":
                current_date = datetime.now().date()
            else:
                try:
                    current_date = datetime.strptime(start_date, '%Y-%m-%d').date()
                except:
                    current_date = datetime.now().date()
            
            # Find latest deadline
            max_days = 0
            for task in tasks_with_times:
                days = self._parse_due_date_to_days(task.get('due_date', '4-7 days'))
                max_days = max(max_days, days)
            
            if max_days == 0:
                max_days = 7  # Default to 7 days
            
            # Sort tasks by priority (most urgent first)
            prioritized_tasks = self._sort_tasks_by_priority(tasks_with_times)
            
            # Distribute tasks across days
            all_schedules = {}
            remaining_tasks = []
            
            # Create task copies with remaining hours
            for task in prioritized_tasks:
                remaining_tasks.append({
                    **task,
                    'remaining_hours': task['estimated_hours']
                })
            
            for day_offset in range(max_days + 1):
                date = current_date + timedelta(days=day_offset)
                date_str = date.strftime('%Y-%m-%d')
                day_name = date.strftime('%A')
                
                # Get fixed commitments for this day
                day_commitments = []
                for commitment in self.fixed_commitments:
                    commitment_day = commitment.get('day_of_week')
                    if commitment_day is None or commitment_day == day_name:
                        day_commitments.append({
                            'type': commitment.get('type', 'other'),
                            'title': commitment.get('title', ''),
                            'start': commitment.get('start', ''),
                            'end': commitment.get('end', '')
                        })
                
                # Prepare fixed blocks for this day
                # Use user's preferred start/end times (when sleep ends/starts)
                day_start = datetime.strptime(start_time_str, "%H:%M")
                day_end = datetime.strptime(end_time_str, "%H:%M")
                
                fixed_blocks = []
                for commitment in day_commitments:
                    try:
                        start_time = datetime.strptime(commitment['start'], "%H:%M")
                        end_time = datetime.strptime(commitment['end'], "%H:%M")
                        
                        # Handle sleep/commitments that span midnight (e.g., 11 PM - 5 AM)
                        if end_time < start_time:
                            # Split into two blocks: before midnight and after midnight
                            # First block: from start_time to 11:59 PM
                            fixed_blocks.append({
                                'type': 'fixed',
                                'title': commitment['title'],
                                'start': start_time,
                                'end': datetime.strptime("23:59", "%H:%M"),
                                'duration': (datetime.strptime("23:59", "%H:%M") - start_time).total_seconds() / 3600
                            })
                            # Second block: from 00:00 to end_time (next day)
                            # For current day, only add if end_time is before day_start (5 AM)
                            if end_time < day_start:
                                fixed_blocks.append({
                                    'type': 'fixed',
                                    'title': commitment['title'],
                                    'start': datetime.strptime("00:00", "%H:%M"),
                                    'end': end_time,
                                    'duration': (end_time - datetime.strptime("00:00", "%H:%M")).total_seconds() / 3600
                                })
                        else:
                            fixed_blocks.append({
                                'type': 'fixed',
                                'title': commitment['title'],
                                'start': start_time,
                                'end': end_time,
                                'duration': (end_time - start_time).total_seconds() / 3600
                            })
                    except:
                        continue
                
                # Find available slots for this day
                available_slots = self._find_available_slots(fixed_blocks, day_start, day_end)
                
                if not available_slots:
                    all_schedules[date_str] = {
                        'date': date_str,
                        'day_name': day_name,
                        'schedule': [],
                        'total_study_hours': 0,
                        'tasks_scheduled': 0
                    }
                    continue
                
                # Allocate tasks for this day using round-robin to maximize slot utilization
                day_tasks = []
                day_allocated_hours = 0.0
                
                # Create a copy of available slots that we'll update as we allocate
                remaining_slots = [slot.copy() for slot in available_slots]
                
                # Track task parts for labeling (use task ID or title+subject as key)
                task_parts = {}
                
                # Continue allocating until no more allocations are possible
                max_iterations = 200  # Safety limit
                iteration = 0
                any_progress = True
                
                # Continue while we have progress OR we have usable slots and haven't reached max hours
                while (any_progress or (len([s for s in remaining_slots if s['duration'] >= 0.5]) > 0 and 
                                       day_allocated_hours < self.max_daily_study_hours)) and iteration < max_iterations:
                    any_progress = False
                    iteration += 1
                    
                    # Filter out slots that are too small (< 0.5 hours) at the start of iteration
                    usable_slots = [s for s in remaining_slots if s['duration'] >= 0.5]
                    if not usable_slots:
                        break  # No usable slots left, exit
                    
                    # Try each task in priority order
                    for task in remaining_tasks[:]:  # Copy list to iterate safely
                        if task['remaining_hours'] <= 0.1:
                            remaining_tasks.remove(task)
                            continue
                        
                        if day_allocated_hours >= self.max_daily_study_hours:
                            break
                        
                        # Re-filter slots in case they were updated
                        usable_slots = [s for s in remaining_slots if s['duration'] >= 0.5]
                        if not usable_slots:
                            break
                        
                        # Check if task is due soon (within next 2 days)
                        days_until_due = self._parse_due_date_to_days(task.get('due_date', '4-7 days'))
                        is_urgent = days_until_due <= (day_offset + 2)
                        
                        # Sort slots by start time (earliest first) to fill from beginning of day
                        usable_slots = sorted(usable_slots, key=lambda x: (x['start'], -x['duration']))
                        
                        # Try to find a slot for this task (allow partial allocations)
                        temp_task = {**task, 'estimated_hours': task['remaining_hours']}
                        result = self._find_best_slot(temp_task, usable_slots, day_allocated_hours, allow_partial=True)
                        
                        if result:
                            best_slot, allocated_duration = result
                            
                            # Ensure we allocate at least 0.5 hours (30 minutes minimum)
                            if allocated_duration >= 0.5:
                                start_time = best_slot['start']
                                end_time = start_time + timedelta(hours=allocated_duration)
                                
                                _, urgency_label = self._calculate_priority_score(task.get('due_date', '4-7 days'))
                                task_difficulty = self._get_task_difficulty(task)
                                
                                # Add task part title if split across multiple slots
                                task_title = task.get('title', task.get('task_type', 'Task'))
                                # Use task ID or title+subject as key for part tracking
                                task_key = task.get('id', f"{task_title}_{task.get('subject', 'General')}")
                                if task_key not in task_parts:
                                    task_parts[task_key] = 1
                                else:
                                    task_parts[task_key] += 1
                                
                                part_num = task_parts[task_key]
                                if part_num > 1:
                                    task_title = f"{task_title} (Part {part_num})"
                                
                                day_task = {
                                    'type': 'task',
                                    'title': task_title,
                                    'subject': task.get('subject', 'General'),
                                    'start': format_12hour_time(start_time),
                                    'end': format_12hour_time(end_time),
                                    'duration': allocated_duration,
                                    'priority': urgency_label,
                                    'energy_level': best_slot['energy_level'],
                                    'difficulty': task_difficulty,
                                    'due_date': task.get('due_date', 'N/A')
                                }
                                # Include task_id if available for progress tracking
                                if 'id' in task:
                                    day_task['task_id'] = task['id']
                                day_tasks.append(day_task)
                                
                                # Update slot (account for buffer)
                                best_slot['start'] = end_time + timedelta(minutes=self.buffer_minutes)
                                best_slot['duration'] = (best_slot['end'] - best_slot['start']).total_seconds() / 3600
                                
                                day_allocated_hours += allocated_duration
                                task['remaining_hours'] -= allocated_duration
                                any_progress = True
                                
                                # Remove task if fully allocated
                                if task['remaining_hours'] <= 0.1:
                                    remaining_tasks.remove(task)
                                
                                # Break after one allocation to allow other tasks to be scheduled
                                # This ensures we don't fill all slots with one task
                                break
                        else:
                            # If best slot approach didn't work, try direct slot allocation as fallback
                            # This helps fill slots that might be skipped by the scoring system
                            for slot in usable_slots:
                                if day_allocated_hours >= self.max_daily_study_hours:
                                    break
                                
                                available_in_slot = slot['duration'] - (self.buffer_minutes / 60)
                                if available_in_slot < 0.5:
                                    continue
                                
                                max_allocatable = min(
                                    task['remaining_hours'],
                                    available_in_slot,
                                    self.max_daily_study_hours - day_allocated_hours
                                )
                                
                                if max_allocatable >= 0.5:
                                    start_time = slot['start']
                                    end_time = start_time + timedelta(hours=max_allocatable)
                                    
                                    _, urgency_label = self._calculate_priority_score(task.get('due_date', '4-7 days'))
                                    task_difficulty = self._get_task_difficulty(task)
                                    
                                    task_title = task.get('title', task.get('task_type', 'Task'))
                                    task_key = task.get('id', f"{task_title}_{task.get('subject', 'General')}")
                                    if task_key not in task_parts:
                                        task_parts[task_key] = 1
                                    else:
                                        task_parts[task_key] += 1
                                    
                                    part_num = task_parts[task_key]
                                    if part_num > 1:
                                        task_title = f"{task_title} (Part {part_num})"
                                    
                                    day_task = {
                                        'type': 'task',
                                        'title': task_title,
                                        'subject': task.get('subject', 'General'),
                                        'start': format_12hour_time(start_time),
                                        'end': format_12hour_time(end_time),
                                        'duration': max_allocatable,
                                        'priority': urgency_label,
                                        'energy_level': slot['energy_level'],
                                        'difficulty': task_difficulty,
                                        'due_date': task.get('due_date', 'N/A')
                                    }
                                    if 'id' in task:
                                        day_task['task_id'] = task['id']
                                    day_tasks.append(day_task)
                                    
                                    slot['start'] = end_time + timedelta(minutes=self.buffer_minutes)
                                    slot['duration'] = (slot['end'] - slot['start']).total_seconds() / 3600
                                    
                                    day_allocated_hours += max_allocatable
                                    task['remaining_hours'] -= max_allocatable
                                    any_progress = True
                                    
                                    if task['remaining_hours'] <= 0.1:
                                        remaining_tasks.remove(task)
                                    
                                    break
                
                # Add fixed commitments to schedule (deduplicate by title and time)
                schedule_items = day_tasks.copy()
                seen_fixed = set()
                for block in fixed_blocks:
                    if day_start <= block['start'] < day_end or day_start <= block['end'] < day_end:
                        # Create unique key to avoid duplicates
                        block_key = (block['title'], format_12hour_time(block['start']), format_12hour_time(block['end']))
                        if block_key not in seen_fixed:
                            seen_fixed.add(block_key)
                            schedule_items.append({
                                'type': 'fixed',
                                'title': block['title'],
                                'start': format_12hour_time(block['start']),
                                'end': format_12hour_time(block['end']),
                                'duration': block['duration']
                            })
                
                # Sort by start time (convert 12-hour to datetime for sorting)
                schedule_items.sort(key=lambda x: parse_12hour_time(x['start']))
                
                all_schedules[date_str] = {
                    'date': date_str,
                    'day_name': day_name,
                    'schedule': schedule_items,
                    'total_study_hours': round(day_allocated_hours, 1),
                    'tasks_scheduled': len(day_tasks)
                }
            
            # Format multi-day schedule
            formatted_schedule = self._format_multi_day_schedule(all_schedules)
            
            total_tasks = len(tasks_with_times)
            scheduled_tasks = sum(day['tasks_scheduled'] for day in all_schedules.values())
            total_hours = sum(day['total_study_hours'] for day in all_schedules.values())
            
            return {
                'success': True,
                'start_date': start_date,
                'end_date': (current_date + timedelta(days=max_days)).strftime('%Y-%m-%d'),
                'total_days': max_days + 1,
                'schedules': all_schedules,
                'formatted_schedule': formatted_schedule,
                'total_study_hours': round(total_hours, 1),
                'tasks_scheduled': scheduled_tasks,
                'tasks_total': total_tasks,
                'max_study_hours': self.max_daily_study_hours
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': f'Multi-day schedule generation failed: {str(e)}'
            }
    
    def _format_multi_day_schedule(self, schedules: Dict) -> str:
        """Format multi-day schedule as text"""
        lines = []
        
        for date_str in sorted(schedules.keys()):
            day_schedule = schedules[date_str]
            day_name = day_schedule['day_name']
            date_obj = datetime.strptime(date_str, '%Y-%m-%d')
            formatted_date = date_obj.strftime('%B %d, %Y')
            
            lines.append(f"\n{day_name.upper()} - {formatted_date}")
            lines.append(f"Total Study Hours: {day_schedule['total_study_hours']}h")
            lines.append("")
            
            if not day_schedule['schedule']:
                lines.append("  (No tasks scheduled)")
            else:
                for item in day_schedule['schedule']:
                    if item['type'] == 'task':
                        start = item['start']
                        end = item['end']
                        duration = item['duration']
                        title = item['title']
                        energy = item.get('energy_level', 'Medium').title()
                        priority = item.get('priority', 'Medium')
                        
                        if duration >= 1:
                            duration_str = f"{int(duration)}h" if duration == int(duration) else f"{duration:.1f}h"
                        else:
                            duration_str = f"{int(duration * 60)}m"
                        
                        priority_indicator = "| Urgent" if priority == "Urgent" else f"| {priority} Priority"
                        
                        lines.append(f"  {start}-{end}: {title} ({duration_str}) [{energy} Energy {priority_indicator}]")
                    elif item['type'] == 'fixed':
                        lines.append(f"  {item['start']}-{item['end']}: {item['title']}")
        
        return "\n".join(lines)


# Global scheduler instance
scheduler = ScheduleGenerator()

def generate_schedule(tasks: List[Dict], fixed_commitments: Optional[List[Dict]] = None, 
                     date: str = "today", user_preferences: Optional[Dict] = None) -> Dict:
    """
    Generate schedule for given tasks
    
    Args:
        tasks: List of tasks with ML-predicted durations. Each task should have:
            - title or task_type
            - subject
            - estimated_hours (from ML prediction)
            - complexity (Beginner/Intermediate/Advanced/Expert)
            - due_date (Today/Tomorrow, 2-3 days, 4-7 days, 1-2 weeks, 2+ weeks)
        fixed_commitments: Optional list of fixed time blocks (classes, labs, etc.)
        date: Date string (default: "today")
        user_preferences: Optional dict with preferences
    
    Returns:
        Dict with schedule information
    """
    if fixed_commitments:
        scheduler.set_fixed_schedule(fixed_commitments)
    
    return scheduler.generate_daily_schedule(tasks, date, user_preferences)

def generate_multi_day_schedule(tasks: List[Dict], fixed_commitments: Optional[List[Dict]] = None,
                                start_date: str = "today", user_preferences: Optional[Dict] = None) -> Dict:
    """
    Generate multi-day schedule from today until the latest task deadline
    
    Args:
        tasks: List of tasks with ML-predicted durations and due_date
        fixed_commitments: Optional list of fixed time blocks
        start_date: Start date (default: "today")
        user_preferences: Optional dict with preferences
    
    Returns:
        Dict with multi-day schedule information
    """
    if fixed_commitments:
        scheduler.set_fixed_schedule(fixed_commitments)
    
    return scheduler.generate_multi_day_schedule(tasks, start_date, user_preferences)
