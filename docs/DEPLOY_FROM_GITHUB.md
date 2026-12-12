# Deploy GreenSched AI from GitHub

This guide deploys the frontend and API from the `innov8` GitHub repository. GitHub stores the source code and triggers deployments; GitHub Pages only serves static files and cannot run this project's FastAPI backend. The steps below connect the GitHub repository to Render for both services.

## Publish the frontend on GitHub Pages

The project repository is named `innov8`, so its Pages URL is `https://ashritabshetty-cloud.github.io/innov8/`. The account root URL `https://ashritabshetty-cloud.github.io/` is for a separate repository named `ashritabshetty-cloud.github.io`; it is not this project's URL. The workflow in `.github/workflows/deploy-pages.yml` builds the Vite frontend and publishes it when commits reach `main`.

1. Open the `innov8` repository on GitHub and choose **Settings > Pages**.
2. Under **Build and deployment > Source**, choose **GitHub Actions** and save.
3. Open **Actions** and check the **Deploy frontend to GitHub Pages** workflow. After it succeeds, open `https://ashritabshetty-cloud.github.io/innov8/`.
4. To make API-backed pages work, first deploy the backend using the steps below. Then open **Settings > Secrets and variables > Actions > Variables**, create `VITE_API_BASE_URL`, and set its value to `https://<your-backend-host>/api/v1`. Rerun the Pages workflow after changing this variable.

GitHub Pages can serve the frontend but cannot run FastAPI. Until a backend is deployed and `VITE_API_BASE_URL` is set, API-powered panels will not receive live data.

Render can redeploy a connected service after pushes to its selected branch. See [Render's Git provider guide](https://render.com/docs/git-provider), [FastAPI deployment guide](https://render.com/docs/deploy-fastapi), and [static site guide](https://render.com/docs/static-sites).

## Before you start

- Confirm the project is pushed to `https://github.com/ashritabshetty-cloud/innov8` on the `main` branch.
- Sign in to Render and connect the GitHub account that can access this repository.
- Keep `.env` and API credentials out of GitHub. Add hosted environment variables in the Render dashboard; see [Render environment variables](https://render.com/docs/configure-environment-variables).

## 1. Deploy the backend API

In Render, choose **New > Web Service**, connect the `innov8` repository, and use these settings:

| Setting | Value |
| --- | --- |
| Branch | `main` |
| Root Directory | Leave blank (repository root) |
| Runtime | Python 3 |
| Build Command | `pip install -r backend/requirements.txt` |
| Start Command | `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT` |

Add these environment variables in the service's **Environment** page:

| Name | Value |
| --- | --- |
| `APP_ENV` | `production` |
| `DEBUG` | `false` |
| `DATABASE_URL` | `sqlite:////tmp/greensched.db` |
| `CORS_ORIGINS` | Set this to the frontend's exact `https://...onrender.com` origin after you create the frontend service. Do not include a trailing slash. |

Deploy the service. Copy its public URL, for example `https://greensched-api.onrender.com`. The API docs should open at `<backend-url>/docs`.

The `/tmp` SQLite database is temporary: its contents can be cleared when the service restarts or is redeployed. The app seeds demo records at startup. Use persistent database storage if deployed records must survive restarts.

## 2. Deploy the frontend

In Render, choose **New > Static Site**, connect the same repository, and use:

| Setting | Value |
| --- | --- |
| Branch | `main` |
| Root Directory | `frontend` |
| Build Command | `npm ci && npm run build` |
| Publish Directory | `dist` |

Add this build environment variable, replacing the example URL with the backend URL from step 1:

| Name | Value |
| --- | --- |
| `VITE_API_BASE_URL` | `https://greensched-api.onrender.com/api/v1` |

Create the static site and copy its public URL. In the backend service's **Environment** settings, set `CORS_ORIGINS` to that exact frontend origin, such as `https://greensched-web.onrender.com`, then save and redeploy the backend.

## 3. Check the deployment

1. Open the frontend's public URL.
2. Open `<backend-url>/api/v1/health`; a healthy API should return a successful response.
3. Open `<backend-url>/docs` to inspect the API.
4. Refresh a frontend page that uses API data. If the browser reports a CORS error, check that `CORS_ORIGINS` exactly matches the frontend origin, including `https://` and excluding a trailing slash.
5. Push a small update to `main`; Render should build and deploy the connected services from GitHub.

The Vite variable `VITE_API_BASE_URL` is used during the frontend build, so update it in the static site's environment settings and trigger a new deploy if the backend URL changes.

## Notes

- The deployed frontend and backend have separate URLs. The frontend calls the API directly using `VITE_API_BASE_URL`.
- Optional live electricity data integrations need their API keys added to the backend service's Render environment settings. Keep keys out of source files and commits.
- For a GitHub Pages-only deployment, the frontend would need a separate base-path configuration and the API would still need an external host. GitHub Pages cannot execute FastAPI or Python code.
- Render's dashboard labels can change. See the [Render FastAPI guide](https://render.com/docs/deploy-fastapi) and [Render static site guide](https://render.com/docs/static-sites) if a setting has moved.
