import os
from datetime import datetime, date
from functools import wraps

import mysql.connector
from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_jwt_extended import JWTManager, create_access_token, get_jwt_identity, jwt_required
from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv()

app = Flask(__name__)
app.config["JWT_SECRET_KEY"] = os.getenv("JWT_SECRET_KEY", "change-this-secret-before-deployment")
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = 86400
JWTManager(app)

def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "multi_tenant_db"),
        port=int(os.getenv("DB_PORT", "3306"))
    )

def query_db(sql, values=(), fetchone=False, commit=False):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(sql, values)
        result = cursor.fetchone() if fetchone else cursor.fetchall()
        if commit:
            connection.commit()
            result = cursor.lastrowid
        return result
    finally:
        cursor.close()
        connection.close()

def body():
    return request.get_json(silent=True) or {}

def error(message, status=400):
    return jsonify({"error": message}), status

def current_user_id():
    return int(get_jwt_identity())

def membership(workspace_id):
    return query_db(
        "SELECT role FROM workspace_members WHERE workspace_id=%s AND user_id=%s",
        (workspace_id, current_user_id()),
        fetchone=True
    )

def require_member(workspace_id):
    member = membership(workspace_id)
    if not member:
        return None, error("Workspace not found or access denied", 403)
    return member["role"], None

def require_roles(*roles):
    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapped(*args, **kwargs):
            workspace_id = kwargs.get("workspace_id")
            if workspace_id is None:
                return error("Workspace ID is required", 400)
            role, response = require_member(workspace_id)
            if response:
                return response
            if role not in roles:
                return error("Insufficient permissions", 403)
            return fn(*args, **kwargs)
        return wrapped
    return decorator

@app.get("/")
def home():
    return jsonify({"message": "Project Management API is running"})

@app.post("/register")
def register():
    data = body()
    name, email, password = data.get("name"), data.get("email"), data.get("password")
    if not all([name, email, password]):
        return error("name, email and password are required")
    if len(password) < 8:
        return error("Password must be at least 8 characters")
    exists = query_db("SELECT id FROM users WHERE email=%s", (email,), fetchone=True)
    if exists:
        return error("Email already registered", 409)
    user_id = query_db(
        "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
        (name.strip(), email.strip().lower(), generate_password_hash(password)),
        commit=True
    )
    return jsonify({"message": "User registered successfully", "user_id": user_id}), 201

@app.post("/login")
def login():
    data = body()
    email, password = data.get("email"), data.get("password")
    if not email or not password:
        return error("email and password are required")
    user = query_db("SELECT id, name, email, password FROM users WHERE email=%s",
                    (email.strip().lower(),), fetchone=True)
    if not user or not check_password_hash(user["password"], password):
        return error("Invalid email or password", 401)
    token = create_access_token(identity=str(user["id"]))
    return jsonify({"message": "Login successful", "access_token": token,
                    "user": {"id": user["id"], "name": user["name"], "email": user["email"]}})

@app.get("/profile")
@jwt_required()
def profile():
    user = query_db("SELECT id, name, email, created_at FROM users WHERE id=%s",
                    (current_user_id(),), fetchone=True)
    return jsonify(user or {})

@app.post("/workspaces")
@jwt_required()
def create_workspace():
    data = body()
    name = data.get("name")
    if not name:
        return error("Workspace name is required")
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("INSERT INTO workspaces (name, owner_id) VALUES (%s, %s)",
                       (name.strip(), current_user_id()))
        workspace_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO workspace_members (workspace_id, user_id, role) VALUES (%s, %s, 'Admin')",
            (workspace_id, current_user_id())
        )
        connection.commit()
        return jsonify({"message": "Workspace created", "workspace_id": workspace_id}), 201
    finally:
        cursor.close()
        connection.close()

@app.get("/workspaces")
@jwt_required()
def list_workspaces():
    rows = query_db(
        """SELECT w.id, w.name, w.owner_id, wm.role
           FROM workspaces w JOIN workspace_members wm ON w.id=wm.workspace_id
           WHERE wm.user_id=%s ORDER BY w.id DESC""",
        (current_user_id(),)
    )
    return jsonify(rows)

@app.post("/workspaces/<int:workspace_id>/members")
@require_roles("Admin")
def add_member(workspace_id):
    data = body()
    email, role = data.get("email"), data.get("role", "Member")
    if not email:
        return error("Member email is required")
    if role not in ("Admin", "Manager", "Member"):
        return error("Role must be Admin, Manager or Member")
    user = query_db("SELECT id FROM users WHERE email=%s", (email.strip().lower(),), fetchone=True)
    if not user:
        return error("User not found. Ask them to register first", 404)
    exists = query_db(
        "SELECT id FROM workspace_members WHERE workspace_id=%s AND user_id=%s",
        (workspace_id, user["id"]), fetchone=True
    )
    if exists:
        return error("User is already a workspace member", 409)
    member_id = query_db(
        "INSERT INTO workspace_members (workspace_id, user_id, role) VALUES (%s, %s, %s)",
        (workspace_id, user["id"], role), commit=True
    )
    return jsonify({"message": "Member added", "member_id": member_id}), 201

