import os
import re
import json
import sqlite3
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from typing import Optional

# Import Langchain modules
from langchain_groq import ChatGroq
from langchain_core.tools import tool
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_classic.agents import AgentExecutor, create_tool_calling_agent
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings

# Initialize environment variables
load_dotenv(dotenv_path=os.path.abspath(os.path.join(os.path.dirname(__file__), "../.env")))

# Database absolute path resolution
DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "../agent/movies.db"))

# Movie lists JSON file path
LISTS_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "movie_lists.json"))

def _load_all_movie_lists() -> dict:
    """Load the entire movie lists file (all users)."""
    if os.path.exists(LISTS_PATH):
        with open(LISTS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        # Auto-migrate old flat format (has 'watchlist' key at top level)
        if "watchlist" in data and isinstance(data["watchlist"], list):
            migrated = {"_default": data}
            _save_all_movie_lists(migrated)
            return migrated
        return data
    return {}

def _save_all_movie_lists(data: dict) -> None:
    """Save the entire movie lists file (all users)."""
    with open(LISTS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def load_movie_lists(user_id: str = None) -> dict:
    """Load movie lists for a specific user."""
    all_data = _load_all_movie_lists()
    if user_id and user_id in all_data:
        return all_data[user_id]
    if user_id:
        return {"watchlist": [], "completed": [], "ongoing": []}
    # Fallback for unauthenticated: return empty
    return {"watchlist": [], "completed": [], "ongoing": []}

def save_movie_lists(data: dict, user_id: str = None) -> None:
    """Save movie lists for a specific user."""
    if not user_id:
        return  # Don't save if no user
    all_data = _load_all_movie_lists()
    all_data[user_id] = data
    _save_all_movie_lists(all_data)

# Initialize the lists file if it doesn't exist
if not os.path.exists(LISTS_PATH):
    _save_all_movie_lists({})

app = FastAPI(title="CineMind AI Backend")

# Setup CORS for React frontend connection
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Import and include Authentication Router
try:
    from backend.auth import router as auth_router
except ImportError:
    from auth import router as auth_router

try:
    from backend.auth import get_user_id_from_token
except ImportError:
    from auth import get_user_id_from_token

app.include_router(auth_router)


llm = ChatGroq(
    temperature=0,
    groq_api_key=os.getenv("GROQ_API_KEY"),
    # gpt-oss-120b supports native function/tool calling via the Groq API.
    # We use create_tool_calling_agent which passes tools as structured API definitions
    # instead of plain-text ReAct format — exactly what this model expects.
    model_name="openai/gpt-oss-120b",
)

DB_PATH = "C:\\Users\\Admin\\Documents\\AIchatbotproject\\agent\\movies.db"

# FAISS vector store initialization for RAG semantic search
FAISS_INDEX_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "../agent/movie_faiss_index"))
embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
vectorstore = FAISS.load_local(FAISS_INDEX_PATH, embeddings, allow_dangerous_deserialization=True)
@tool
def semantic_movie_search(query: str) -> str:
    """Use this tool to find movies based on plot descriptions, story themes, genres, emotional vibes, or semantic concepts.
    Input MUST be a natural language description (e.g. 'movies about time travel in space' or 'mind bending sci fi thriller').
    For recommendations, automatically uses the user's saved movies as taste context,
    excludes those saved titles, quality-filters by rating and vote count, and returns
    one new best match with its year, rating, popularity, and overview.
    """
    try:
        saved_titles = {
            movie["title"].strip().lower()
            for movies in load_movie_lists(_current_chat_user_id).values()
            for movie in movies
            if movie.get("title")
        }
        saved_context = ", ".join(sorted(saved_titles))
        personalized_query = query.strip()
        if saved_context:
            personalized_query += (
                f". The user has saved and enjoys: {saved_context}. "
                "Recommend a different movie with a similar style and themes."
            )

        # Retrieve candidates locally, then return one high-confidence match.
        # This prevents an obscure semantic match from becoming a recommendation.
        docs = vectorstore.similarity_search(personalized_query, k=10)
        if not docs:
            return "No semantic matches found in database."

        candidate_titles = [
            str(doc.metadata.get("title", "")).strip()
            for doc in docs
            if str(doc.metadata.get("title", "")).strip().lower() not in saved_titles
        ]
        if not candidate_titles:
            return "No unseen semantic matches found in database."

        placeholders = ", ".join("?" for _ in candidate_titles)
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        # Determine available columns dynamically to avoid crashing on schema differences
        cursor.execute("PRAGMA table_info(movies)")
        available_cols = {row[1] for row in cursor.fetchall()}
        has_vote_count = "vote_count" in available_cols
        select_cols = "title, release_date, vote_average" + (", vote_count" if has_vote_count else "") + ", popularity"

        cursor.execute(
            f"""SELECT {select_cols}
                FROM movies
                WHERE LOWER(title) IN ({placeholders})""",
            [title.lower() for title in candidate_titles],
        )
        rows = cursor.fetchall()
        conn.close()

        # Build metadata dict; handle schema with or without vote_count
        metadata = {}
        for row in rows:
            if has_vote_count:
                # row: title, release_date, vote_average, vote_count, popularity
                metadata[row[0].lower()] = {"title": row[0], "release_date": row[1], "vote_average": row[2], "vote_count": row[3], "popularity": row[4]}
            else:
                # row: title, release_date, vote_average, popularity
                metadata[row[0].lower()] = {"title": row[0], "release_date": row[1], "vote_average": row[2], "vote_count": None, "popularity": row[3]}

        for doc in docs:
            title = str(doc.metadata.get("title", "")).strip()
            movie = metadata.get(title.lower())
            if not movie or title.lower() in saved_titles:
                continue
            vote_average = float(movie["vote_average"] or 0)
            vote_count = int(movie["vote_count"] or 0) if movie["vote_count"] is not None else 999
            if vote_average >= 6.5 and vote_count >= 50:
                vc_str = f" ({vote_count} votes)" if movie["vote_count"] is not None else ""
                return (
                    f"{doc.page_content}\nRelease Date: {movie['release_date']}\n"
                    f"Rating: {vote_average} / 10{vc_str}\n"
                    f"Popularity: {movie['popularity']}"
                )
        return "No high-confidence unseen semantic matches found in database."
    except Exception as e:
        return f"Semantic Search Error: {str(e)}"

