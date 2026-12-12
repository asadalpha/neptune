## Summary
Describe what this PR changes and why.

## Related Issue
Closes #

## Verification Checklist
- [ ] `cd backend && uv run pytest tests ../evals/test_evals.py -v` passes
- [ ] `cd backend && uv run ruff check app tests ../evals` passes
- [ ] `cd frontend && npm run lint && npm run build` passes
- [ ] Updated `.env.example` / docs if new configuration variables were introduced
