# Multi-Tenant Project Management API

A Flask and MySQL REST API for managing multiple workspaces, members, projects and tasks. Each workspace has its own membership list, and API access is checked against that membership so users cannot read another workspace's data.

## Technology
- Python and Flask
- MySQL
- JWT authentication
- Postman for API testing
- Render for deployment

## Project structure
```text
MultiTenantProjectAPI/
├── backend/
│   ├── app.py
│   ├── requirements.txt
│   ├── .env.example
│   └── .gitignore
├── database.sql
├── docs/
│   └── TESTING_GUIDE.md
└── README.md
```

## 1. Database setup
The database and tables are already created in your local MySQL Workbench. If setting up on a new system, run `database.sql` in MySQL Workbench.

## 2. Configure environment
Open the `backend` folder and make a copy of `.env.example` named `.env`. Enter your MySQL password and set a long random `JWT_SECRET_KEY`.

## 3. Install and run
Open a terminal inside `backend`:

```bash
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000/`. Expected response:
```json
{"message": "Project Management API is running"}
```

## Authentication
Register using `POST /register`, then login using `POST /login`. Copy `access_token` from the login response. For protected requests, add this header:

`Authorization: Bearer YOUR_ACCESS_TOKEN`

## Main API routes

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | API status |
| POST | `/register` | Register user |
| POST | `/login` | Login and receive JWT |
| GET | `/profile` | Current user profile |
| POST | `/workspaces` | Create workspace |
| GET | `/workspaces` | List own workspaces |
| POST | `/workspaces/{id}/members` | Add member (Admin) |
| GET | `/workspaces/{id}/members` | List workspace members |
| PATCH | `/workspaces/{id}/members/{user_id}` | Change member role (Admin) |
| DELETE | `/workspaces/{id}/members/{user_id}` | Remove member (Admin) |
| POST | `/workspaces/{id}/projects` | Create project (Admin/Manager) |
| GET | `/workspaces/{id}/projects` | List/search projects |
| PATCH | `/projects/{id}` | Update project (Admin/Manager) |
| DELETE | `/projects/{id}` | Delete project (Admin) |
| POST | `/projects/{id}/tasks` | Create task (Admin/Manager) |
| GET | `/projects/{id}/tasks` | List/filter tasks |
| PATCH | `/tasks/{id}` | Update task; Member can update status |
| DELETE | `/tasks/{id}` | Delete task (Admin/Manager) |
| GET | `/workspaces/{id}/activity` | View workspace activity log records |

## Role permissions
- Admin: manage members and workspace projects/tasks.
- Manager: create and update projects; create and delete tasks.
- Member: view workspace content and update task status.

## Important
- Never upload `.env` or real passwords to GitHub.
- `.env.example` is safe to upload because it contains placeholders.
- Change the default JWT secret before deployment.
- API source is prepared, but must be run against your MySQL database and tested before submission. The activity log table is included for extension; automatic event logging is not yet wired into every endpoint.
