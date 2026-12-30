# RepoNavigator AI
A Streamlit app where one CrewAI agent (`RepositoryAnalystAgent`, Gemini) analyzes public GitHub repositories.

## Deploy using only your browser
1. Unzip `RepoPilot AI.zip` on your computer.
2. On github.com choose **New repository**, name it `repopilot-ai`, and create it.
3. Click **uploading an existing file**, drag in all seven files (not the ZIP), then **Commit changes**.
4. Go to share.streamlit.io, sign in with GitHub, and choose **Create app**.
5. Select your repository, branch `main`, main file `app.py`.
6. Open **Advanced settings**, choose **Python 3.12**, then **Deploy**.
7. Get a key from aistudio.google.com. In your app open **Settings > Secrets**, add the line below and save. Never commit it.

   `GEMINI_API_KEY = "your-key-here"`

Every visitor to a public app uses your Gemini quota (and your bill, if billing is on). Keep the app private if that matters.

## Optional MongoDB Atlas memory
Create a free cluster, a database user and a network access rule, then paste the connection URI
into the sidebar (or add `MONGODB_URI = "..."` in Streamlit **Secrets**). Choose a long, unique
passphrase: anyone who knows it can read that profile on the same database.
Streamlit Cloud has no fixed outbound IP, so Atlas may need `0.0.0.0/0`. That opens the
database to connection attempts from anywhere: use a strong password and a least-privilege user.

## Limits
- Unauthenticated GitHub allows 60 requests/hour **per IP**. Streamlit Cloud IPs are shared, so you can hit it early.
- The agent reads metadata, language totals and the README, **not source code**.
- Open issue counts include pull requests. Long READMEs are cut to 12,000 characters for the agent.
- Model names are in `MODELS` in `agent.py`. Update them when Google retires models.

## Run locally (optional)
`pip install -r requirements.txt` then `streamlit run app.py` (Python 3.12).
