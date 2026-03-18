# Acceptance Criteria Cookbook

Reference guide for writing objectively verifiable acceptance criteria. Used by FlightPlan when charting plans and FlightCheck when verifying them.

**Rule:** Every criterion must be checkable by an automated agent with a clear GO/NO-GO answer. No judgment calls.

---

## API Endpoints

```
✅ File src/routes/users.ts exists and exports a default Express router
✅ GET /api/users returns HTTP 200 with Content-Type: application/json
✅ GET /api/users returns a JSON array (body is array type)
✅ POST /api/users with valid payload returns HTTP 201 and body contains an "id" field
✅ POST /api/users with missing "email" field returns HTTP 400
✅ GET /api/users/:id with non-existent ID returns HTTP 404
✅ Running pytest tests/test_users_api.py passes with 0 failures
✅ npx tsc --noEmit exits with code 0 (no TypeScript errors)
```

---

## React Components

```
✅ File src/components/UserCard/UserCard.tsx exists
✅ UserCard renders without throwing when given a valid user prop
✅ UserCard displays the user's "name" prop in a <h2> element
✅ UserCard shows a loading spinner when isLoading prop is true
✅ Running npm test -- --testPathPattern=UserCard passes with 0 failures
✅ UserCard has no PropTypes errors in test output
✅ Snapshot test for UserCard matches stored snapshot
[MANUAL] UserCard layout matches provided Figma mockup at screen width 375px
[MANUAL] Color contrast between text and background meets WCAG AA (4.5:1 ratio)
```

---

## Database Migrations

```
✅ File migrations/003_add_sessions_table.sql exists
✅ Running the migration succeeds with exit code 0 (no SQL errors)
✅ After migration, table "sessions" exists in the database schema
✅ "sessions" table has columns: id (UUID), user_id (FK), created_at (timestamp), expires_at (timestamp)
✅ Foreign key constraint from sessions.user_id → users.id exists
✅ Running rollback migration succeeds and removes the "sessions" table
✅ pytest tests/test_migrations.py passes with 0 failures
```

---

## CLI Tools

```
✅ Running missionctrl --help exits with code 0
✅ Running missionctrl --version prints a version string matching pattern \d+\.\d+\.\d+
✅ missionctrl init <nonexistent-file> exits with code 2
✅ missionctrl transition task-1 in-progress with valid manifest exits with code 0
✅ missionctrl transition task-1 done (from pending) exits with code 3 (invalid transition)
✅ Running pytest cli/tests/ -v passes with 0 failures
```

---

## Authentication

```
✅ POST /auth/login with correct credentials returns HTTP 200 and a "token" field
✅ POST /auth/login with wrong password returns HTTP 401
✅ POST /auth/login with non-existent user returns HTTP 401 (not 404 — don't leak user existence)
✅ JWT token returned by /auth/login can be decoded and contains "user_id" claim
✅ GET /api/protected with valid Authorization: Bearer <token> header returns HTTP 200
✅ GET /api/protected with expired token returns HTTP 401
✅ GET /api/protected with no Authorization header returns HTTP 401
✅ Running pytest tests/test_auth.py passes with 0 failures
```

---

## Refactoring

```
✅ All existing tests pass after refactor: pytest tests/ exits with code 0
✅ npx tsc --noEmit exits with code 0 (no new type errors introduced)
✅ The function/class being refactored is no longer imported from the old path
✅ The new module exports the same public API as the old one (same function names)
✅ No files still import from the deprecated path (grep returns 0 matches)
✅ Code coverage does not decrease: new coverage ≥ old coverage (check coverage report)
```

---

## WebSocket / Real-time Features

```
✅ WebSocket server starts and accepts connections on the configured port
✅ Client receives a "connected" event within 1 second of connecting
✅ Broadcasting a message to room X delivers it to all clients in room X
✅ Disconnected clients are removed from their rooms
✅ Running pytest tests/test_websocket.py passes with 0 failures
```

---

## File Upload / Storage

```
✅ POST /upload with a valid image file returns HTTP 200 and a "url" field
✅ POST /upload with a file exceeding 5MB returns HTTP 413
✅ POST /upload with a non-image MIME type returns HTTP 415
✅ The uploaded file is accessible at the URL returned by the API
✅ Running pytest tests/test_upload.py passes with 0 failures
```

---

## Anti-Patterns (NEVER use these)

These criteria are **rejected** by FlightCheck because they require human judgment:

```
❌ "Code is clean and readable"                → Not verifiable
❌ "Implementation follows best practices"      → Subjective
❌ "Performance is acceptable"                  → No threshold specified
❌ "Works correctly"                            → What does correct mean?
❌ "Handles edge cases properly"                → Which edge cases?
❌ "UI looks good"                              → Use [MANUAL] with specific mockup reference
❌ "No security vulnerabilities"                → Too broad; name specific checks
❌ "Database queries are optimized"             → No measurable threshold
❌ "Code is well-tested"                        → Specify coverage % or test count
❌ "Error handling is in place"                 → Name specific error scenarios
```

**Fix pattern:** Replace vague criteria with specific, measurable ones:
- ❌ "Performance is acceptable" → ✅ "GET /api/users with 1000 records responds in < 200ms"
- ❌ "Well-tested" → ✅ "pytest tests/ reports ≥ 80% line coverage for src/services/"
- ❌ "Handles errors" → ✅ "UserService.create() raises ValueError on duplicate email"

---

## Writing New Criteria: Checklist

Before adding a criterion, ask:
1. **Can an agent check this without human judgment?** If no → prefix with `[MANUAL]`
2. **Is there a specific file, command, or assertion that proves it?** If yes → use that
3. **Does it have a clear GO/NO-GO answer?** If ambiguous → rewrite more specifically
4. **Is it testing behavior, not implementation?** Good criteria describe *what*, not *how*
