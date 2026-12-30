# CineMind

**CineMind is a movie chatbot whose LLM agent answers in two ways: SQL against a local movie table for genre, year and rating questions, and a vector search over plot summaries when you describe the kind of film you want.**

> **Status:** works end to end on a local machine, with accounts, chat, personal lists and a recommendations home screen. Two things are not in the repo and have to be built locally before it starts: the SQLite database and the FAISS index. `requirements.txt` is also missing five packages the code imports (listed below).

## What it does

Ask for "a good action movie" and the agent writes one SQL query, filters on rating, sorts by rating and popularity, takes the top row, then fetches that movie's poster, trailer and streaming platforms in parallel and renders a card.

Ask for "something like John Wick" or "a mind-bending sci-fi thriller set in space" and it uses the vector index instead: it embeds the request together with the titles you have saved, retrieves the ten nearest movies, drops the ones you already saved, requires a rating of at least 6.5 and 50 votes, and returns one match joined back to the database for year, rating and overview.

It also keeps per-user lists (watchlist, completed, ongoing), serves a three-row recommendations home screen, and supports email and password accounts.

## How the agent works

`create_tool_calling_agent` over an `AgentExecutor` with `max_iterations=12`, on Groq's `openai/gpt-oss-120b` at temperature 0 (`backend/main.py:97-104`, `:701-709`). Tools are passed to the model as structured definitions, so this is native tool calling rather than a ReAct text format parsed out of the reply. A second, restricted executor exists for plain genre requests: same model, only `query_movie_database` and `get_movie_media_bundle`, `max_iterations=4` (`:711-724`), selected by a regex at `:960` so that "suggest a good action movie" cannot wander into a semantic search.

Three routing layers sit in front of and inside the loop:

1. A regex fast path (`_fast_path_list_handler`, `:783`) answers add, remove, move, view and clear list commands without spending a model call.
2. `_is_plain_genre_recommendation` (`:960`) sends genre-only requests to the SQL-only chain.
3. Everything else goes to the full agent, which decides between SQL and vector search from the system prompt.

Nine tools:

| Tool | What it actually does |
| :--- | :--- |
| `semantic_movie_search` | The RAG path. `vectorstore.similarity_search(query, k=10)` on the FAISS index, with the user's saved titles appended to the query as taste context; filters candidates by rating and vote count, then joins the winner to SQLite for metadata (`:113-190`). |
| `query_movie_database` | Runs the `SELECT` the model wrote against SQLite, rejects `DROP`/`DELETE`/`UPDATE`/`INSERT`/`ALTER`, normalises curly quotes to ASCII, returns at most 5 rows as JSON with poster URLs resolved (`:266-327`). |
| `get_movie_media_bundle` | Poster, trailer and streaming platforms for one or more titles, fetched concurrently with a `ThreadPoolExecutor` (`:599-690`). |
| `manage_movie_list` | Add, remove, move, view and search the three lists, case-insensitively, per user (`:353-480`). |
| `search_web` | Tavily search, one result, with instructions to the model for the next step (`:520-543`). |
| `search_wikipedia` | Wikipedia search plus the REST summary endpoint, extract capped at 800 characters (`:482-517`). |
| `get_streaming_platforms` | Tavily query for "where to watch", then a keyword match against a fixed list of services (`:545-577`). |
| `get_movie_cover_poster` | Wikipedia search, then the REST thumbnail, for a poster image (`:220-245`). |
| `search_youtube_trailer` | Scrapes the YouTube results page for the first `videoId` and returns an embed URL (`:329-350`). |

## The retrieval layer

- **Embeddings:** `HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")` from `langchain-huggingface`, running on CPU (`agent/build_vector_db.py:12, 90`; `backend/main.py:110`).
- **Vector store:** FAISS, persisted locally to `agent/movie_faiss_index` with `save_local`, loaded with `FAISS.load_local(..., allow_dangerous_deserialization=True)` (`build_vector_db.py:120`, `main.py:111`).
- **Documents:** one per movie, no chunking. Each document is `Title: ... / Genres: ... / Overview: ...` with the title as the only metadata field (`build_vector_db.py:68-78`).
- **Index build:** reads the TMDB CSV, drops rows with no title or overview, drops overviews under 30 characters, requires at least 5 votes, keeps English-language films, deduplicates by title keeping the most popular, then embeds in batches of 500 and merges each batch into the index (`build_vector_db.py:36-116`).
- **Query time:** `k=10` similarity search, then a quality gate of rating ≥ 6.5 and votes ≥ 50 before anything is recommended, so an obscure nearest neighbour never reaches the user (`main.py:137-190`).