@app.get("/workspaces/<int:workspace_id>/members")
@jwt_required()
def list_members(workspace_id):
    role, response = require_member(workspace_id)
    if response:
        return response
    rows = query_db(
        """SELECT u.id, u.name, u.email, wm.role
           FROM workspace_members wm JOIN users u ON u.id=wm.user_id
           WHERE wm.workspace_id=%s ORDER BY u.id""", (workspace_id,)
    )
    return jsonify(rows)

@app.patch("/workspaces/<int:workspace_id>/members/<int:user_id>")
@require_roles("Admin")
def update_member_role(workspace_id, user_id):
    data = body()
    role = data.get("role")
    if role not in ("Admin", "Manager", "Member"):
        return error("Role must be Admin, Manager or Member")
    result = query_db(
        "UPDATE workspace_members SET role=%s WHERE workspace_id=%s AND user_id=%s",
        (role, workspace_id, user_id), commit=True
    )
    return jsonify({"message": "Member role updated"})

@app.delete("/workspaces/<int:workspace_id>/members/<int:user_id>")
@require_roles("Admin")
def remove_member(workspace_id, user_id):
    if user_id == current_user_id():
        return error("Admin cannot remove their own membership")
    query_db("DELETE FROM workspace_members WHERE workspace_id=%s AND user_id=%s",
             (workspace_id, user_id), commit=True)
    return jsonify({"message": "Member removed"})

@app.post("/workspaces/<int:workspace_id>/projects")
@require_roles("Admin", "Manager")
def create_project(workspace_id):
    data = body()
    name = data.get("name")
    if not name:
        return error("Project name is required")
    project_id = query_db(
        "INSERT INTO projects (workspace_id, name, description, created_by) VALUES (%s, %s, %s, %s)",
        (workspace_id, name.strip(), data.get("description", ""), current_user_id()),
        commit=True
    )
    return jsonify({"message": "Project created", "project_id": project_id}), 201

@app.get("/workspaces/<int:workspace_id>/projects")
@jwt_required()
def list_projects(workspace_id):
    role, response = require_member(workspace_id)
    if response:
        return response
    search = request.args.get("search", "").strip()
    rows = query_db(
        """SELECT id, workspace_id, name, description, created_by, created_at
           FROM projects WHERE workspace_id=%s AND (name LIKE %s OR description LIKE %s)
           ORDER BY id DESC""",
        (workspace_id, f"%{search}%", f"%{search}%")
    )
    return jsonify(rows)

@app.patch("/projects/<int:project_id>")
@jwt_required()
def update_project(project_id):
    project = query_db("SELECT id, workspace_id FROM projects WHERE id=%s",
                       (project_id,), fetchone=True)
    if not project:
        return error("Project not found", 404)
    role, response = require_member(project["workspace_id"])
    if response:
        return response
    if role not in ("Admin", "Manager"):
        return error("Insufficient permissions", 403)
    data = body()
    name = data.get("name")
    description = data.get("description")
    if name is None and description is None:
        return error("Provide name or description")
    query_db("UPDATE projects SET name=COALESCE(%s, name), description=COALESCE(%s, description) WHERE id=%s",
             (name, description, project_id), commit=True)
    return jsonify({"message": "Project updated"})

@app.delete("/projects/<int:project_id>")
@jwt_required()
def delete_project(project_id):
    project = query_db("SELECT id, workspace_id FROM projects WHERE id=%s",
                       (project_id,), fetchone=True)
    if not project:
        return error("Project not found", 404)
    role, response = require_member(project["workspace_id"])
    if response:
        return response
    if role != "Admin":
        return error("Only Admin can delete a project", 403)
    query_db("DELETE FROM tasks WHERE project_id=%s", (project_id,), commit=True)
    query_db("DELETE FROM projects WHERE id=%s", (project_id,), commit=True)
    return jsonify({"message": "Project deleted"})

