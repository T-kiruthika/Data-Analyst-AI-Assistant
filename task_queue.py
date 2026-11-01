# ============================================================
# FILE: .\task_queue.py
# ============================================================
import sqlite3
import os
import json
from datetime import datetime

class TaskQueue:
    def __init__(self, db_path="task_queue.db"):
        self.db_path = db_path
        self._initialize_db()

    def _get_connection(self):
        """Establish a connection to the SQLite database."""
        return sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)

    def _initialize_db(self):
        """Create the queue table if it does not exist."""
        query = """
        CREATE TABLE IF NOT EXISTS task_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT UNIQUE NOT NULL,
            status TEXT NOT NULL,
            pending_tasks TEXT,
            completed_tasks TEXT,
            retry_count INTEGER DEFAULT 0,
            last_updated TIMESTAMP
        )
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute(query)
            conn.commit()

    def add_file_to_queue(self, filename, pending_tasks):
        """
        Registers a new file into the queue.
        pending_tasks should be a list of strings (e.g., ['Casting', 'Formatting']).
        """
        query = """
        INSERT INTO task_queue (filename, status, pending_tasks, completed_tasks, last_updated)
        VALUES (?, 'PENDING', ?, '[]', ?)
        ON CONFLICT(filename) DO NOTHING;
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (
                filename,
                json.dumps(pending_tasks),
                datetime.now().isoformat()
            ))
            conn.commit()

    def get_next_pending_file(self):
        """
        Fetches the next file that needs processing.
        Prioritizes files that are PENDING or RATE_LIMITED.
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # 1. Find a pending job
            cursor.execute("""
                SELECT filename, pending_tasks, completed_tasks, retry_count
                FROM task_queue
                WHERE status IN ('PENDING', 'RATE_LIMITED')
                ORDER BY last_updated ASC
                LIMIT 1
            """)
            row = cursor.fetchone()

            # 2. Lock it instantly in the same transaction
            if row:
                filename = row[0]
                cursor.execute("""
                    UPDATE task_queue
                    SET status = 'BACKGROUND_PROCESSING', last_updated = ?
                    WHERE filename = ?
                """, (datetime.now().isoformat(), filename))
                conn.commit()

                return {
                    "filename": filename,
                    "pending_tasks": json.loads(row[1]) if row[1] else [],
                    "completed_tasks": json.loads(row[2]) if row[2] else [],
                    "retry_count": row[3]
                }
        return None

    def get_next_hitl_file(self):
        """
        Atomically fetches and locks the next HITL_APPROVED file.
        This prevents multiple background threads from processing the same file.
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT filename, pending_tasks
                FROM task_queue
                WHERE status = 'HITL_APPROVED'
                LIMIT 1
            """)
            row = cursor.fetchone()

            if row:
                filename = row[0]
                cursor.execute("""
                    UPDATE task_queue
                    SET status = 'BACKGROUND_PROCESSING', last_updated = ?
                    WHERE filename = ?
                """, (datetime.now().isoformat(), filename))
                conn.commit()
                return filename, row[1]
        return None

    def update_file_status(self, filename, new_status, pending_tasks=None, completed_tasks=None, increment_retry=False):
        """Updates the state of a file in the queue."""
        updates = ["status = ?", "last_updated = ?"]
        params = [new_status, datetime.now().isoformat()]

        if pending_tasks is not None:
            updates.append("pending_tasks = ?")
            params.append(json.dumps(pending_tasks))

        if completed_tasks is not None:
            updates.append("completed_tasks = ?")
            params.append(json.dumps(completed_tasks))

        if increment_retry:
            updates.append("retry_count = retry_count + 1")

        params.append(filename)

        query = f"""
        UPDATE task_queue
        SET {', '.join(updates)}
        WHERE filename = ?
        """

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, tuple(params))
            conn.commit()

    def view_entire_queue(self):
        """Returns the current state of the entire board for debugging."""
        query = "SELECT filename, status, pending_tasks FROM task_queue"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            rows = cursor.fetchall()

        return [{"filename": r[0], "status": r[1], "pending_tasks": json.loads(r[2])} for r in rows]

# --- Quick Test Execution ---
if __name__ == "__main__":
    # Initialize the queue
    queue = TaskQueue()

    # Add a messy file to the queue
    queue.add_file_to_queue("messy_customers_table_1.csv", ["Structural_Cleanup", "Type_Casting"])

    # Check what is next
    next_job = queue.get_next_pending_file()
    print(f"Next job to process: {next_job}")

    # Simulate a rate limit hit by updating the status
    queue.update_file_status("messy_customers_table_1.csv", "RATE_LIMITED", increment_retry=True)

    # View the whole board
    print("Current Queue State:", queue.view_entire_queue())
