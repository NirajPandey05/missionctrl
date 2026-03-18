# Git Commit Style Guide

## Format

```
<type>(<scope>): <short description>

<body — what was done and why>

Task: <task-id>
Phase: <phase-number>
FlightCheck: <criterion count> acceptance criteria GO
```

## Types

| Type | When to use |
|------|-------------|
| `feat` | New feature or capability |
| `fix` | Bug fix |
| `refactor` | Code restructuring without behavior change |
| `test` | Adding or updating tests |
| `docs` | Documentation only |
| `chore` | Build, tooling, or dependency changes |

## Examples

```
feat(auth): add JWT token generation and validation

Implements /login and /register endpoints with bcrypt password
hashing and 24-hour JWT expiry. Middleware validates tokens on
protected routes.

Task: task-2
Phase: 2
FlightCheck: 3 acceptance criteria GO
```

```
fix(api): correct 500 error on empty user list

UserController.list() was calling .save() on a read-only query
object. Fixed by separating query from persistence layer.

Task: task-4
Phase: 3
FlightCheck: 2 acceptance criteria GO
```