What it is not: there is no chunking, no reranker, no hybrid keyword-plus-vector scoring, and no evaluation set. The home screen rows are SQL genre heuristics with a shuffle, not vector results (`main.py:1124-1320`).

## Accounts and data

`backend/auth.py` implements register, login, logout and me: PBKDF2-HMAC-SHA256 at 100,000 iterations with a 16-byte per-user salt, `secrets.compare_digest` for comparison, and 32-byte hex session tokens passed as `Bearer` headers. Movie lists are stored per user in `backend/movie_lists.json`, keyed by user id, and every list endpoint resolves the user from the token first.

## What is in the repo

```
backend/
  main.py            FastAPI app: chat, lists CRUD, recommendations, nine tools, two executors
  auth.py            register / login / logout / me, PBKDF2 hashing, session tokens
  movie_lists.json   per-user watchlist, completed and ongoing
  users.json         user records and active sessions
  requirements.txt   Python dependencies (incomplete, see below)
agent/
  build_vector_db.py   builds the FAISS index from the CSV
  datasetModify.ipynb  builds movies.db from the CSV
  agent.ipynb          the first prototype: two tools, ReAct, one test prompt
website/frontend/      React 19 + Vite: auth modal, chat, list sidebar, recommendation rows
```

Both build steps read `agent/moviess.csv`, a TMDB export that is gitignored along with `agent/movies.db` and `agent/movie_faiss_index/`. A fresh clone therefore has no data and no index, and `backend/main.py` loads the index at import time, so the server will not start until both are built.

## Running it

```bash
# 0. put a TMDB export at agent/moviess.csv, run datasetModify.ipynb to create
#    agent/movies.db, then:
cd agent
python build_vector_db.py                       # creates agent/movie_faiss_index

# 1. backend
cd ../backend
pip install -r requirements.txt langchain-huggingface sentence-transformers faiss-cpu langchain-tavily beautifulsoup4
echo "GROQ_API_KEY=..." >> ../.env
echo "TAVILY_API_KEY=..." >> ../.env
uvicorn main:app --reload --port 8000

# 2. frontend
cd ../website/frontend
npm install
npm run dev      # http://localhost:5173
```

One path has to be fixed first on any machine that is not his: `backend/main.py:106` reassigns `DB_PATH` to a hardcoded Windows path (`C:\Users\Admin\Documents\AIchatbotproject\agent\movies.db`), overriding the portable path computed at line 29. Delete that line and the SQL tools use the repo's own database.

## Known gaps

- `movies.db`, `movie_faiss_index/` and the source CSV are gitignored, so the project cannot run from a clone alone, and the backend crashes at import without the index.
- `requirements.txt` omits `langchain-huggingface`, `sentence-transformers`, `faiss-cpu`, `langchain-tavily` and `beautifulsoup4`, all of which the code imports.
- `backend/main.py:106` hardcodes a Windows database path, as above.
- `backend/users.json` is committed and contains real password hashes and salts for demo accounts, plus live session tokens. It should be gitignored.
- No tests and no evaluation harness. Behaviour is checked by talking to it.
- The trailer tool scrapes YouTube and falls back to a fixed video id when the scrape fails, so a failed lookup still renders a trailer card.
- `agent/agent.ipynb` is the earlier prototype (two tools, ReAct, `llama-3.3-70b-versatile`); `backend/main.py` is the app.

## Tech stack

Python, FastAPI, LangChain (`create_tool_calling_agent`, `AgentExecutor`, `@tool`), `langchain-groq` on `openai/gpt-oss-120b`, `langchain-huggingface` with `all-MiniLM-L6-v2`, FAISS, SQLite, Tavily, BeautifulSoup, Wikipedia REST; React 19 + Vite + `react-markdown` for the front end.
