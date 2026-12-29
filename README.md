English | [Türkçe](README.tr.md)

# AI & Data Science News Digest

A personal news agent. Every morning it collects news on AI, software and data science, scores and ranks it with Gemini, summarises it in Turkish and sends it by email.

```
Sources (RSS + APIs) → deduplicate → Gemini: score + merge duplicate stories → Gemini: Turkish summary → HTML email
```

## Sources
- **Companies:** OpenAI (+ Developers), Anthropic (News, Research, Engineering, Claude blog), Google DeepMind, Google AI, Meta AI, xAI, Mistral, Cohere, Perplexity, NVIDIA, Microsoft Research, Hugging Face. X/Twitter cannot be read for free, so launches that companies announce there are taken from their own announcement pages instead.
- **News:** TechCrunch AI, The Verge AI, VentureBeat AI, MIT Technology Review, Webrazzi
- **Data science:** Towards Data Science, KDnuggets, Simon Willison
- **Community:** Hacker News (100+ points, AI-related), r/MachineLearning
- **Research and models:** Hugging Face Daily Papers, newly trending models on Hugging Face
- **Releases:** pandas, scikit-learn, PyTorch, Polars, NumPy, transformers, Ollama, LangChain, matplotlib, Streamlit

To add or remove a source or change the interest profile, edit `config/sources.yaml`.

## Setup (runs in the cloud, even with your Mac off)
The digest runs on **GitHub Actions** every morning (`.github/workflows/daily-digest.yml`). It triggers at 04:30 UTC (07:30 in Turkey), and with GitHub's usual delay the email arrives around 08:00.

1. Fork this repository or push it to your own. Your keys stay in GitHub Secrets; the list of sent stories (`data/news.db`) is visible to anyone who can see the repository.
2. In the repository go to Settings → Secrets and variables → Actions and add these secrets: `GEMINI_API_KEY`, `SMTP_USER`, `SMTP_PASSWORD` and, optionally, `MAIL_TO`.
3. Open the Actions tab, pick "Günlük AI Bülteni" and press **Run workflow** to run it once straight away.

After every run the stories that were sent are saved to `data/news.db` and committed back to the repository, so the same story does not come back the next day. The generated HTML is kept on the Actions page for 14 days.

## Trying it locally
```bash
cp .env.example .env   # and fill it in
.venv/bin/python main.py --no-llm     # only tries the sources
.venv/bin/python main.py --no-email   # builds the digest and saves it to output/
.venv/bin/python main.py              # everything, including the email
```
(`com.begumcetin.ai-news-digest.plist` and `run_digest.sh` are a fallback if you would rather run it on a Mac than in the cloud.)

## Files
| Path | What it does |
|---|---|
| `app/fetchers.py` | RSS, Hacker News, Hugging Face and GitHub collectors |
| `app/dedupe.py` | Removes duplicates by URL and title similarity |
| `app/summarizer.py` | Gemini: scoring, merging the same story, Turkish summary |
| `app/digest.py` | The email's HTML template |
| `app/mailer.py` | Sending through Gmail SMTP |
| `app/storage.py` | SQLite: sent stories and the digest archive (`data/news.db`) |
| `data/run.log` | Run logs |

## Contact

Begüm Çetin · begumcetin22@gmail.com · [GitHub](https://github.com/beguumcetin)
