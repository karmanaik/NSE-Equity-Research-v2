# GitHub Pages deployment — Build 45

## Purpose

Publish the static, read-only dashboard from `dashboard/` using GitHub Pages. Python research runs remain in GitHub Actions; GitHub Pages does not execute Python.

## Deployment flow

1. A push to `main` deploys the committed dashboard and its safe empty-state JSON.
2. A push to the persistence `data` branch checks out the current application source from `main`, then reads `dashboard-data.json` from `data`.
3. The deployment workflow copies the persisted dashboard payload into `public/data/dashboard.json`, uploads the static site artifact, and deploys it to GitHub Pages.
4. If the `data` branch or dashboard snapshot does not exist, the committed dashboard JSON is retained. A failed data publication therefore does not erase the last published valid dashboard payload.

The dashboard uses relative asset and data paths, so it can be hosted at a project URL such as `https://USERNAME.github.io/REPOSITORY/`.

## One-time GitHub setup

1. Push the repository's `main` branch to GitHub.
2. Open **Repository → Settings → Pages**.
3. Under **Build and deployment → Source**, select **GitHub Actions**.
4. Open **Settings → Actions → General → Workflow permissions**. The Pages workflow requests only `contents: read`, `pages: write`, and `id-token: write`.
5. Open **Actions → Deploy research dashboard to GitHub Pages** and run it once with **Run workflow**, or push a commit to `main`.
6. Wait for the `build` and `deploy` jobs to complete. GitHub displays the public URL in the Pages environment and Settings → Pages.

No Cloudflare credentials, personal access token, or repository secret is required for this Pages deployment.

## Operational notes

- The site is public and read-only. Never publish credentials, private user data, or secrets in dashboard JSON.
- The workflow does not trigger a Yahoo Finance request. It only packages the static frontend and the already-persisted dashboard JSON.
- The existing research workflow publishes the dashboard JSON as `dashboard-data.json` on the `data` branch. This deployment workflow consumes that file.
- A research workflow run that does not successfully publish new dashboard data leaves the previous data-branch snapshot in place; the Pages deployment is not asked to publish an unvalidated new report.
- GitHub Pages is static hosting, not an always-on Python server. Research calculations run only when the separate GitHub Actions research workflow is manually dispatched.
- GitHub Actions schedules and Pages deployment can be delayed. A successful deployment proves the static site was published, not that market data is current or that the research universe is complete.

## Troubleshooting

- **404:** confirm Settings → Pages uses **GitHub Actions**, not branch-folder deployment; then rerun this workflow.
- **Workflow permission error:** verify Pages is enabled and the workflow has the permissions declared in `deploy-pages.yml`.
- **Dashboard remains empty:** confirm a successful research run populated `dashboard-data.json` on the `data` branch. The initial committed payload is intentionally an empty state.
- **Old dashboard remains visible:** inspect the latest deployment in Actions and the `data` branch commit; allow a short propagation/cache interval and reload.

## Validation boundary

The workflow can be checked statically and its YAML parsed locally, but a successful public deployment can only be confirmed after the user pushes the repository and enables GitHub Pages in their GitHub account.
