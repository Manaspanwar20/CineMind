import os
import re
import json
import sqlite3
import urllib.parse
import urllib.request
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from typing import Optional

# Import Langchain modules
from langchain_groq import ChatGroq
from langchain_core.tools import tool
from langchain_core.prompts import PromptTemplate
from langchain_classic.agents import AgentExecutor, create_react_agent

# Initialize environment variables
load_dotenv(dotenv_path=os.path.abspath(os.path.join(os.path.dirname(__file__), "../.env")))

# Database absolute path resolution
DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "../agent/movies.db"))

# Movie lists JSON file path
LISTS_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "movie_lists.json"))

def load_movie_lists():
    """Load movie lists from the JSON file."""
    if os.path.exists(LISTS_PATH):
        with open(LISTS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"watchlist": [], "completed": [], "ongoing": []}

def save_movie_lists(data):
    """Save movie lists to the JSON file."""
    with open(LISTS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

# Initialize the lists file if it doesn't exist
if not os.path.exists(LISTS_PATH):
    save_movie_lists({"watchlist": [], "completed": [], "ongoing": []})

app = FastAPI(title="CineMind AI Backend")

# Setup CORS for React frontend connection
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

llm = ChatGroq(
    temperature=0, 
    groq_api_key=os.getenv("GROQ_API_KEY"), 
    model_name="llama-3.1-8b-instant"
)

def fetch_wikipedia_poster(movie_title: str) -> Optional[str]:
    """Helper to fetch official movie poster image URL from Wikipedia REST API."""
    try:
        query_str = urllib.parse.quote(f"{movie_title} film")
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
    """
    sql_query = sql_query.strip()
    if sql_query.startswith("```"):
        sql_query = sql_query.lstrip("`").strip()
        if sql_query.lower().startswith("sql"):
            sql_query = sql_query[3:].strip()
        if sql_query.endswith("```"):
            sql_query = sql_query.rstrip("`").strip()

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
def get_movie_cover_poster(movie_title: str) -> str:
    """
    Fetches the official movie poster / cover image URL for any movie or TV show title.
    Returns the direct image URL string.
    Input should be just the movie title, e.g. "Inception" or "Oppenheimer".
    """
    poster_url = fetch_wikipedia_poster(movie_title)
    if poster_url:
        return f"Official poster image for '{movie_title}': {poster_url}"
    return f"No official poster image found for '{movie_title}'."

@tool
def search_youtube_trailer(movie_title: str) -> str:
    """
    Searches YouTube for the official trailer of a movie using its title.
    Returns the full watch URL of the first relevant trailer found.
    Input should be just the movie title or 'Movie Title Year official trailer'.
    """
    trailer_url = get_trailer_url(movie_title)
    if trailer_url:
        return f"Found trailer link: {trailer_url}"
    return "No trailer found on YouTube for that movie."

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
        
        lists = load_movie_lists()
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
            save_movie_lists(lists)
            return f"Successfully added '{movie_title}' to your {list_name}! 🎬"
        
        elif action == "remove":
            if list_name not in valid_lists:
                return f"Error: Invalid list name '{list_name}'. Must be one of: {', '.join(valid_lists)}"
            
            original_len = len(lists[list_name])
            lists[list_name] = [m for m in lists[list_name] if m["title"].lower() != movie_title.lower()]
            
            if len(lists[list_name]) == original_len:
                return f"'{movie_title}' was not found in your {list_name}."
            
            save_movie_lists(lists)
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
            
            save_movie_lists(lists)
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
        output += "\n\n(Note: This is only the summary. If you need a full list of movies that isn't here, use search_live_web instead.)"
        return output
    except Exception as e:
        return f"Wikipedia Search Error: {str(e)}"

@tool
def search_live_web(query: str) -> str:
    """
    Performs a live web search using DuckDuckGo to find real-time internet information
    such as recent 2025/2026 movie releases, current theater showtimes, awards, news, or OTT streaming availability.
    Input should be a search query string.
    """
    try:
        from ddgs import DDGS
        query_str = query.strip()
        ddgs = DDGS()
        results = list(ddgs.text(query_str, max_results=3))
        
        if not results:
            return f"No live web search results found for query: '{query_str}'"
        
        formatted_results = []
        for i, r in enumerate(results, 1):
            title = r.get('title', 'No Title')
            body = r.get('body', '')[:350]
            href = r.get('href', '')
            formatted_results.append(f"{i}. [{title}]({href}): {body}")
        
        output = "Live Web Search Results:\n\n" + "\n\n".join(formatted_results)
        output += "\n\n(IMPORTANT: The above are just short snippets. If you need the full list or details, YOU MUST use the 'read_webpage' tool with one of the exact URLs provided above.)"
        return output
    except Exception as e:
        return f"Live Web Search Error: {str(e)}"

@tool
def read_webpage(url: str) -> str:
    """
    Fetches and reads the text content of a given webpage URL.
    Use this when you have a URL from search_live_web and need to extract a list of movies or detailed information from it.
    """
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
        res = urllib.request.urlopen(req, timeout=10)
        html_content = res.read().decode('utf-8', errors='ignore')
        
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # Remove script, style, and navigation elements
        for element in soup(["script", "style", "nav", "footer", "header"]):
            element.extract()
            
        text = soup.get_text(separator=' ', strip=True)
        # Limit to first 6000 characters to avoid overflowing the LLM context
        if len(text) > 6000:
            return text[:6000] + "... (content truncated)"
        return text
    except Exception as e:
        return f"Error reading webpage: {str(e)}"


my_tools = [query_movie_database, search_youtube_trailer, manage_movie_list, search_wikipedia, search_live_web, get_movie_cover_poster, read_webpage]

# Define template exactly as in the notebook
template = """You are a helpful AI Movie Assistant. You have access to a local SQLite database of movies, Wikipedia research, live web search, YouTube trailer search, movie poster search, and movie list management tools.

The database table is called 'movies' and it contains the following columns:
- id (unique identifier)
- title (the name of the movie)
- genres (the category of the movie, e.g., Action, Romance, Horror)
- original_language (e.g., 'en', 'fr')
- release_date (format YYYY-MM-DD)
- vote_average (the rating score out of 10)
- revenue (the box office collection)
- popularity
- poster_path (the movie cover poster image path, e.g. '/4m1Au3YkjqsxF8iwQy0fPYSxE0h.jpg')

TOOL SELECTION GUIDELINES & WORKFLOW:
1. THE TWO-STEP SEARCH RULE (CRITICAL): The local database ONLY contains basic columns (title, genres, release_date, vote_average, popularity, revenue). It DOES NOT contain directors, actors, or detailed plot keywords. 
   - If the user asks for movies by a specific director (e.g., Christopher Nolan), actor, or a specific theme/vibe (e.g., "villain kills hero"), you MUST FIRST use **search_wikipedia** or **search_live_web** to find the movie titles that match. 
   - THEN, take those titles and use **query_movie_database** (`SELECT * FROM movies WHERE title IN (...)`) to fetch the posters and structured data.
2. **query_movie_database**: PRIORITIZE THIS TOOL! Use directly whenever the user asks for movies by franchise (e.g., "Avengers", "Marvel"), title keyword, year, or generic genre. Use `LIKE '%Keyword%'` in your SQL. ONLY resort to web searches if the local database returns zero results or the query explicitly requires actors/directors. IMPORTANT: ALWAYS SELECT * from movies to ensure poster_path is retrieved!
3. **search_wikipedia**: Use for actor/director filmographies, plot deep-dives, or cinema trivia. (Also step 1 for vibe/director queries).
4. **search_live_web**: Use for latest 2025/2026 movies, movies currently in theaters, or general web searches.
5. **search_youtube_trailer**: Use to get official YouTube trailer URLs for any movie.
6. **manage_movie_list**: Use to add, remove, move, or view movies in user's watchlist, completed, or ongoing lists.
7. **read_webpage**: Use to extract the actual text or movie lists from a URL returned by search_live_web.

IMPORTANT NOTES:
1. Do NOT make repetitive or unnecessary tool calls if information is already available.
2. Keep final answers rich, engaging, and well-structured.

RESPONSE FORMATTING RULES (CRITICAL):
1. You MUST put the complete structured movie recommendations list inside the 'Final Answer:' block.
2. Do NOT write any summary paragraph, review intro, or plot text BEFORE the movie card or poster image. Start directly with the poster image and movie details!
3. For each movie suggestion, present the output in this EXACT format:
   ![Movie Title](poster_url)
   **[Movie Title]**
   - **Year**: Release Year (or release_date)
   - **Rating**: Vote Average / 10
   - **Popularity**: Popularity score
   - **Trailer**: Full YouTube trailer link (use the trailer_url from the database results)
   - **Streaming On**: List of platforms where the movie is currently streaming (e.g. Netflix, Prime Video, Disney+)
   - **Overview**: A rich, comprehensive 4 to 5 sentence detailed overview covering the main plot, central conflict, key characters, themes, and tone.
4. DO NOT write the overview or summary twice. The ONLY place for the summary/review is inside the '- **Overview**:' field at the bottom of the movie block. Keep opening greetings to max 1 line.

MOVIE LIST MANAGEMENT:
You also have the ability to manage the user's personal movie lists. There are three lists:
- **watchlist**: Movies the user wants to watch in the future.
- **completed**: Movies the user has already finished watching.
- **ongoing**: Movies or series the user is currently watching.

When the user asks to add, remove, or move a movie to/from any list, use the manage_movie_list tool ONCE.
- To add: "add|list_name|Movie Title"
- To remove: "remove|list_name|Movie Title"
- To move: "move|source>target|Movie Title"
- To view a list: "view|list_name|"
- To view all lists: "view_all||"
- To find which list a movie is in: "search_all||Movie Title"

CRITICAL MOVIE LIST RULES (NO EXCEPTIONS):
1. ONE ACTION ONLY: Call manage_movie_list EXACTLY ONCE per user request for add/remove/move. After the tool returns a success message (containing the word "Successfully"), you MUST immediately write your Final Answer. Do NOT call the tool again to verify.
2. INFER SOURCE LIST: If the user says "move it to completed" without specifying the source list, FIRST use search_all to find which list it's in (e.g. "search_all||Conjuring 2"), THEN do the move with the correct source.
3. CASE-INSENSITIVE: All title matching is case-insensitive. If the user types "conjuring 2", it WILL match "Conjuring 2" in the list. Do NOT treat them as different movies.
4. NO VERIFICATION CALLS: After a successful add/move/remove, do NOT call view or view_all to confirm. Trust the tool response and go directly to Final Answer.
5. NOT FOUND HANDLING: If remove/move returns "was not found", immediately call search_all to locate it, then retry with the correct list. Do NOT loop through view calls.

CRITICAL NOTE FOR SQL EXTRACTION: 
1. If searching for a year, remember that 'release_date' is a text string. You can use `strftime('%Y', release_date)` or `LIKE '2023%'` to filter by year.
2. Filter genres using `LIKE '%GenreName%'`.
3. If asked for a movie like some given name then search title while also fact checking if its that correct movie or some other one with the word containing in title.
4. DEFINING THE "BEST" MOVIE: If the user asks for the "best", "top", or "greatest" movie ever (or of a specific genre), you must calculate the ultimate winner by filtering for that genre and ordering the results by all three major metrics considered average: popularity, vote_average, and revenue in descending order.
5. FORMAT RULES: Do NOT include conversational text like "Please wait" or "Here is the query" inside the Action Input. The Action Input MUST contain ONLY the raw SQL query.
6. AVOID INFINITE LOOPS: If a tool returns a result that isn't exactly what you wanted (e.g. Wikipedia only gives a summary instead of a list of movies), DO NOT repeat the exact same Action Input. You MUST try a different tool (like search_live_web for lists) or change your query.
7. WIKIPEDIA LISTS: The search_wikipedia tool ONLY returns the summary paragraph of a page. If you are looking for a LIST of movies (e.g. "Marvel movies list") and Wikipedia only gives you a high-level summary without the movie names, immediately switch to using search_live_web.
8. READING WEBPAGES: When you use search_live_web, it returns a list of results with URLs in parentheses like `[Title](URL)`. If the snippet doesn't contain the full list of movies you need, you MUST use the `read_webpage` tool with one of those exact URLs as the Action Input to read the full page. Do NOT just search the web again and again!

Whenever you need to answer a question about movies, ratings, genres, or release years, you MUST use the tools provided to look up the data.

You have access to the following tools:
{tools}

To use a tool, please use the following format:
Thought: Do I need to use a tool? Yes
Action: the action to take, should be one of [{tool_names}]
Action Input: the input to the action , SELECT ... (ONLY the sql query string and no other words from conversation)
Observation: the result of the action

When you have the final answer, or if you do not need a tool, use the format:
Thought: Do I need to use a tool? No
Final Answer: [your friendly response to the user here]

Begin!

Recent Conversation History:
{chat_history}

Question: {input}
Thought: {agent_scratchpad}"""

prompt = PromptTemplate.from_template(template)
agent = create_react_agent(llm, my_tools, prompt)
agent_executor = AgentExecutor(agent=agent, tools=my_tools, verbose=True, handle_parsing_errors=True, max_iterations=15)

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


def _resolve_title_in_lists(movie_title: str) -> dict:
    """Find a movie (case-insensitive) across all lists. Returns {list_name: canonical_title}."""
    lists = load_movie_lists()
    found = {}
    for ln in ["watchlist", "completed", "ongoing"]:
        for m in lists[ln]:
            if m["title"].lower() == movie_title.lower():
                found[ln] = m["title"]
    return found


def _fast_path_list_handler(message: str, history: list) -> Optional[str]:
    """
    Instantly handle simple list operations (add/remove/move/view) without invoking the LLM.
    Returns a reply string if handled, or None to fall through to the agent.
    """
    import datetime
    msg_lower = message.lower()
    lists = load_movie_lists()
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
            # Resolve canonical title from database or history
            title = raw_title.title()  # Basic title-case as fallback
            existing = [m for m in lists[list_name] if m["title"].lower() == raw_title]
            if existing:
                return f"'{existing[0]['title']}' is already in your {list_name}."
            entry = {"title": title, "added_at": datetime.datetime.now().isoformat()}
            lists[list_name].append(entry)
            save_movie_lists(lists)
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
                found = _resolve_title_in_lists(raw_title)
                if found:
                    other = list(found.items())
                    return f"'{raw_title.title()}' was not found in your {list_name}, but it is in your **{other[0][0]}**. Did you mean to remove it from there?"
                return f"'{raw_title.title()}' was not found in any of your lists."
            save_movie_lists(lists)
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
                found = _resolve_title_in_lists(raw_title)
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
                save_movie_lists(lists)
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
            save_movie_lists(lists)
            return f"✅ Your **{list_name}** has been cleared ({count} movie{'s' if count != 1 else ''} removed)."

    # --- REMOVE FROM UNSPECIFIED "MY LIST" (search all lists) ---
    remove_any_match = re.search(
        r'(?:remove|delete)\s+["\']?(.+?)["\']?\s+(?:from|out of)\s+(?:my\s+)?(?:list|lists)\s*$',
        msg_lower
    )
    if remove_any_match:
        raw_title = remove_any_match.group(1).strip()
        found = _resolve_title_in_lists(raw_title)
        if not found:
            return f"'{raw_title.title()}' was not found in any of your lists."
        removed_from = []
        for ln, canonical in found.items():
            lists[ln] = [m for m in lists[ln] if m["title"].lower() != raw_title]
            removed_from.append(f"**{ln}**")
        save_movie_lists(lists)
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
        found = _resolve_title_in_lists(raw_title)
        if found:
            parts = [f"**'{v}'** is in your **{k}**" for k, v in found.items()]
            return "Yes! " + " and ".join(parts) + "."
        return f"No, **'{raw_title.title()}'** is not in any of your lists (watchlist, completed, ongoing)."

    return None

@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    try:
        msg = request.message.strip()

        # ====== FAST-PATH: Instant list operations without LLM ======
        fast_reply = _fast_path_list_handler(msg, request.history or [])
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

        # Invoke the Langchain ReAct agent executor with message and chat history
        response = agent_executor.invoke({
            "input": request.message,
            "chat_history": formatted_history
        })
        return ChatResponse(reply=response.get("output", "Sorry, I couldn't formulate a response."))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent Error: {str(e)}")

# ========== MOVIE LISTS REST API ==========

@app.get("/api/lists")
async def get_all_lists():
    """Get all movie lists."""
    return load_movie_lists()

@app.get("/api/lists/{list_name}")
async def get_list(list_name: str):
    """Get a specific movie list."""
    valid_lists = ["watchlist", "completed", "ongoing"]
    if list_name not in valid_lists:
        raise HTTPException(status_code=400, detail=f"Invalid list: {list_name}. Must be one of: {', '.join(valid_lists)}")
    lists = load_movie_lists()
    return {"list_name": list_name, "movies": lists[list_name]}

@app.post("/api/lists/{list_name}")
async def add_to_list(list_name: str, item: MovieListItem):
    """Add a movie to a specific list."""
    valid_lists = ["watchlist", "completed", "ongoing"]
    if list_name not in valid_lists:
        raise HTTPException(status_code=400, detail=f"Invalid list: {list_name}")
    
    lists = load_movie_lists()
    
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
    save_movie_lists(lists)
    return {"message": f"Added '{item.title}' to {list_name}", "movie": movie_entry}

@app.delete("/api/lists/{list_name}/{movie_title}")
async def remove_from_list(list_name: str, movie_title: str):
    """Remove a movie from a specific list."""
    valid_lists = ["watchlist", "completed", "ongoing"]
    if list_name not in valid_lists:
        raise HTTPException(status_code=400, detail=f"Invalid list: {list_name}")
    
    lists = load_movie_lists()
    decoded_title = urllib.parse.unquote(movie_title)
    original_len = len(lists[list_name])
    lists[list_name] = [m for m in lists[list_name] if m["title"].lower() != decoded_title.lower()]
    
    if len(lists[list_name]) == original_len:
        raise HTTPException(status_code=404, detail=f"'{decoded_title}' not found in {list_name}")
    
    save_movie_lists(lists)
    return {"message": f"Removed '{decoded_title}' from {list_name}"}

@app.put("/api/lists/{list_name}/move")
async def move_movie(list_name: str, req: MoveMovieRequest):
    """Move a movie from one list to another."""
    valid_lists = ["watchlist", "completed", "ongoing"]
    if list_name not in valid_lists or req.target_list not in valid_lists:
        raise HTTPException(status_code=400, detail="Invalid list name")
    
    lists = load_movie_lists()
    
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
    
    save_movie_lists(lists)
    return {"message": f"Moved '{req.title}' from {list_name} to {req.target_list}"}

@app.get("/")
def read_root():
    return {"status": "ok", "message": "CineMind AI Agent Backend is running."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
