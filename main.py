import sqlite3
import datetime
import calendar
import os
import csv
import json
import matplotlib.pyplot as plt
from collections import Counter

# COLOR CODES
GREEN, RED, YELLOW, BLUE, CYAN, MAGENTA, RESET, BOLD = "\033[92m", "\033[91m", "\033[93m", "\033[94m", "\033[96m", "\033[95m", "\033[0m", "\033[1m"

# --- DATABASE SETUP ---
def init_db():
    conn = sqlite3.connect("tasks.db")
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT,
            priority TEXT,
            p_val INTEGER,
            done BOOLEAN DEFAULT 0,
            due_date TEXT,
            created_on TEXT,
            completed_on TEXT
        )
    ''')
    conn.commit()
    conn.close()

# --- DATA MIGRATION: JSON TO SQL ---
def migrate_json_to_sql():
    if os.path.exists("tasks.json"):
        print(f"{YELLOW}Found old JSON data. Migrating to Database...{RESET}")
        try:
            with open("tasks.json", "r") as f:
                old_tasks = json.load(f)
                
            conn = sqlite3.connect("tasks.db")
            cursor = conn.cursor()
            for t in old_tasks:
                # Purane data ko SQL format mein convert karna
                cursor.execute('''
                    INSERT INTO tasks (name, category, priority, p_val, done, created_on)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (t.get('task'), t.get('category', 'General'), t.get('priority', 'LOW'), 
                      t.get('p_val', 1), t.get('done', 0), t.get('created_on', str(datetime.date.today())))
                )
            conn.commit()
            conn.close()
            # Migration ke baad purani file rename kar do taaki baar-baar na ho
            os.rename("tasks.json", "tasks_backup.json")
            print(f"{GREEN}Success: All old tasks moved to Database!{RESET}")
        except Exception as e:
            print(f"{RED}Migration Error: {e}{RESET}")

# --- CORE DB FUNCTIONS ---
def db_query(query, params=(), fetch=False):
    conn = sqlite3.connect("tasks.db")
    cursor = conn.cursor()
    cursor.execute(query, params)
    result = cursor.fetchall() if fetch else None
    conn.commit()
    conn.close()
    return result

def add_task(name, category, priority, p_val, due):
    db_query("INSERT INTO tasks (name, category, priority, p_val, due_date, created_on) VALUES (?, ?, ?, ?, ?, ?)",
             (name, category, priority, p_val, due, str(datetime.date.today())))

def get_all_tasks(search_query=None):
    if search_query:
        # SQL LIKE operator: Jaha naam mein word match kare
        return db_query("SELECT * FROM tasks WHERE name LIKE ? ORDER BY p_val DESC", (f'%{search_query}%',), fetch=True)
    return db_query("SELECT * FROM tasks ORDER BY p_val DESC", fetch=True)

# Initialize
init_db()
migrate_json_to_sql()

while True:
    print(f"\n{BLUE}{BOLD}==========================================")
    print("      ENTERPRISE SQL ARCHITECT v13.0")
    print(f"=========================================={RESET}")
    print(f"{CYAN}1. ➕ New Task      2. 📋 View Board")
    print("3. 🔍 Search DB     4. ✅ Mark Done")
    print("5. 🤖 AI Advisor    6. 📊 Progress")
    print(f"7. 📥 Export CSV    8. 🗑️ Delete Task")
    print(f"0. ❌ Exit Program{RESET}")
    
    choice = input(f"\n{BOLD}Action Choice: {RESET}")

    if choice == '1':
        name = input("Task name: ")
        due = input("Due Date (DD-MM): ")
        p_ch = input("Priority: [1]High [2]Mid [3]Low: ")
        p_map = {"1": ("HIGH", 3), "2": ("MEDIUM", 2), "3": ("LOW", 1)}
        p_data = p_map.get(p_ch, ("LOW", 1))
        
        print("1.Work 2.Personal 3.Urgent")
        cat = {"1":"Work", "2":"Personal", "3":"Urgent"}.get(input("Category: "), "General")
        
        add_task(name, cat, p_data[0], p_data[1], due)
        print(f"{GREEN}✔ Saved!{RESET}")

    elif choice == '2':
        tasks = get_all_tasks()
        print(f"\n{BOLD}{BLUE}{'-'*80}\n{'ID':<4} {'Priority':<10} {'Task':<25} {'Category':<12} {'Status':<15}\n{'-'*80}{RESET}")
        for t in tasks:
            status = f"{GREEN}Done{RESET}" if t[5] else f"{RED}Pending{RESET}"
            p_color = RED if t[3] == 'HIGH' else (YELLOW if t[3] == 'MEDIUM' else GREEN)
            print(f"{t[0]:<4} {p_color}{t[3]:<10}{RESET} {t[1]:<25} {t[2]:<12} {status}")

    elif choice == '3':
        q = input("Enter search keyword: ")
        results = get_all_tasks(q)
        print(f"\n{MAGENTA}Search Results:{RESET}")
        for r in results:
            print(f"-> ID {r[0]}: {r[1]} [{r[3]}]")

    elif choice == '4':
        tids = input("Enter ID(s) (e.g. 1,2): ")
        for tid in tids.split(","):
            if tid.strip().isdigit():
                db_query("UPDATE tasks SET done = 1, completed_on = ? WHERE id = ?", (str(datetime.date.today()), int(tid)))
        print(f"{GREEN}Updated Database!{RESET}")

    elif choice == '5':
        # AI Advisor logic same as before but using get_all_tasks
        pending = [t for t in get_all_tasks() if not t[5]]
        if not pending: print("No work! Coffee time! ☕")
        else:
            best = pending[0] # High Priority humesha upar hogi
            print(f"\n{MAGENTA}🤖 Recommendation: {YELLOW}{best[1]}{RESET} (Priority: {best[3]})")
    elif choice == '6':
        # Progress Chart Logic
        results = get_all_tasks()
        if not results:
            print(f"{RED}No tasks to analyze!{RESET}")
        else:
            # SQL data format: index 5 is 'done' (1 or 0)
            completed = sum(1 for t in results if t[5])
            pending = len(results) - completed
            
            labels = ['Completed', 'Pending']
            sizes = [completed, pending]
            colors = ['#2ecc71', '#e74c3c']
            
            plt.figure(figsize=(6, 6))
            plt.pie(sizes, labels=labels, colors=colors, autopct='%1.1f%%', shadow=True, startangle=140)
            plt.title("Current Project Progress (SQL Data)")
            print(f"{GREEN}Displaying visual chart... Close it to return.{RESET}")
            plt.show()
    elif choice == '7':
        # CSV Export Logic
        all_data = get_all_tasks()
        fname = f"DB_Export_{datetime.date.today()}.csv"
        with open(fname, "w", newline="") as f:
            csv.writer(f).writerows(all_data)
        os.startfile(fname)
        print(f"{GREEN}Exported!{RESET}")

    elif choice == '8':
        tids = input("Enter ID(s) to delete: ")
        for tid in tids.split(","):
            if tid.strip().isdigit():
                db_query("DELETE FROM tasks WHERE id = ?", (int(tid),))
        print(f"{YELLOW}Deleted from DB!{RESET}")

    elif choice == '0':
        break