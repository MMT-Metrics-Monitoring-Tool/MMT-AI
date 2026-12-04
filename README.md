# MMT-AI

This is an LLM module for Metrics Monitoring Tool (MMT).\
For the main MMT project, see https://github.com/MMT-Metrics-Monitoring-Tool/MMT.

## Description

This project contains a chatbot that answers questions about the user's software project and the COMP.SE.610 course.\
Each question is answered with a single LLM call: the backend puts the full course pages, the upcoming course dates (extracted in code) and the user's current MMT project data into the prompt.

The project has two parts:

| Part | Directory | Description |
| --- | --- | --- |
| Backend | [backend/](backend/README.md) | Python (FastAPI) service that answers the questions. Reads project data from the MMT database and stores conversations and feedback in it. Architecture, API, token contract with MMT, tests and evals are described in its README. |
| Chat widget | [frontend/](frontend/README.md) | Vue widget that MMT shows on the project dashboard. Built separately and copied into MMT's `webroot/js/mmt-ai-vue-widget/`. |



## Quick start (MMT already running)

These steps assume MMT is already running locally with `make run` on its branch `feature/mmt-ai-integration-autumn26`. MMT's `make run` creates the `mmt-shared` Docker network, and the backend joins it to use MMT's MariaDB database.

1. **Connect to the TUNI VPN** (EduVPN, "Tampere Universities"). The default LLM API, Aviary, is only reachable through it.

2. **Get an Aviary API key.** The backend needs it to call the LLM; it goes into `API_KEY` in step 3. See the [wiki](https://gitlab.tuni.fi/cs/mmt/metrics-monitoring-tool/-/wikis/Reference/MMT-AI#aviary-api-key) for more info.

3. **Create `.env`** in this repository's root:
   ```sh
   cp dotenv .env
   ```
   Fill in these values. The database values below are the defaults of MMT's `docker-compose.yml`, so they work as they are:

   | Setting | Value |
   | --- | --- |
   | `API_BASE_URL` | `https://aviary.fgl.rd.tuni.fi/api/` |
   | `API_KEY` | your Aviary API key |
   | `JWT_SECRET_KEY` | a random string of at least 32 bytes |
   | `DB_HOST`, `DB_PORT` | `mariadb`, `3306` |
   | `DB_USER`, `DB_PASS`, `DB_NAME` | `my_app`, `secret`, `my_app` |

   MMT signs the chat tokens and the backend checks them, so MMT needs the same `JWT_SECRET_KEY`. Add it to `config/app_local.php` in the MMT repository (no MMT restart needed):
   ```php
   'AiChat' => [
       'jwtSecret' => env('AI_CHAT_JWT_SECRET', '<JWT_SECRET_KEY>'),
   ],
   ```

4. **Start the backend:**
   ```sh
   cd backend && make run
   ```
   This builds the image and starts the `mmt-backend` container on `mmt-shared`. On startup it creates the `chatbot_` tables in MMT's database. Check that it is up:
   ```sh
   curl localhost:8000/health
   docker logs -f mmt-backend     # if something fails
   ```
   A healthy backend answers `"status": "ok"`. If the database or the LLM cannot be reached, it answers `"degraded"` with HTTP 503, and `checks` shows which one failed.

5. **Enable the chat for a project.** Open MMT at http://localhost, edit a project, tick the AI chat setting and save. The widget appears on that project's dashboard.

### Common problems

- **Changed `.env`?** Run `make run` again. `make start` keeps the old values.
- **"Your session has ended" or 401 errors:** `JWT_SECRET_KEY` and MMT's `AiChat.jwtSecret` are not the same.
- **Database errors in the backend log:** MMT's `mariadb` container is not running, or `DB_HOST` is not `mariadb`. The backend creates its tables only at startup, so if it started before MMT's database was up, run `docker restart mmt-backend`.
- **The LLM does not answer:** check the VPN connection and `API_KEY`.
- **Widget changes from `frontend/` do not show in MMT:** MMT serves its own copy of the widget. Run `npm run build` in `frontend/` and copy `dist/` to MMT's `webroot/js/mmt-ai-vue-widget/`.

### Without MMT

To try the backend or widget without MMT's web app, set `AUTH_DEV_MODE=true` in `.env`, run `make run` again, and start the widget with `cd frontend && npm install && npm run dev` (http://localhost:5173).

The widget then asks about the project with ID 1 in MMT's `projects` table, and the backend issues its own tokens for it (set by `DEV_PROJECT_IDS`). So the backend still needs MMT's database running, with a project whose ID is 1. To use another project, change `DEV_PROJECT_IDS` and the `project_id` in `frontend/src/main.js`.


## Branches

Development for autumn 2026 happens on `autumn26-main`. Create feature branches from it and open pull requests against it.

## Autumn 26 changes

- **New implementation:** the RAG pipeline (LangChain, ChromaDB, embeddings) is replaced with one LLM call that includes:
  - the full course pages
  - course dates computed in code
  - the live MMT project data

  Also new: tokens signed by MMT (JWT with `project_ids`), conversations and feedback stored in the MMT database (`chatbot_` tables), streamed answers with progress text, feedback buttons, rate limiting, unit tests and evals (`make test`, `make eval`). The Docker image is roughly half the size.
- **Chat history:** the widget restores the latest conversation after a page refresh, and a "New chat" button starts a new one. Questions that were not answered, for example because the page was reloaded mid-answer, are left out of the restored chat and of the history sent to the LLM.
