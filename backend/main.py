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
    model_name="llama-3.3-70b-versatile"
)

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
            
        formatted_results = [dict(zip(column_names, row)) for row in results]
        return str(formatted_results)
        
    except Exception as e:
        return f"SQL Error: {str(e)}"

@tool
def search_youtube_trailer(movie_title: str) -> str:
    """
    Searches YouTube for the official trailer of a movie using its title.
    Returns the full watch URL of the first relevant trailer found.
    Input should be just the movie title or 'Movie Title Year official trailer'.
    """
    try:
        search_keyword = urllib.parse.quote(f"{movie_title} official trailer")
        html = urllib.request.urlopen(f"https://www.youtube.com/results?search_query={search_keyword}")
        video_ids = re.findall(r"watch\?v=(\S{11})", html.read().decode())
        
        if video_ids:
            trailer_url = f"https://www.youtube.com/watch?v={video_ids[0]}"
            return f"Found trailer link: {trailer_url}"
        else:
            return "No trailer found on YouTube for that movie."
            
    except Exception as e:
        return f"Error connecting to YouTube: {str(e)}"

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
    
    Valid list names: watchlist, completed, ongoing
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
        
        if action == "add":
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
            return f"Error: Unknown action '{action}'. Must be one of: add, remove, move, view, view_all"
    
    except Exception as e:
        return f"Error managing movie list: {str(e)}"


my_tools = [query_movie_database, search_youtube_trailer, manage_movie_list]

# Define template exactly as in the notebook
template = """You are a helpful AI Movie Assistant. You have access to a local SQLite database of movies.
The database table is called 'movies' and it contains the following columns:
- id (unique identifier)
- title (the name of the movie)
- genres (the category of the movie, e.g., Action, Romance, Horror)
- original_language (e.g., 'en', 'fr')
- release_date (format YYYY-MM-DD)
- vote_average (the rating score out of 10)
- revenue (the box office collection)
- popularity

IMPORTANT NOTES:
1. Always put the movies trailer link with the response when suggesting movie.

RESPONSE FORMATTING RULES (CRITICAL):
1. You MUST put the complete structured movie recommendations list inside the 'Final Answer:' block. The text after 'Final Answer:' must contain the actual recommendations list, not just a casual sign-off or greeting.
2. Always structure movie recommendations using clean bulleted lists. Do NOT write movie recommendations in single long blocks of text.
3. For each movie suggestion, present the output in this format with a blank line separating other movies:
   **[Movie Title]**
   - **Year**: Release Year (or release_date)
   - **Rating**: Vote Average / 10
   - **Popularity**: Popularity score
   - **Trailer**: Full YouTube trailer link
   - **Streaming On**: List of platforms where the movie is currently streaming (e.g. Netflix, Prime Video, Disney+)
   - **Overview**: A brief single-sentence plot reminder.
4. Keep opening greeting and concluding messages brief and separated from recommendations.

MOVIE LIST MANAGEMENT:
You also have the ability to manage the user's personal movie lists. There are three lists:
- **watchlist**: Movies the user wants to watch in the future.
- **completed**: Movies the user has already finished watching.
- **ongoing**: Movies or series the user is currently watching.

When the user asks to add, remove, or move a movie to/from any list, use the manage_movie_list tool.
- To add: "add|list_name|Movie Title"
- To remove: "remove|list_name|Movie Title"
- To move: "move|source>target|Movie Title"
- To view a list: "view|list_name|"
- To view all lists: "view_all||"

When adding a movie, confirm the action with a friendly message. If the user says something like "add Inception to my watchlist", use the tool immediately.

CRITICAL NOTE FOR SQL EXTRACTION: 
1. If searching for a year, remember that 'release_date' is a text string. You can use `strftime('%Y', release_date)` or `LIKE '2023%'` to filter by year.
2. Filter genres using `LIKE '%GenreName%'`.
3. If asked for a movie like some given name then search title while also fact checking if its that correct movie or some other one with the word containing in title.
4. DEFINING THE "BEST" MOVIE: If the user asks for the "best", "top", or "greatest" movie ever (or of a specific genre), you must calculate the ultimate winner by filtering for that genre and ordering the results by all three major metrics considered average: popularity, vote_average, and revenue in descending order.
5. FORMAT RULES: Do NOT include conversational text like "Please wait" or "Here is the query" inside the Action Input. The Action Input MUST contain ONLY the raw SQL query.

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

Question: {input}
Thought: {agent_scratchpad}"""

prompt = PromptTemplate.from_template(template)
agent = create_react_agent(llm, my_tools, prompt)
agent_executor = AgentExecutor(agent=agent, tools=my_tools, verbose=True, handle_parsing_errors=True)

class ChatRequest(BaseModel):
    message: str

class ChatResponse(BaseModel):
    reply: str

class MovieListItem(BaseModel):
    title: str

class MoveMovieRequest(BaseModel):
    title: str
    target_list: str

@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    try:
        # Invoke the Langchain ReAct agent executor
        response = agent_executor.invoke({"input": request.message})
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
