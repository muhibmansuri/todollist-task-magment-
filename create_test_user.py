from werkzeug.security import generate_password_hash
import sqlite3
import os

DB_PATH = "tasks.db"

def create_user(username, password):
    conn = sqlite3.connect(DB_PATH)
    try:
        # Check if user exists
        cursor = conn.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = cursor.fetchone()
        
        if user:
            print(f"User '{username}' already exists.")
        else:
            # Create user
            hashed_pw = generate_password_hash(password)
            conn.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', (username, hashed_pw))
            conn.commit()
            print(f"✅ User '{username}' created successfully via script!")
            
    except Exception as e:
        print(f"Error: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    create_user("test1", "1234")