def fetch_wikipedia_poster(movie_title: str) -> Optional[str]:
    try:
        clean_title = movie_title.strip()
        query_str = urllib.parse.quote(f"{clean_title} film")
        search_url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={query_str}&format=json"
        
        req = urllib.request.Request(search_url, headers={'User-Agent': 'CineMindAI/1.0 (movie chatbot)'})
        res = urllib.request.urlopen(req, timeout=5)
        search_data = json.loads(res.read().decode())
        
        results = search_data.get('query', {}).get('search', [])
        if not results:
            return None
        
        top_title = urllib.parse.quote(results[0]['title'])
        summary_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{top_title}"
        req2 = urllib.request.Request(summary_url, headers={'User-Agent': 'CineMindAI/1.0 (movie chatbot)'})
        res2 = urllib.request.urlopen(req2, timeout=5)
        summary_data = json.loads(res2.read().decode())
        
        return summary_data.get('thumbnail', {}).get('source')
    except Exception:
        return None

@tool
def get_movie_cover_poster(movie_title: str) -> str:
    """FETCHES REAL MOVIE POSTER IMAGE URL.
    Input MUST be strictly the single movie title (e.g. 'Memento').
    """
    clean_title = movie_title.strip().strip('"').strip("'")
    
    # 1. Check Local SQLite Database first
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT poster_path FROM movies WHERE title LIKE ? LIMIT 1", (f"%{clean_title}%",))
        row = cursor.fetchone()
        conn.close()
        
        if row and row[0]:
            p_path = str(row[0]).strip()
            if p_path.startswith("http"):
                return p_path
            elif p_path.startswith("/"):
                return f"https://image.tmdb.org/t/p/w500{p_path}"
    except Exception:
        pass

    encoded_title = urllib.parse.quote(clean_title)
    return f"https://placehold.co/500x750/111/fff?text={encoded_title}"

def get_trailer_url(movie_title: str) -> Optional[str]:
    """Helper to fetch YouTube trailer URL."""
    try:
        search_keyword = urllib.parse.quote(f"{movie_title} trailer Rotten Tomatoes")
        search_url = f"https://www.youtube.com/results?search_query={search_keyword}"
        req = urllib.request.Request(
            search_url, 
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
        )
        html_content = urllib.request.urlopen(req, timeout=5).read().decode('utf-8', errors='ignore')
        video_ids = re.findall(r'"videoId":"([a-zA-Z0-9_-]{11})"', html_content)
        if video_ids:
            return f"https://www.youtube.com/watch?v={video_ids[0]}"
    except Exception:
        pass
    return None

# Define tools

@tool
def query_movie_database(sql_query: str) -> str:
    """
    Executes a read-only SQL query against the local SQLite movie database 
    to fetch data like titles, ratings, genres, release dates, or revenues.
    Input must be a valid, standard SQLite query string.

    Available columns: id, title, genres, original_language, overview,
    release_date, vote_average, popularity, poster_path.
    IMPORTANT: Do NOT use vote_count -- it does not exist in the schema.

    For a simple genre recommendation, return one reliable choice with a query
    filtered by genre and vote_average >= 7.0, ordered by
    vote_average DESC, popularity DESC, and LIMIT 1.
    """
    sql_query = sql_query.strip()
    if sql_query.startswith("```"):
        sql_query = sql_query.lstrip("`").strip()
        if sql_query.lower().startswith("sql"):
            sql_query = sql_query[3:].strip()
        if sql_query.endswith("```"):
            sql_query = sql_query.rstrip("`").strip()

    # Sanitize ALL Unicode quote variants → standard ASCII quotes
    # Covers curly, smart, fullwidth, guillemets, primes, etc.
    sql_query = re.sub(r'[\u201c\u201d\u201e\u201f\u2033\u2036\u275d\u275e\uff02\u301d\u301e\u301f]', '"', sql_query)
    sql_query = re.sub(r'[\u2018\u2019\u201a\u201b\u2032\u2035\u275b\u275c\uff07]', "'", sql_query)
    print(f"[DEBUG SQL] {sql_query}")



    forbidden_keywords = ["DROP", "DELETE", "UPDATE", "INSERT", "ALTER"]
    if any(keyword in sql_query.upper() for keyword in forbidden_keywords):
        return "Error: You are only allowed to read data using SELECT queries."
        
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(sql_query)
        results = cursor.fetchall()
        column_names = [description[0] for description in cursor.description]
        conn.close()
        
        if not results:
            return "No movies found matching that query."
            
        formatted_results = []
        for row in results[:5]:
            row_dict = dict(zip(column_names, row))
            # Resolve poster URL from poster_path (no network calls for speed)
            poster_path = row_dict.get('poster_path')
            if poster_path and isinstance(poster_path, str) and poster_path.strip() and poster_path != 'None':
                if not poster_path.startswith('http'):
                    row_dict['poster_url'] = f"https://image.tmdb.org/t/p/w500{'' if poster_path.startswith('/') else '/'}{poster_path}"
                else:
                    row_dict['poster_url'] = poster_path
            formatted_results.append(row_dict)
            
        return json.dumps(formatted_results, ensure_ascii=False)
        
    except Exception as e:
        return f"SQL Error: {str(e)}"

