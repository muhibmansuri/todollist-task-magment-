import sqlite3
import json
import os
from datetime import date

DB_PATH = "tasks.db"
JSON_PATH = "tasks_backup.json"

def restore_data():
    if not os.path.exists(JSON_PATH):
        print(f"Error: {JSON_PATH} not found.")
        return

    try:
        with open(JSON_PATH, "r") as f:
            tasks = json.load(f)
    except Exception as e:
        print(f"Error reading JSON: {e}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Find admin user ID (or fallback to ID 1 if not found)
    admin = cursor.execute('SELECT id FROM users WHERE username = "admin"').fetchone()
    admin_id = admin[0] if admin else 1

    print(f"Importing {len(tasks)} tasks to user ID {admin_id} (admin)...")

    count = 0
    for t in tasks:
        name = t.get('task', 'Unnamed Task')
        category = t.get('category', 'Legacy')
        priority = t.get('priority', 'MEDIUM')
        done = 1 if t.get('done') else 0
        created_on = t.get('created_on') or t.get('created_at') or str(date.today())
        completed_on = t.get('completed_on')
        # status mapping
        status = 'done' if done else 'todo'
        
        # Priority mapping to p_val
        p_map = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
        p_val = p_map.get(priority.upper(), 2)

        try:
            cursor.execute('''
                INSERT INTO tasks (name, category, priority, p_val, done, status, created_on, completed_on, user_id, last_activity)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (name, category, priority, p_val, done, status, created_on, completed_on, admin_id, created_on))
            count += 1
        except Exception as e:
            print(f"Failed to insert task '{name}': {e}")

    conn.commit()
    conn.close()
    print(f"Success! {count} tasks restored to Database.")

if __name__ == "__main__":
    restore_data()
