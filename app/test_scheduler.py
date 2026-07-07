"""
Test script to demonstrate the schedule generation system
Run this to see how the scheduler works with ML-predicted task durations
"""

from scheduler import generate_schedule
from predict import get_prediction

def test_schedule_generation():
    """Test the schedule generation with example tasks"""
    
    print("=" * 60)
    print("Testing Schedule Generation System")
    print("=" * 60)
    print()
    
    # Example 1: Tasks with ML predictions
    print("Step 1: Getting ML predictions for tasks...")
    print("-" * 60)
    
    task_inputs = [
        {
            'title': 'NLP Assignment',
            'task_type': 'Programming',
            'subject': 'Machine Learning',
            'complexity': 'Advanced',
            'size_metric': '5-6 questions',
            'team_size': 'Individual',
            'due_date': 'Today/Tomorrow'
        },
        {
            'title': 'Research Reading',
            'task_type': 'Research',
            'subject': 'Data Science',
            'complexity': 'Intermediate',
            'size_metric': 'Medium (5-8 pages)',
            'team_size': 'Individual',
            'due_date': '4-7 days'
        },
        {
            'title': 'Lab Report',
            'task_type': 'Lab Work',
            'subject': 'Computer Science',
            'complexity': 'Intermediate',
            'size_metric': '3-4 questions',
            'team_size': 'Pair (2 people)',
            'due_date': '2-3 days'
        }
    ]
    
    tasks_with_predictions = []
    for task_input in task_inputs:
        prediction = get_prediction({
            'task_type': task_input['task_type'],
            'subject': task_input['subject'],
            'complexity': task_input['complexity'],
            'size_metric': task_input['size_metric'],
            'team_size': task_input['team_size'],
            'due_date': task_input['due_date']
        })
        
        if prediction.get('success'):
            task = {
                'title': task_input['title'],
                'task_type': task_input['task_type'],
                'subject': task_input['subject'],
                'complexity': task_input['complexity'],
                'estimated_hours': prediction['estimated_hours'],
                'due_date': task_input['due_date']
            }
            tasks_with_predictions.append(task)
            print(f"✓ {task['title']}: {prediction['estimated_hours']} hours (confidence: {prediction.get('confidence', 'medium')})")
        else:
            print(f"✗ {task_input['title']}: Prediction failed - {prediction.get('error')}")
    
    print()
    print("Step 2: Setting up fixed commitments...")
    print("-" * 60)
    
    fixed_commitments = [
        {'type': 'class', 'title': 'CS 101 Lecture', 'start': '10:00', 'end': '11:30'},
        {'type': 'class', 'title': 'ML Lab', 'start': '14:00', 'end': '16:00'},
        {'type': 'gym', 'title': 'Gym Session', 'start': '18:00', 'end': '19:00'},
    ]
    
    for commitment in fixed_commitments:
        print(f"✓ {commitment['title']}: {commitment['start']} - {commitment['end']}")
    
    print()
    print("Step 3: Generating optimized schedule...")
    print("-" * 60)
    print()
    
    # Generate schedule
    result = generate_schedule(
        tasks=tasks_with_predictions,
        fixed_commitments=fixed_commitments,
        date='today',
        user_preferences={'max_study_hours': 8, 'buffer_minutes': 15}
    )
    
    if result.get('success'):
        print("✅ Schedule Generated Successfully!")
        print()
        print(result['formatted_schedule'])
        print()
        print("-" * 60)
        print(f"Total Study Hours: {result['total_study_hours']} / {result['max_study_hours']}")
        print(f"Tasks Scheduled: {result['tasks_scheduled']} / {result['tasks_total']}")
        print("-" * 60)
        
        # Show detailed schedule
        print()
        print("Detailed Schedule (JSON):")
        print("-" * 60)
        import json
        schedule_json = {
            'date': result['date'],
            'total_study_hours': result['total_study_hours'],
            'schedule': result['schedule']
        }
        print(json.dumps(schedule_json, indent=2))
    else:
        print(f"❌ Schedule generation failed: {result.get('error')}")

if __name__ == '__main__':
    try:
        test_schedule_generation()
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()