@app.post("/projects/<int:project_id>/tasks")
@jwt_required()
def create_task(project_id):
    project = query_db("SELECT id, workspace_id FROM projects WHERE id=%s",
                       (project_id,), fetchone=True)
    if not project:
        return error("Project not found", 404)
    role, response = require_member(project["workspace_id"])
    if response:
        return response
    if role not in ("Admin", "Manager"):
        return error("Only Admin or Manager can create tasks", 403)
    data = body()
    title = data.get("title")
    if not title:
        return error("Task title is required")
    priority = data.get("priority", "Medium")
    if priority not in ("Low", "Medium", "High"):
        return error("Priority must be Low, Medium or High")
    status = data.get("status", "Pending")
    if status not in ("Pending", "In Progress", "Completed"):
        return error("Invalid task status")
    assigned_to = data.get("assigned_to")
    if assigned_to is not None:
        assigned = query_db(
            "SELECT id FROM workspace_members WHERE workspace_id=%s AND user_id=%s",
            (project["workspace_id"], assigned_to), fetchone=True
        )
        if not assigned:
            return error("Assigned user must be a member of this workspace")
    task_id = query_db(
        """INSERT INTO tasks (project_id, title, description, status, priority, assigned_to, created_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (project_id, title.strip(), data.get("description", ""), status, priority,
         assigned_to, current_user_id()), commit=True
    )
    return jsonify({"message": "Task created", "task_id": task_id}), 201

@app.get("/projects/<int:project_id>/tasks")
@jwt_required()
def list_tasks(project_id):
    project = query_db("SELECT id, workspace_id FROM projects WHERE id=%s",
                       (project_id,), fetchone=True)
    if not project:
        return error("Project not found", 404)
    role, response = require_member(project["workspace_id"])
    if response:
        return response
    status = request.args.get("status")
    priority = request.args.get("priority")
    search = request.args.get("search", "").strip()
    sql = """SELECT id, project_id, title, description, status, priority, assigned_to, created_by, created_at
             FROM tasks WHERE project_id=%s AND title LIKE %s"""
    values = [project_id, f"%{search}%"]
    if status:
        if status not in ("Pending", "In Progress", "Completed"):
            return error("Invalid status filter")
        sql += " AND status=%s"
        values.append(status)
    if priority:
        if priority not in ("Low", "Medium", "High"):
            return error("Invalid priority filter")
        sql += " AND priority=%s"
        values.append(priority)
    sql += " ORDER BY id DESC"
    return jsonify(query_db(sql, tuple(values)))

@app.patch("/tasks/<int:task_id>")
@jwt_required()
def update_task(task_id):
    task = query_db(
        """SELECT t.id, p.workspace_id FROM tasks t
           JOIN projects p ON p.id=t.project_id WHERE t.id=%s""",
        (task_id,), fetchone=True
    )
    if not task:
        return error("Task not found", 404)
    role, response = require_member(task["workspace_id"])
    if response:
        return response
    data = body()
    allowed = {"title", "description", "status", "priority", "assigned_to"}
    updates = {key: value for key, value in data.items() if key in allowed}
    if not updates:
        return error("No valid task fields provided")
    if role == "Member" and set(updates) - {"status"}:
        return error("Members can update task status only", 403)
    if "status" in updates and updates["status"] not in ("Pending", "In Progress", "Completed"):
        return error("Invalid task status")
    if "priority" in updates and updates["priority"] not in ("Low", "Medium", "High"):
        return error("Invalid task priority")
    if updates.get("assigned_to") is not None:
        assigned = query_db(
            "SELECT id FROM workspace_members WHERE workspace_id=%s AND user_id=%s",
            (task["workspace_id"], updates["assigned_to"]), fetchone=True
        )
        if not assigned:
            return error("Assigned user must be a member of this workspace")
    columns = ", ".join(f"{key}=%s" for key in updates)
    query_db(f"UPDATE tasks SET {columns} WHERE id=%s",
             tuple(updates.values()) + (task_id,), commit=True)
    return jsonify({"message": "Task updated"})

@app.delete("/tasks/<int:task_id>")
@jwt_required()
def delete_task(task_id):
    task = query_db(
        """SELECT t.id, p.workspace_id FROM tasks t
           JOIN projects p ON p.id=t.project_id WHERE t.id=%s""",
        (task_id,), fetchone=True
    )
    if not task:
        return error("Task not found", 404)
    role, response = require_member(task["workspace_id"])
    if response:
        return response
    if role not in ("Admin", "Manager"):
        return error("Only Admin or Manager can delete tasks", 403)
    query_db("DELETE FROM tasks WHERE id=%s", (task_id,), commit=True)
    return jsonify({"message": "Task deleted"})

@app.get("/workspaces/<int:workspace_id>/activity")
@jwt_required()
def workspace_activity(workspace_id):
    role, response = require_member(workspace_id)
    if response:
        return response
    rows = query_db(
        """SELECT id, workspace_id, user_id, action, details, created_at
           FROM activity_logs WHERE workspace_id=%s ORDER BY id DESC LIMIT 100""",
        (workspace_id,)
    )
    return jsonify(rows)

@app.errorhandler(404)
def not_found(_):
    return jsonify({"error": "Endpoint not found"}), 404

@app.errorhandler(500)
def server_error(_):
    return jsonify({"error": "Internal server error"}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=True)
