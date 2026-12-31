# Contributing to PasteRoom

Thanks for helping out! Small, focused changes are the easiest to review.

## Getting started

1. Fork the repository and create a branch from `main`.
2. Set up the backend, frontend and a local PostgreSQL as described in
   [Local development](README.md#local-development).
3. Make your change, with tests where it makes sense.

## Before you open a pull request

```bash
# Backend
cd backend && .venv/bin/python -m pytest

# Frontend
cd frontend && npm run typecheck && npm run lint && npm run build
```

All of these should pass. GitHub Actions runs the same checks on every pull
request (see `.github/workflows/ci.yml`), with the backend tests both with and
without Redis, plus a migrations check and a build of the Docker images.

If you change how the app behaves, update the README (and the Privacy Policy
or FAQs, if what is stored or shown changes).

## Commit messages

We use [Conventional Commits](https://www.conventionalcommits.org/):
`feat: …`, `fix: …`, `docs: …`, `chore: …`, with an optional scope such as
`feat(frontend): …`. Describe what changed and why, not how.

## Reporting a security problem

Please don't open a public issue. Contact the maintainer privately (see the
contact address on the site's Privacy Policy page) with the details, and give us
a chance to fix it before it's disclosed.

## License

By contributing, you agree to section 4 of the [LICENSE](LICENSE): you keep the
copyright of your work, and the owner may use it in the project under any terms,
including commercially.
