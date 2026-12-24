# GitHub proof (10 marks): how to produce it

History, branches and pull requests must come from the team's real work, so they are not generated here.

## Before you start
The submitted zip had no `.git` folder. Clone the real repository instead of using "Download ZIP":

    git clone <your-repository-url> bank && cd bank
    git log --graph --oneline --all

Copy the new files into the clone. Never commit `.env`.

## Branches and pull requests (one per topic, each member uses their own account)
| Branch | Files | Suggested owner (role in README) |
|---|---|---|
| `feature/deps-security` | server `package*.json`, server routes and services | Back-End & Security |
| `feature/ui-dialogs-a11y` | `src/client/` | UI/UX |
| `feature/tls-ansible` | compose override, `caddy/`, `ansible/`, nginx, Jenkinsfile, `.env.example` | System Architect |
| `feature/openapi` | `docs/api/` | Back-End |
| `feature/ui-ux-docs` | `docs/ui-ux/`, `tools/` | UI/UX |
| `feature/architecture-docs` | `docs/architecture/`, READMEs | System Architect |

Each owner should read and understand the files before committing them, and follow your course's rules on AI help.

    git switch develop && git pull
    git switch -c feature/openapi
    git add docs/api
    git commit -m "docs: add OpenAPI specification"
    git push -u origin feature/openapi

Then open a pull request into `develop`, get one approval, and merge with **Create a merge commit** (squash hides the graph). Finally open a pull request from `develop` to `main`.

## Evidence to submit
- Screenshot of **Insights, Network** (commit graph) and of `git log --graph --oneline --all`
- Screenshot of the branches page and of the closed pull requests with their reviews and green CI
- A zip of the clone **including `.git`** if the lecturer asks for the folder