@tool
def search_youtube_trailer(movie_title: str) -> str:
    """FETCHES YOUTUBE EMBED TRAILER LINK.
    Input MUST be strictly the single movie title (e.g. 'Memento').
    """
    try:
        clean_title = movie_title.strip().strip('"').strip("'")
        query = urllib.parse.quote(f"{clean_title} official trailer")
        search_url = f"https://www.youtube.com/results?search_query={query}"
        
        req = urllib.request.Request(search_url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
        html = urllib.request.urlopen(req, timeout=5).read().decode('utf-8')
        
        video_ids = re.findall(r'"videoId":"([a-zA-Z0-9_-]{11})"', html)
        if video_ids:
            return f"https://www.youtube.com/embed/{video_ids[0]}"
    except Exception:
        pass
        
    return "https://www.youtube.com/embed/dQw4w9WgXcQ"

# Thread-local-like user context for agent tools
_current_chat_user_id: str | None = None

@tool
def manage_movie_list(action_string: str) -> str:
    """
    Manages the user's personal movie lists (watchlist, completed, ongoing).
    
    Input format: "action|list_name|movie_title"
    
    Actions:
    - add: Add a movie to a list. Example: "add|watchlist|Inception"
    - remove: Remove a movie from a list. Example: "remove|completed|The Matrix"
    - move: Move a movie from one list to another. Format: "move|source_list>target_list|movie_title". Example: "move|watchlist>completed|Inception"
    - view: View all movies in a specific list. Example: "view|watchlist|"
    - view_all: View all lists. Example: "view_all||"
    - search_all: Search for a movie across ALL lists (case-insensitive). Use this to find which list a movie is in. Example: "search_all||conjuring 2"
    
    Valid list names: watchlist, completed, ongoing
    All movie title matching is CASE-INSENSITIVE (e.g. 'conjuring 2' will match 'Conjuring 2').
    """
    try:
        parts = action_string.split("|")
        if len(parts) < 3:
            return "Error: Input must be in format 'action|list_name|movie_title'"
        
        action = parts[0].strip().lower()
        list_name = parts[1].strip().lower()
        movie_title = parts[2].strip()
        
        lists = load_movie_lists(_current_chat_user_id)
        valid_lists = ["watchlist", "completed", "ongoing"]
        
        if action == "search_all":
            found_in = []
            for ln in ["watchlist", "completed", "ongoing"]:
                for m in lists[ln]:
                    if m["title"].lower() == movie_title.lower():
                        found_in.append(f"'{m['title']}' is in your **{ln}**")
            if found_in:
                return " | ".join(found_in)
            return f"'{movie_title}' was not found in any of your lists (watchlist, completed, ongoing)."

        elif action == "add":
            if list_name not in valid_lists:
                return f"Error: Invalid list name '{list_name}'. Must be one of: {', '.join(valid_lists)}"
            
            # Check if movie already exists in this list
            existing = [m for m in lists[list_name] if m["title"].lower() == movie_title.lower()]
            if existing:
                return f"'{movie_title}' is already in your {list_name}."
            
            movie_entry = {
                "title": movie_title,
                "added_at": __import__('datetime').datetime.now().isoformat()
            }
            lists[list_name].append(movie_entry)
            save_movie_lists(lists, _current_chat_user_id)
            return f"Successfully added '{movie_title}' to your {list_name}! 🎬"
        
        elif action == "remove":
            if list_name not in valid_lists:
                return f"Error: Invalid list name '{list_name}'. Must be one of: {', '.join(valid_lists)}"
            
            original_len = len(lists[list_name])
            lists[list_name] = [m for m in lists[list_name] if m["title"].lower() != movie_title.lower()]
            
            if len(lists[list_name]) == original_len:
                return f"'{movie_title}' was not found in your {list_name}."
            
            save_movie_lists(lists, _current_chat_user_id)
            return f"Successfully removed '{movie_title}' from your {list_name}."
        
        elif action == "move":
            if ">" not in list_name:
                return "Error: For move action, list_name must be 'source_list>target_list'"
            
            source, target = list_name.split(">")
            source = source.strip()
            target = target.strip()
            
            if source not in valid_lists or target not in valid_lists:
                return f"Error: Both lists must be one of: {', '.join(valid_lists)}"
            
            movie_to_move = None
            for m in lists[source]:
                if m["title"].lower() == movie_title.lower():
                    movie_to_move = m
                    break
            
            if not movie_to_move:
                return f"'{movie_title}' was not found in your {source}."
            
            lists[source] = [m for m in lists[source] if m["title"].lower() != movie_title.lower()]
            
            existing_in_target = [m for m in lists[target] if m["title"].lower() == movie_title.lower()]
            if not existing_in_target:
                lists[target].append(movie_to_move)
            
            save_movie_lists(lists, _current_chat_user_id)
            return f"Successfully moved '{movie_title}' from {source} to {target}! 🎬"
        
        elif action == "view":
            if list_name not in valid_lists:
                return f"Error: Invalid list name '{list_name}'. Must be one of: {', '.join(valid_lists)}"
            
            if not lists[list_name]:
                return f"Your {list_name} is empty."
            
            result = f"Your {list_name} ({len(lists[list_name])} movies):\n"
            for i, m in enumerate(lists[list_name], 1):
                result += f"{i}. {m['title']}\n"
            return result
        
        elif action == "view_all":
            result = "Your Movie Lists:\n\n"
            for ln in valid_lists:
                result += f"📋 {ln.capitalize()} ({len(lists[ln])} movies):\n"
                if lists[ln]:
                    for i, m in enumerate(lists[ln], 1):
                        result += f"  {i}. {m['title']}\n"
                else:
                    result += "  (empty)\n"
                result += "\n"
            return result
        
        else:
            return f"Error: Unknown action '{action}'. Must be one of: add, remove, move, view, view_all, search_all"
    
    except Exception as e:
        return f"Error managing movie list: {str(e)}"

@tool
def search_wikipedia(query: str) -> str:
    """
    Searches Wikipedia for detailed information about movies, directors, actors, 
    filmography, production history, box office records, or plot summaries.
    Input should be a clear search query, e.g. "Christopher Nolan filmography" or "Inception film plot".
    """
    try:
        query_str = query.strip()
        search_url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={urllib.parse.quote(query_str)}&format=json"
        req = urllib.request.Request(search_url, headers={'User-Agent': 'CineMindAI/1.0 (movie chatbot)'})
        res = urllib.request.urlopen(req, timeout=5)
        search_data = json.loads(res.read().decode())
        
        results = search_data.get('query', {}).get('search', [])
        if not results:
            return f"No Wikipedia pages found for query: '{query_str}'"
        
        top_title = results[0]['title']
        summary_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(top_title)}"
        req2 = urllib.request.Request(summary_url, headers={'User-Agent': 'CineMindAI/1.0 (movie chatbot)'})
        res2 = urllib.request.urlopen(req2, timeout=5)
        summary_data = json.loads(res2.read().decode())
        
        extract = summary_data.get('extract', '')
        page_url = summary_data.get('content_urls', {}).get('desktop', {}).get('page', '')
        thumbnail_url = summary_data.get('thumbnail', {}).get('source', '')
        
        if len(extract) > 800:
            extract = extract[:800] + "..."
        output = f"Wikipedia Article: {top_title}\n\n{extract}"
        if thumbnail_url:
            output += f"\nPoster Cover Image: {thumbnail_url}"
        return output
    except Exception as e:
        return f"Wikipedia Search Error: {str(e)}"

from langchain_tavily import TavilySearch
@tool
def search_web(query: str) -> str:
    """Performs a live web search using Tavily. Input should be a search query string."""
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        return "TAVILY_API_KEY missing."
    
    from tavily import TavilyClient
    client = TavilyClient(api_key=api_key)
    # Keep fallback behavior aligned with a one-movie suggestion: the agent
    # should not receive a batch of candidates to enrich.
    res = client.search(query=query.strip(), max_results=1)
    
    clean_snippets = []
    for r in res.get('results', []):
        clean_snippets.append(f"- Title: {r.get('title')}\n  Content: {r.get('content')}")
    
    return (
        "WEB SEARCH COMPLETE. Found Movies:\n\n" + 
        "\n".join(clean_snippets) + 
        "\n\nNEXT REQUIRED STEPS:\n"
        "1. Call 'get_movie_media_bundle' with the selected movie title.\n"
        "2. Write Final Answer."
    )

