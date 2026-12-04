# Essential Postman Testing

Base URL: `http://127.0.0.1:5000`

1. `GET /` — confirm the API is running.
2. `POST /register` with JSON:
   `{"name":"User One","email":"user1@example.com","password":"Pass12345"}`
3. `POST /login` with the same email/password. Copy the `access_token`.
4. Add `Authorization: Bearer TOKEN` to protected requests.
5. `POST /workspaces` with `{"name":"Team One"}`.
6. `POST /workspaces/WORKSPACE_ID/projects` with `{"name":"Demo Project","description":"API project"}`.
7. `POST /projects/PROJECT_ID/tasks` with `{"title":"First task","priority":"High"}`.
8. `GET /projects/PROJECT_ID/tasks` — confirm the task appears.
9. Register a second user and create a separate workspace. Try using the second user's token to open the first workspace's projects. Expected: HTTP 403 access denied.

Use actual IDs returned by your API responses. Do not assume IDs are 1.
