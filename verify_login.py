from werkzeug.security import check_password_hash
import sqlite3
import os

# Use exact same path logic as app.py
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "tasks.db")

def verify_user(username, password):
    print(f"Checking DB at: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.row_factory = sqlite3.Row
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        
        if not user:
            print(f"❌ User '{username}' NOT FOUND in database!")
            # Print all users to see what's there
            all_users = conn.execute('SELECT username FROM users').fetchall()
            print(f"Available users: {[u['username'] for u in all_users]}")
        else:
            print(f"✅ User '{username}' FOUND.")
            stored_hash = user['password_hash']
            print(f"Stored Hash: {stored_hash[:20]}...")
            
            if check_password_hash(stored_hash, password):
                print(f"✅ Password '{password}' MATCHES!")
            else:
                print(f"❌ Password '{password}' DOES NOT MATCH!")
                
    except Exception as e:
        print(f"Error: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    verify_user("test1", "1234")