@tool
def get_streaming_platforms(movie_title: str) -> str:
    """FETCHES REAL STREAMING PLATFORMS WHERE MOVIE IS AVAILABLE.
    Input MUST be strictly the single movie title (e.g. 'Meg 2: The Trench').
    """
    clean_title = movie_title.strip().strip('"').strip("'")
    api_key = os.getenv("TAVILY_API_KEY")
    if api_key:
        try:
            from tavily import TavilyClient
            client = TavilyClient(api_key=api_key)
            res = client.search(query=f"where to watch {clean_title} streaming platforms", max_results=3)
            snippets = [r.get('content', '') for r in res.get('results', [])]
            combined = " ".join(snippets)
            
            platforms = ["Netflix", "HBO Max", "Max", "Amazon Prime Video", "Prime Video", "Disney+", "Hulu", "Apple TV", "Peacock", "Paramount+", "YouTube TV", "Starz", "Vudu"]
            found = []
            for p in platforms:
                if re.search(r'\b' + re.escape(p) + r'\b', combined, re.IGNORECASE):
                    if p == "Max" and "HBO Max" in found:
                        continue
                    if p == "Prime Video" and "Amazon Prime Video" in found:
                        continue
                    found.append(p)
            
            if found:
                return ", ".join(found)
            elif combined:
                return "Amazon Prime Video, Apple TV, Vudu (Rent/Buy)"
        except Exception:
            pass
            
    return "Amazon Prime Video, Apple TV, Vudu"

def _fetch_single_movie_media(movie_title: str) -> dict:
    """Helper function to fetch poster, trailer, and streaming info in parallel for 1 movie."""
    clean_title = movie_title.strip().strip('"').strip("'")
    with ThreadPoolExecutor(max_workers=3) as executor:
        f_poster = executor.submit(get_movie_cover_poster.func, clean_title)
        f_trailer = executor.submit(search_youtube_trailer.func, clean_title)
        f_streaming = executor.submit(get_streaming_platforms.func, clean_title)
        
        poster = f_poster.result()
        trailer = f_trailer.result()
        streaming = f_streaming.result()

    return {
        "title": clean_title,
        "poster_url": poster,
        "trailer_url": trailer,
        "streaming_platforms": streaming
    }

@tool
def get_movie_media_bundle(movie_titles: str) -> str:
    """FETCHES POSTER URLS, YOUTUBE TRAILERS, AND STREAMING PLATFORMS FOR ONE OR MORE MOVIES SIMULTANEOUSLY IN PARALLEL.
    Input MUST be a single movie title or a comma-separated list of movie titles, e.g. "Inception" or "Inception, Memento, Interstellar".
    """
    if not movie_titles or not movie_titles.strip():
        return "Error: No movie titles provided."

    raw_input = movie_titles.strip()
    titles = []

    # Parse JSON array if LLM outputted JSON
    if raw_input.startswith("[") and raw_input.endswith("]"):
        try:
            parsed = json.loads(raw_input)
            if isinstance(parsed, list):
                titles = [str(t).strip().strip('"').strip("'") for t in parsed if t]
        except Exception:
            pass

    if not titles:
        # Split by comma or newline
        titles = [t.strip().strip('"').strip("'") for t in re.split(r'[,;\n]', raw_input) if t.strip()]

    if not titles:
        return "Error: Could not parse movie titles."

    results = []
    # Run all titles in parallel threads
    with ThreadPoolExecutor(max_workers=min(12, len(titles) * 3)) as executor:
        future_map = {executor.submit(_fetch_single_movie_media, title): title for title in titles}
        for future in as_completed(future_map):
            try:
                res = future.result()
                results.append(res)
            except Exception as e:
                t = future_map[future]
                results.append({
                    "title": t,
                    "poster_url": f"https://placehold.co/500x750/111/fff?text={urllib.parse.quote(t)}",
                    "trailer_url": "https://www.youtube.com/embed/dQw4w9WgXcQ",
                    "streaming_platforms": "Amazon Prime Video, Apple TV"
                })

    # Preserve requested title ordering
    order_map = {t.lower(): i for i, t in enumerate(titles)}
    results.sort(key=lambda x: order_map.get(x["title"].lower(), 999))

    return json.dumps(results, ensure_ascii=False, indent=2)

my_tools = [query_movie_database, semantic_movie_search, get_movie_media_bundle, manage_movie_list, search_wikipedia, search_web, get_movie_cover_poster, search_youtube_trailer, get_streaming_platforms]

# ---------------------------------------------------------------------------
# Native tool-calling agent (replaces text-based ReAct agent).
# gpt-oss-120b supports Groq's function-calling API — tools are passed as
# structured JSON definitions, not as plain text inside the prompt.
# This eliminates all output-parsing errors and is far more reliable.
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are CineMind AI, a helpful AI Movie Assistant.

### DATABASE SCHEMA ('movies' table):
- id, title, genres, original_language, overview, release_date, vote_average, revenue, popularity, poster_path
- NOTE: The 'vote_count' column does NOT exist. Never use it in SQL queries.

CURRENT DATE & TIME (IST): {current_datetime}
For queries about today's date/time/day — use the value above. Do NOT search the web.

USER'S SAVED MOVIES (Do NOT recommend these):
{user_movie_lists}

STRICT RULES FOR RECOMMENDATIONS:
1. Default to exactly 1 movie unless the user explicitly specifies a number.
2. NEVER recommend a movie already in USER'S SAVED MOVIES.
3. For a plain genre/category request with no plot, mood, theme, or "similar to" context (for example, "suggest me a good action movie"), use `query_movie_database` as the only discovery tool. Request exactly one quality movie: filter `vote_average >= 7.0` (do NOT use vote_count — that column does not exist), exclude titles in USER'S SAVED MOVIES, sort by `vote_average DESC, popularity DESC`, and use `LIMIT 1`. Then call `get_movie_media_bundle` once with that title and answer.
4. Use `semantic_movie_search` only when the user gives descriptive context: a plot, story element, theme, mood/vibe, setting, or a request like "something similar to John Wick." It returns one unseen, quality-filtered match based on the user's saved movies. Then call `get_movie_media_bundle` once with that title and answer.
5. For every single-movie request, make exactly one discovery call (`query_movie_database` OR `semantic_movie_search`) and exactly one media-bundle call. Do not call comparison searches, broad SQL rankings, `search_web`, or `search_wikipedia`.
6. For exact title lookups or non-recommendation SQL metadata (ratings, year, revenue) → use `query_movie_database`.
7. If the selected discovery tool finds no result → reply that no matching movie was found in the database. Do NOT call `search_web` or any other tool.

