# TTRP Data Science & ML starter

This repo is your workspace for one project backlog. Every story in the project continues here, on its own branch.
Keep the repo **public**: TTRP reviews the exact commit you hand in.

## What is inside

| Path | What it is |
| --- | --- |
| `src/load.py` | A working example: reads the orders, checks the keys, stops with the file and row on bad input. An example, not a solution. |
| `tests/test_load.py` | Example tests with small hand-made files. Write yours the same way. |
| `Makefile` | `make setup`, `make doctor`, `make data`, `make test`. Add your own targets. |
| `.ttrp/`, `.github/workflows/ttrp.yml` | The TTRP check. On every push it runs `make data` (and `describe`, `split`, `baseline`, `train` once you add them), then your tests. Do not change these. |
| `reports/` | Reports you hand in (validation report, data dictionary, metrics). Commit them. `data/processed/` is not committed. |
| `docs/reflections/` | One reflection per story. |

**Your data.** Open **Project data** on TTRP, look at your tables, and download the files into `data/raw/` at the **Save to** path shown. Commit `data/raw/` and push. Never change files in `data/raw/`: write cleaned data to `data/processed/`. TTRP checks at hand-in that every file in `data/raw/` is exactly yours.

## Set up on your laptop (Windows first)

1. Install **Python 3.12** from python.org. Tick **"Add python.exe to PATH"** during install.
2. Install **Git** from git-scm.com. It includes **Git Bash**: use it for every command below.
3. Install **make** in Git Bash: `winget install ezwinports.make` (macOS and Linux already have it).
4. Clone your repo and open it:
   ```bash
   git clone https://github.com/<your-account>/<your-repo>.git
   cd <your-repo>
   ```
5. Run `make setup`, then `make doctor`. Fix every line marked **FIX**, then run `make doctor` again.
6. Run `make data`, then `make test`. Both should finish without errors.

**Laptop setup not working today?** Open the repo on GitHub → **Code** → **Codespaces** → **Create codespace**. Everything is installed for you. Fix your laptop later; the free Codespaces hours are limited.

## How you work on each story

1. Start a branch for the story (the board shows its name).
2. Build and test on your laptop: `make test` often.
3. Push. GitHub Actions runs the **TTRP check** on a clean machine. Wait for the **green tick** on your commit.
4. Hand in that commit on the board. TTRP checks the green run and the locked files first (free), then reviews your work against each point of the story.

The check prints `TTRP-PIPELINE ran=data failed=-` and a line like `TTRP-TESTS passed=12 failed=0`. A hand-in needs at least one passing test and no failing test.

**Deploy check.** When your Makefile has `score` (and later `serve`), the TTRP check also runs `make score`. It then starts `make serve` and asks your service for 5 customers. It prints the result on a line that starts with `TTRP-DEPLOY`. It never makes the check red by itself; TTRP reads it when you hand in.

## Rules
- Use only the made-up data in `data/raw/`.
- Never commit passwords, keys or tokens.
- AI tools are allowed. Use the card's **Copy AI context** button, ask for hints first, and make sure you can explain every line you hand in.