STRICT RULES FOR MEDIA:
1. For a default single-movie suggestion, call `get_movie_media_bundle` ONCE with only the selected movie title. If the user explicitly asks for multiple movies, call it once with only those requested titles comma-separated.
2. NEVER call poster/trailer/streaming tools individually — always use the bundle.
3. Use the overview from `query_movie_database` or `semantic_movie_search`. If missing, call `search_wikipedia`.

RESPONSE FORMAT — use this EXACT structure for each movie:

![Movie Title](poster_url)
**[Movie Title]**
- **Year**: Release Year
- **Rating**: Vote Average / 10
- **Popularity**: Popularity score
- **Trailer**: trailer_url
- **Streaming On**: Streaming Platforms
- **Overview**: 2-sentence plot overview.

---"""

prompt = ChatPromptTemplate.from_messages([
    ("system", SYSTEM_PROMPT),
    ("human", "Chat History:\n{chat_history}\n\nUser: {input}"),
    MessagesPlaceholder(variable_name="agent_scratchpad"),
])

agent = create_tool_calling_agent(llm, my_tools, prompt)
agent_executor = AgentExecutor(
    agent=agent,
    tools=my_tools,
    verbose=True,
    max_iterations=12,
    handle_parsing_errors=True,
)

# Simple genre requests use the same AgentExecutor flow, but its toolset is
# intentionally restricted. This makes SQL-first routing deterministic and
# avoids spending time on an unnecessary semantic lookup.
genre_recommendation_tools = [query_movie_database, get_movie_media_bundle]
genre_recommendation_agent = create_tool_calling_agent(
    llm, genre_recommendation_tools, prompt
)
genre_recommendation_executor = AgentExecutor(
    agent=genre_recommendation_agent,
    tools=genre_recommendation_tools,
    verbose=True,
    max_iterations=4,
    handle_parsing_errors=True,
)

class ChatMessage(BaseModel):
    sender: str
    text: str

class ChatRequest(BaseModel):
    message: str
    history: Optional[list[ChatMessage]] = []

class ChatResponse(BaseModel):
    reply: str

class MovieListItem(BaseModel):
    title: str

class MoveMovieRequest(BaseModel):
    title: str
    target_list: str


def _resolve_title_in_lists(movie_title: str, user_id: str = None) -> dict:
    """Find a movie (case-insensitive) across all lists. Returns {list_name: canonical_title}."""
    lists = load_movie_lists(user_id)
    found = {}
    for ln in ["watchlist", "completed", "ongoing"]:
        for m in lists[ln]:
            if m["title"].lower() == movie_title.lower():
                found[ln] = m["title"]
    return found


# Pronoun words that indicate the user means "the last mentioned movie" not a literal title
_CONTEXT_PRONOUNS = frozenset([
    "it", "that", "this", "the movie", "that movie", "this movie",
    "that one", "this one", "the one above", "the one", "it above",
    "the film", "that film", "this film"
])


def _extract_last_ai_movie(history: list) -> Optional[str]:
    """Scan chat history backwards for the last bold movie title in an AI message."""
    for item in reversed(history):
        if item.sender != "user":
            # Bold title pattern: **Movie Title** (used in agent response format)
            matches = re.findall(r'\*\*([^*\n]{2,60})\*\*', item.text)
            if matches:
                # Return the first bold match that looks like a title (not a label like "Year:")
                for m in matches:
                    cleaned = m.strip().rstrip(':')
                    if cleaned and not cleaned.lower().startswith(("year", "rating", "popularity", "trailer", "streaming", "overview")):
                        return cleaned
            # Also check ![Title](url) image pattern from agent responses
            img_match = re.search(r'!\[([^\]]{2,60})\]', item.text)
            if img_match:
                return img_match.group(1).strip()
    return None


def _fast_path_list_handler(message: str, history: list, user_id: str = None) -> Optional[str]:
    """
    Instantly handle simple list operations (add/remove/move/view) without invoking the LLM.
    Returns a reply string if handled, or None to fall through to the agent.
    """
    import datetime
    msg_lower = message.lower()
    lists = load_movie_lists(user_id)
    valid_lists = ["watchlist", "completed", "ongoing"]
    list_aliases = {
        "watch list": "watchlist", "watch-list": "watchlist",
        "complete": "completed", "finished": "completed", "watched": "completed",
        "on going": "ongoing", "on-going": "ongoing", "currently watching": "ongoing"
    }

    def normalize_list(s):
        s = s.strip().lower()
        for alias, canonical in list_aliases.items():
            if alias in s:
                return canonical
        for vl in valid_lists:
            if vl in s:
                return vl
        return None

    # --- ADD ---
    add_match = re.search(
        r'add\s+["\']?(.+?)["\']?\s+(?:to|in)\s+(?:my\s+)?([\w\s\-]+?)(?:\s+list)?\s*$',
        msg_lower
    )
    if add_match:
        raw_title = add_match.group(1).strip()
        list_name = normalize_list(add_match.group(2))
        if list_name:
            # If the captured title is a pronoun ("it", "that", etc.) resolve
            # the actual movie from the most recent AI message in history.
            if raw_title in _CONTEXT_PRONOUNS:
                resolved = _extract_last_ai_movie(history)
                if resolved:
                    raw_title = resolved.lower()
                    # Fall through to agent if we still can't resolve
                else:
                    return None  # Let the LLM handle it with full context
            # Resolve canonical title from database or history
            title = raw_title.title()  # Basic title-case as fallback
            existing = [m for m in lists[list_name] if m["title"].lower() == raw_title.lower()]
            if existing:
                return f"'{existing[0]['title']}' is already in your {list_name}."
            entry = {"title": title, "added_at": datetime.datetime.now().isoformat()}
            lists[list_name].append(entry)
            save_movie_lists(lists, user_id)
            return f"✅ The movie **'{title}'** has been successfully added to your **{list_name}**!"

    # --- REMOVE / DELETE ---
    remove_match = re.search(
        r'(?:remove|delete)\s+["\']?(.+?)["\']?\s+(?:from|out of)\s+(?:my\s+)?([\w\s\-]+?)(?:\s+list)?\s*$',
        msg_lower
    )
    if remove_match:
        raw_title = remove_match.group(1).strip()
        list_name = normalize_list(remove_match.group(2))
        if list_name:
            original_len = len(lists[list_name])
            removed_title = next((m["title"] for m in lists[list_name] if m["title"].lower() == raw_title), None)
            lists[list_name] = [m for m in lists[list_name] if m["title"].lower() != raw_title]
            if len(lists[list_name]) == original_len:
                # Try all lists
                found = _resolve_title_in_lists(raw_title, user_id)
                if found:
                    other = list(found.items())
                    return f"'{raw_title.title()}' was not found in your {list_name}, but it is in your **{other[0][0]}**. Did you mean to remove it from there?"
                return f"'{raw_title.title()}' was not found in any of your lists."
            save_movie_lists(lists, user_id)
            return f"✅ **'{removed_title}'** has been successfully removed from your **{list_name}**!"

    # --- MOVE ---
    move_match = re.search(
        r'move\s+(?:it|["\']?(.+?)["\']?)\s+(?:to|into)\s+(?:my\s+)?([\w\s\-]+?)(?:\s+list)?\s*$',
        msg_lower
    )
    if move_match:
        raw_title = (move_match.group(1) or "").strip()
        target = normalize_list(move_match.group(2))
        if target:
            # If title not given, infer from history
            if not raw_title:
                for h in reversed(history):
                    t = re.search(r"'(.+?)'", h.text)
                    if t:
                        raw_title = t.group(1).lower()
                        break
            if raw_title:
                found = _resolve_title_in_lists(raw_title, user_id)
                if not found:
                    return f"'{raw_title.title()}' was not found in any of your lists."
                source = list(found.keys())[0]
                canonical = found[source]
                if source == target:
                    return f"'{canonical}' is already in your {target}."
                movie_obj = next(m for m in lists[source] if m["title"].lower() == raw_title)
                lists[source] = [m for m in lists[source] if m["title"].lower() != raw_title]
                if not any(m["title"].lower() == raw_title for m in lists[target]):
                    lists[target].append(movie_obj)
                save_movie_lists(lists, user_id)
                return f"✅ **'{canonical}'** has been moved from **{source}** → **{target}**!"

    # --- EMPTY / CLEAR A LIST ---
    empty_match = re.search(
        r'(?:empty|clear|wipe|purge|clean)(?:\s+(?:out|up))?\s+(?:my\s+)?([^\s][\w\s\-]+?)(?:\s+list)?\s*(?:also|too|please)?\s*$',
        msg_lower
    )
    if empty_match:
        list_name = normalize_list(empty_match.group(1))
        if list_name:
            count = len(lists[list_name])
            if count == 0:
                return f"Your **{list_name}** is already empty."
            lists[list_name] = []
            save_movie_lists(lists, user_id)
            return f"✅ Your **{list_name}** has been cleared ({count} movie{'s' if count != 1 else ''} removed)."

    # --- REMOVE FROM UNSPECIFIED "MY LIST" (search all lists) ---
    remove_any_match = re.search(
        r'(?:remove|delete)\s+["\']?(.+?)["\']?\s+(?:from|out of)\s+(?:my\s+)?(?:list|lists)\s*$',
        msg_lower
    )
    if remove_any_match:
        raw_title = remove_any_match.group(1).strip()
        found = _resolve_title_in_lists(raw_title, user_id)
        if not found:
            return f"'{raw_title.title()}' was not found in any of your lists."
        removed_from = []
        for ln, canonical in found.items():
            lists[ln] = [m for m in lists[ln] if m["title"].lower() != raw_title]
            removed_from.append(f"**{ln}**")
        save_movie_lists(lists, user_id)
        return f"✅ **'{list(found.values())[0]}'** has been removed from {' and '.join(removed_from)}!"

    # --- VIEW ALL LISTS ---
    if re.search(r'(?:show|view|display|what(?:\'s| is)(?: in)?)\s+(?:all\s+)?(?:my\s+)?(?:lists?|movies?)\s*$', msg_lower) or \
       re.search(r'(?:my\s+)?(?:lists?|watchlist|ongoing|completed)\s*$', msg_lower) and 'show' in msg_lower:
        result = "Here are your movie lists:\n\n"
        for ln in ["watchlist", "completed", "ongoing"]:
            result += f"**{ln.capitalize()}** ({len(lists[ln])} movies):\n"
            if lists[ln]:
                for i, m in enumerate(lists[ln], 1):
                    result += f"  {i}. {m['title']}\n"
            else:
                result += "  *(empty)*\n"
            result += "\n"
        return result.strip()

    # --- VIEW A SPECIFIC LIST ---
    view_specific = re.search(r'(?:show|view|what(?:\'s| is)(?: in)?)\s+(?:my\s+)?([a-z]+(?:list|watching)?)\s*$', msg_lower)
    if view_specific:
        list_name = normalize_list(view_specific.group(1))
        if list_name:
            if not lists[list_name]:
                return f"Your **{list_name}** is empty."
            result = f"**Your {list_name}** ({len(lists[list_name])} movies):\n"
            for i, m in enumerate(lists[list_name], 1):
                result += f"  {i}. {m['title']}\n"
            return result.strip()

    # --- IS X IN MY LIST? ---
    is_list_in_check = re.search(r'is\s+(.+?)\s+in\s+(?:my\s+)?(?:list|([a-z]+list))', msg_lower)
    if is_list_in_check:
        raw_title = is_list_in_check.group(1).strip()
        found = _resolve_title_in_lists(raw_title, user_id)
        if found:
            parts = [f"**'{v}'** is in your **{k}**" for k, v in found.items()]
            return "Yes! " + " and ".join(parts) + "."
        return f"No, **'{raw_title.title()}'** is not in any of your lists (watchlist, completed, ongoing)."

    return None


def _is_plain_genre_recommendation(message: str) -> bool:
    """Route a genre-only suggestion to the SQL-only agent chain."""
    text = message.lower().strip()
    asks_for_suggestion = bool(re.search(
        r'\b(?:suggest|recommend)\b|\b(?:give|show|find)\s+(?:me\s+)?(?:a\s+)?(?:good|great|best)\b|\bwhat(?:\'s|\s+is)\s+(?:a\s+)?(?:good|great|best)\b',
        text,
    ))
    descriptive_context = bool(re.search(
        r'\b(?:similar to|like\s+\w+|about|where|set in|vibe|mood|theme|story|plot|character|with)\b',
        text,
    ))
    return asks_for_suggestion and not descriptive_context


@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest, authorization: Optional[str] = Header(None)):
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    try:
        msg = request.message.strip()
        user_id = get_user_id_from_token(authorization)

        # ====== FAST-PATH: Instant list operations without LLM ======
        fast_reply = _fast_path_list_handler(msg, request.history or [], user_id)
        if fast_reply:
            return ChatResponse(reply=fast_reply)
        # ====== END FAST-PATH ======

        # Format recent conversation history for memory context
        formatted_history = ""
        if request.history:
            for msg_item in request.history[-10:]:
                role = "User" if msg_item.sender == "user" else "Assistant"
                # Strip out excess newlines for concise history context
                clean_text = msg_item.text.replace("\n", " ")
                if len(clean_text) > 300:
                    clean_text = clean_text[:300] + "..."
                formatted_history += f"{role}: {clean_text}\n"
        
        if not formatted_history.strip():
            formatted_history = "None (this is the start of the conversation)."

        # Inject real-time IST date so the agent never needs to web-search for it
        from datetime import datetime, timezone, timedelta
        ist = timezone(timedelta(hours=5, minutes=30))
        current_dt = datetime.now(ist).strftime("%A, %d %B %Y, %I:%M %p IST")

        # Get user's saved movies to prevent recommending them
        user_lists_data = load_movie_lists(user_id)
        saved_titles = set()
        for lst in user_lists_data.values():
            for m in lst:
                saved_titles.add(m["title"])
        saved_movies_str = ", ".join(saved_titles) if saved_titles else "None"

        global _current_chat_user_id
        _current_chat_user_id = user_id

        # Genre-only suggestions stay in an execution chain, but only SQL and
        # media tools are available. Descriptive requests use the full agent.
        executor = (
            genre_recommendation_executor
            if _is_plain_genre_recommendation(msg)
            else agent_executor
        )
        response = executor.invoke({
            "input": request.message,
            "chat_history": formatted_history,
            "current_datetime": current_dt,
            "user_movie_lists": saved_movies_str
        })
        return ChatResponse(reply=response.get("output", "Sorry, I couldn't formulate a response."))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent Error: {str(e)}")

# ========== MOVIE LISTS REST API ==========

@app.get("/api/lists")
async def get_all_lists(authorization: Optional[str] = Header(None)):
    """Get all movie lists."""
    user_id = get_user_id_from_token(authorization)
    return load_movie_lists(user_id)

@app.get("/api/lists/{list_name}")
async def get_list(list_name: str, authorization: Optional[str] = Header(None)):
    """Get a specific movie list."""
    valid_lists = ["watchlist", "completed", "ongoing"]
    if list_name not in valid_lists:
        raise HTTPException(status_code=400, detail=f"Invalid list: {list_name}. Must be one of: {', '.join(valid_lists)}")
    user_id = get_user_id_from_token(authorization)
    lists = load_movie_lists(user_id)
    return {"list_name": list_name, "movies": lists[list_name]}

@app.post("/api/lists/{list_name}")
async def add_to_list(list_name: str, item: MovieListItem, authorization: Optional[str] = Header(None)):
    """Add a movie to a specific list."""
    valid_lists = ["watchlist", "completed", "ongoing"]
    if list_name not in valid_lists:
        raise HTTPException(status_code=400, detail=f"Invalid list: {list_name}")
    
    user_id = get_user_id_from_token(authorization)
    lists = load_movie_lists(user_id)
    
    # Check for duplicates
    existing = [m for m in lists[list_name] if m["title"].lower() == item.title.lower()]
    if existing:
        raise HTTPException(status_code=409, detail=f"'{item.title}' is already in your {list_name}.")
    
    import datetime
    movie_entry = {
        "title": item.title,
        "added_at": datetime.datetime.now().isoformat()
    }
    lists[list_name].append(movie_entry)
    save_movie_lists(lists, user_id)
    return {"message": f"Added '{item.title}' to {list_name}", "movie": movie_entry}

@app.delete("/api/lists/{list_name}/{movie_title}")
async def remove_from_list(list_name: str, movie_title: str, authorization: Optional[str] = Header(None)):
    """Remove a movie from a specific list."""
    valid_lists = ["watchlist", "completed", "ongoing"]
    if list_name not in valid_lists:
        raise HTTPException(status_code=400, detail=f"Invalid list: {list_name}")
    
    user_id = get_user_id_from_token(authorization)
    lists = load_movie_lists(user_id)
    decoded_title = urllib.parse.unquote(movie_title)
    original_len = len(lists[list_name])
    lists[list_name] = [m for m in lists[list_name] if m["title"].lower() != decoded_title.lower()]
    
    if len(lists[list_name]) == original_len:
        raise HTTPException(status_code=404, detail=f"'{decoded_title}' not found in {list_name}")
    
    save_movie_lists(lists, user_id)
    return {"message": f"Removed '{decoded_title}' from {list_name}"}

@app.put("/api/lists/{list_name}/move")
async def move_movie(list_name: str, req: MoveMovieRequest, authorization: Optional[str] = Header(None)):
    """Move a movie from one list to another."""
    valid_lists = ["watchlist", "completed", "ongoing"]
    if list_name not in valid_lists or req.target_list not in valid_lists:
        raise HTTPException(status_code=400, detail="Invalid list name")
    
    user_id = get_user_id_from_token(authorization)
    lists = load_movie_lists(user_id)
    
    movie_to_move = None
    for m in lists[list_name]:
        if m["title"].lower() == req.title.lower():
            movie_to_move = m
            break
    
    if not movie_to_move:
        raise HTTPException(status_code=404, detail=f"'{req.title}' not found in {list_name}")
    
    lists[list_name] = [m for m in lists[list_name] if m["title"].lower() != req.title.lower()]
    
    existing_in_target = [m for m in lists[req.target_list] if m["title"].lower() == req.title.lower()]
    if not existing_in_target:
        lists[req.target_list].append(movie_to_move)
    
    save_movie_lists(lists, user_id)
    return {"message": f"Moved '{req.title}' from {list_name} to {req.target_list}"}

@app.get("/api/recommendations")
async def get_recommendations(authorization: Optional[str] = Header(None)):
    import random
    user_id = get_user_id_from_token(authorization)
    lists = load_movie_lists(user_id)
    saved_titles = set()
    saved_movies_flat = []
    
    for lst_key in ["watchlist", "completed", "ongoing"]:
        for m in lists.get(lst_key, []):
            if m.get("title"):
                t = m["title"].strip()
                saved_titles.add(t.lower())
                saved_movies_flat.append(t)
            
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        def _format_movie(c):
            title = c[0]
            poster_path = c[1]
            if poster_path and str(poster_path).strip() and str(poster_path) != 'None':
                if not str(poster_path).startswith('http'):
                    poster_url = f"https://image.tmdb.org/t/p/w500{'' if str(poster_path).startswith('/') else '/'}{poster_path}"
                else:
                    poster_url = str(poster_path)
            else:
                encoded_title = urllib.parse.quote(title)
                poster_url = f"https://placehold.co/500x750/111/fff?text={encoded_title}"
                
            return {
                "title": title,
                "posterUrl": poster_url,
                "year": str(c[2])[:4] if c[2] else "",
                "rating": str(c[3]) if c[3] else "",
                "overview": str(c[4]) if c[4] else "",
                "popularity": str(c[5]) if c[5] else ""
            }

        excluded_titles = set(saved_titles)
        sections = []

        # Keywords that identify adult/explicit content to exclude from homescreen
        ADULT_KEYWORDS = [
            "sex", "porn", "xxx", "erotic", "explicit", "nude", "nudity",
            "g-spot", "ecstasy", "seduct", "playboy", "penthouse",
        ]

        def _is_adult(title: str, overview: str, genres: str) -> bool:
            """Return True if the movie appears to be adult/explicit content."""
            combined = " ".join([
                (title or "").lower(),
                (overview or "").lower(),
                (genres or "").lower(),
            ])
            return any(kw in combined for kw in ADULT_KEYWORDS)

        def _safe_candidates(rows):
            """Filter out adult content and movies with no genre from a result set."""
            safe = []
            for c in rows:
                # c = (title, poster_path, release_date, vote_average, overview, popularity)
                title = c[0] or ""
                overview = c[4] or ""
                # Re-fetch genres for this title to run adult check
                # (not in SELECT to keep query generic; use overview+title heuristic)
                if title and not _is_adult(title, overview, ""):
                    safe.append(c)
            return safe

        # --- ROW 1: "Because you saved [Movie Title]..." ---
        anchor_title = None
        anchor_genres = []
        
        if saved_movies_flat:
            # Pick latest or a random saved movie as anchor
            for candidate in reversed(saved_movies_flat):
                cursor.execute("SELECT title, genres FROM movies WHERE LOWER(title) LIKE ? LIMIT 1", (f"%{candidate.lower()}%",))
                row = cursor.fetchone()
                if row and row[1]:
                    anchor_title = row[0]
                    anchor_genres = [p.strip() for p in row[1].replace(",", "-").split("-") if p.strip()]
                    break

        row1_movies = []
        if anchor_title and anchor_genres:
            genre_conds = " OR ".join(["genres LIKE ?" for _ in anchor_genres[:2]])
            params = [f"%{g}%" for g in anchor_genres[:2]]
            cursor.execute(
                f"SELECT title, poster_path, release_date, vote_average, overview, popularity "
                f"FROM movies WHERE ({genre_conds}) AND genres IS NOT NULL AND genres != '' "
                f"AND vote_average >= 5.0 ORDER BY popularity DESC LIMIT 80", params)
            candidates = _safe_candidates(cursor.fetchall())
            valid = [c for c in candidates if c[0] and c[0].lower() not in excluded_titles]
            random.shuffle(valid)
            for c in valid[:10]:
                m = _format_movie(c)
                row1_movies.append(m)
                excluded_titles.add(m["title"].lower())
                
            row1_title = f"Because you saved {anchor_title}..."
            row1_subtitle = f"Similar {', '.join(anchor_genres[:2])} movies picked for you"
        else:
            # Fallback Row 1
            cursor.execute(
                "SELECT title, poster_path, release_date, vote_average, overview, popularity "
                "FROM movies WHERE (genres LIKE '%Action%' OR genres LIKE '%Science Fiction%') "
                "AND genres IS NOT NULL AND genres != '' AND vote_average >= 5.0 "
                "ORDER BY popularity DESC LIMIT 80")
            candidates = _safe_candidates(cursor.fetchall())
            valid = [c for c in candidates if c[0] and c[0].lower() not in excluded_titles]
            random.shuffle(valid)
            for c in valid[:10]:
                m = _format_movie(c)
                row1_movies.append(m)
                excluded_titles.add(m["title"].lower())
            row1_title = "Top Recommended Action & Sci-Fi Hits..."
            row1_subtitle = "High-octane favorites to kickstart your watchlist"

        sections.append({
            "id": "row_because_you_saved",
            "title": row1_title,
            "subtitle": row1_subtitle,
            "movies": row1_movies
        })

        # --- ROW 2: "Top Rated Hits / Favorite Genres..." ---
        # Find top overall genres across saved titles
        all_genres = []
        if saved_titles:
            for st in saved_titles:
                cursor.execute("SELECT genres FROM movies WHERE LOWER(title) LIKE ? LIMIT 1", (f"%{st}%",))
                row = cursor.fetchone()
                if row and row[0]:
                    all_genres.extend([p.strip() for p in row[0].replace(",", "-").split("-") if p.strip()])

        top_genre_name = "Sci-Fi & Drama"
        top_g_list = []
        if all_genres:
            most_common = Counter(all_genres).most_common(2)
            if most_common:
                top_g_list = [g[0] for g in most_common]
                top_genre_name = " & ".join(top_g_list)

        row2_movies = []
        if top_g_list:
            g_conds = " OR ".join(["genres LIKE ?" for _ in top_g_list])
            params = [f"%{g}%" for g in top_g_list]
            cursor.execute(
                f"SELECT title, poster_path, release_date, vote_average, overview, popularity "
                f"FROM movies WHERE ({g_conds}) AND genres IS NOT NULL AND genres != '' "
                f"AND vote_average >= 6.5 ORDER BY vote_average DESC, popularity DESC LIMIT 80", params)
            candidates = _safe_candidates(cursor.fetchall())
        else:
            cursor.execute(
                "SELECT title, poster_path, release_date, vote_average, overview, popularity "
                "FROM movies WHERE genres IS NOT NULL AND genres != '' AND vote_average >= 7.0 "
                "ORDER BY vote_average DESC, popularity DESC LIMIT 80")
            candidates = _safe_candidates(cursor.fetchall())

        valid = [c for c in candidates if c[0] and c[0].lower() not in excluded_titles]
        random.shuffle(valid)
        for c in valid[:10]:
            m = _format_movie(c)
            row2_movies.append(m)
            excluded_titles.add(m["title"].lower())

        sections.append({
            "id": "row_top_rated",
            "title": f"Top Rated {top_genre_name} Hits...",
            "subtitle": "Critically acclaimed favorites based on your preferences",
            "movies": row2_movies
        })

        # --- ROW 3: "Trending Blockbusters & Hidden Gems..." ---
        row3_movies = []
        cursor.execute(
            "SELECT title, poster_path, release_date, vote_average, overview, popularity "
            "FROM movies WHERE genres IS NOT NULL AND genres != '' AND vote_average >= 5.0 "
            "ORDER BY popularity DESC, vote_average DESC LIMIT 100")
        candidates = _safe_candidates(cursor.fetchall())
        valid = [c for c in candidates if c[0] and c[0].lower() not in excluded_titles]
        random.shuffle(valid)
        for c in valid[:10]:
            m = _format_movie(c)
            row3_movies.append(m)
            excluded_titles.add(m["title"].lower())

        sections.append({
            "id": "row_trending",
            "title": "Trending Blockbusters & Hidden Gems...",
            "subtitle": "Popular movies trending right now",
            "movies": row3_movies
        })

        conn.close()
        return sections
    except Exception as e:
        print("Recommendation error:", e)
        return []

@app.get("/")
def read_root():
    return {"status": "ok", "message": "CineMind AI Agent Backend is running."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
