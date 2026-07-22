import React, { useState, useEffect, useRef, Component } from 'react'
import { 
  Film, 
  Search, 
  Send, 
  Bot, 
  Loader2,
  AlertTriangle,
  BookmarkPlus,
  CheckCircle2,
  PlayCircle,
  Trash2,
  ArrowRightLeft,
  Plus,
  X,
  Clock,
  Eye,
  ListChecks
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import './App.css'

const API_URL = 'http://localhost:8000'

// Error Boundary to prevent blank screen crashes
class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    console.error('React Error Boundary caught an error:', error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div style={{ 
          padding: '2rem', 
          textAlign: 'center', 
          color: '#f8fafc',
          minHeight: '100vh',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          gap: '1rem'
        }}>
          <AlertTriangle size={48} style={{ color: '#f59e0b' }} />
          <h2>Something went wrong</h2>
          <p style={{ color: '#94a3b8' }}>{this.state.error?.message}</p>
          <button 
            onClick={() => {
              this.setState({ hasError: false, error: null });
              window.location.reload();
            }}
            style={{
              background: 'linear-gradient(135deg, #8b5cf6 0%, #d946ef 50%, #06b6d4 100%)',
              color: 'white',
              border: 'none',
              borderRadius: '12px',
              padding: '0.75rem 1.5rem',
              fontSize: '1rem',
              cursor: 'pointer',
              fontWeight: 600
            }}
          >
            Reload App
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

// Extract YouTube video ID from various URL formats
const getYouTubeVideoId = (url) => {
  if (!url) return null;
  const patterns = [
    /(?:youtube\.com\/watch\?v=)([a-zA-Z0-9_-]{11})/,
    /(?:youtu\.be\/)([a-zA-Z0-9_-]{11})/,
    /(?:youtube\.com\/embed\/)([a-zA-Z0-9_-]{11})/,
    /(?:youtube\.com\/v\/)([a-zA-Z0-9_-]{11})/,
  ];
  for (const pattern of patterns) {
    const match = url.match(pattern);
    if (match) return match[1];
  }
  return null;
};

// Embedded YouTube player component
const YouTubeEmbed = ({ videoId, url }) => (
  <div className="yt-embed-card">
    <div className="yt-embed-wrapper">
      <iframe
        src={`https://www.youtube.com/embed/${videoId}?rel=0&modestbranding=1`}
        title="YouTube Trailer"
        frameBorder="0"
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
        allowFullScreen
        className="yt-embed-iframe"
      />
    </div>
    <a href={url} target="_blank" rel="noopener noreferrer" className="yt-embed-link">
      <PlayCircle size={14} />
      <span>Watch on YouTube</span>
    </a>
  </div>
);

// Embedded Movie Poster component with intelligent fallback
const MoviePoster = ({ src, alt }) => {
  const [hasError, setHasError] = useState(false);
  const title = typeof alt === 'string' && alt !== 'Movie Poster' ? alt : '';

  // Format TMDB image URL if relative path string is passed
  let imageUrl = src;
  if (typeof imageUrl === 'string' && !imageUrl.startsWith('http')) {
    imageUrl = `https://image.tmdb.org/t/p/w500${imageUrl.startsWith('/') ? '' : '/'}${imageUrl}`;
  }

  if (hasError || !src) {
    return (
      <div className="movie-poster-card-wrapper poster-fallback">
        <Film size={28} className="poster-fallback-icon" />
        {title && <span className="poster-fallback-title">{title}</span>}
      </div>
    );
  }

  return (
    <div className="movie-poster-card-wrapper">
      <img
        src={imageUrl}
        alt={title || "Movie Poster"}
        className="movie-poster-img"
        loading="lazy"
        onError={() => setHasError(true)}
      />
    </div>
  );
};

// Helper function to render text with markdown, clickable links, embedded YT videos, and poster images
const renderFormattedMessage = (text) => {
  if (!text) return null;

  try {
    return (
      <div className="markdown-body">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            // Intercept images — render custom styled MoviePoster
            img: (props) => <MoviePoster src={props.src} alt={props.alt} />,
            // Intercept links — embed YouTube, render posters, keep others as links
            a: (props) => {
              const videoId = getYouTubeVideoId(props.href);
              if (videoId) {
                return <YouTubeEmbed videoId={videoId} url={props.href} />;
              }
              if (props.href && (props.href.includes('image.tmdb.org/t/p/') || props.href.match(/\.(jpg|jpeg|png|webp)($|\?)/i))) {
                return <MoviePoster src={props.href} alt={props.children} />;
              }
              return (
                <a 
                  href={props.href} 
                  target="_blank" 
                  rel="noopener noreferrer" 
                  className="chat-link"
                >
                  {props.children}
                </a>
              );
            },
            // Intercept paragraphs — detect raw YouTube URLs and TMDB poster URLs in text nodes
            p: ({ children, ...props }) => {
              const processed = React.Children.map(children, (child) => {
                if (typeof child !== 'string') return child;
                // Match raw YouTube URLs or TMDB image URLs in plain text
                const urlRegex = /(https?:\/\/(?:www\.)?(?:youtube\.com\/watch\?v=|youtu\.be\/)([a-zA-Z0-9_-]{11})(?:\S*)?)|(https?:\/\/image\.tmdb\.org\/t\/p\/[a-zA-Z0-9_-]+\/[a-zA-Z0-9_.-]+)/g;
                const parts = [];
                let lastIndex = 0;
                let match;
                while ((match = urlRegex.exec(child)) !== null) {
                  if (match.index > lastIndex) {
                    parts.push(child.slice(lastIndex, match.index));
                  }
                  if (match[1]) {
                    // YouTube match
                    parts.push(
                      <YouTubeEmbed key={match.index} videoId={match[2]} url={match[1]} />
                    );
                  } else if (match[3]) {
                    // TMDB Poster image match
                    parts.push(
                      <MoviePoster key={match.index} src={match[3]} alt="Movie Poster" />
                    );
                  }
                  lastIndex = match.index + match[0].length;
                }
                if (parts.length === 0) return child;
                if (lastIndex < child.length) {
                  parts.push(child.slice(lastIndex));
                }
                return parts;
              });
              return <p {...props}>{processed}</p>;
            }
          }}
        >
          {text}
        </ReactMarkdown>
      </div>
    );
  } catch (err) {
    console.error('Markdown render error:', err);
    return <span>{text}</span>;
  }
};

function App() {
  const [activeTab, setActiveTab] = useState('home')
  const [searchQuery, setSearchQuery] = useState('')
  const [messages, setMessages] = useState([])
  const [isLoading, setIsLoading] = useState(false)
  const chatContainerRef = useRef(null)

  // Movie lists state
  const [movieLists, setMovieLists] = useState({ watchlist: [], completed: [], ongoing: [] })
  const [activeListTab, setActiveListTab] = useState('watchlist')
  const [showAddModal, setShowAddModal] = useState(false)
  const [newMovieTitle, setNewMovieTitle] = useState('')
  const [addToList, setAddToList] = useState('watchlist')
  const [listsLoading, setListsLoading] = useState(false)
  const [listNotification, setListNotification] = useState(null)

  useEffect(() => {
    if (activeTab === 'chat' && chatContainerRef.current) {
      chatContainerRef.current.scrollTo({
        top: chatContainerRef.current.scrollHeight,
        behavior: 'smooth'
      })
    }
    window.scrollTo(0, 0)
  }, [messages, isLoading, activeTab])

  // Fetch movie lists when lists tab is active
  useEffect(() => {
    if (activeTab === 'lists') {
      fetchMovieLists()
    }
  }, [activeTab])

  const fetchMovieLists = async () => {
    setListsLoading(true)
    try {
      const res = await fetch(`${API_URL}/api/lists`)
      if (res.ok) {
        const data = await res.json()
        setMovieLists(data)
      }
    } catch (err) {
      console.error('Failed to fetch lists:', err)
    } finally {
      setListsLoading(false)
    }
  }

  const showNotification = (msg, type = 'success') => {
    setListNotification({ msg, type })
    setTimeout(() => setListNotification(null), 3000)
  }

  const handleAddMovie = async () => {
    if (!newMovieTitle.trim()) return
    try {
      const res = await fetch(`${API_URL}/api/lists/${addToList}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: newMovieTitle.trim() })
      })
      if (res.ok) {
        showNotification(`Added "${newMovieTitle}" to ${addToList}! 🎬`)
        setNewMovieTitle('')
        setShowAddModal(false)
        fetchMovieLists()
      } else {
        const err = await res.json()
        showNotification(err.detail || 'Failed to add movie', 'error')
      }
    } catch (err) {
      showNotification('Failed to connect to server', 'error')
    }
  }

  const handleRemoveMovie = async (listName, movieTitle) => {
    try {
      const encoded = encodeURIComponent(movieTitle)
      const res = await fetch(`${API_URL}/api/lists/${listName}/${encoded}`, {
        method: 'DELETE'
      })
      if (res.ok) {
        showNotification(`Removed "${movieTitle}" from ${listName}`)
        fetchMovieLists()
      }
    } catch (err) {
      showNotification('Failed to remove movie', 'error')
    }
  }

  const handleMoveMovie = async (sourceList, movieTitle, targetList) => {
    try {
      const res = await fetch(`${API_URL}/api/lists/${sourceList}/move`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: movieTitle, target_list: targetList })
      })
      if (res.ok) {
        showNotification(`Moved "${movieTitle}" to ${targetList}! 🎬`)
        fetchMovieLists()
      }
    } catch (err) {
      showNotification('Failed to move movie', 'error')
    }
  }

  const sendToAgent = async (userText) => {
    const userMsgId = 'user-' + Date.now()
    const historyPayload = messages.slice(-10).map(m => ({ sender: m.sender, text: m.text }))
    setMessages(prev => [...prev, { id: userMsgId, sender: 'user', text: userText }])
    setIsLoading(true)

    try {
      const res = await fetch(`${API_URL}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ 
          message: userText,
          history: historyPayload
        }),
      })

      if (!res.ok) {
        const errorData = await res.json().catch(() => ({}))
        throw new Error(errorData.detail || `Server error: ${res.status}`)
      }

      const data = await res.json()
      const botMsgId = 'bot-' + Date.now()
      const replyText = data.reply || "I'm sorry, I couldn't generate a response. Please try asking about movies, genres, or ratings!"
      setMessages(prev => [...prev, { id: botMsgId, sender: 'bot', text: replyText }])
    } catch (err) {
      const errMsgId = 'err-' + Date.now()
      setMessages(prev => [...prev, { 
        id: errMsgId, 
        sender: 'bot', 
        text: `⚠️ Could not reach the agent. Make sure the FastAPI server is running on port 8000.\n\nError: ${err.message}` 
      }])
    } finally {
      setIsLoading(false)
    }
  }

  const handleFormSubmit = (e) => {
    e.preventDefault()
    if (!searchQuery.trim() || isLoading) return

    const query = searchQuery
    setSearchQuery('')

    if (activeTab === 'home') {
      setActiveTab('chat')
    }

    sendToAgent(query)
  }

  const listTabConfig = {
    watchlist: { icon: <Eye size={16} />, label: 'Watchlist', color: '#8b5cf6', emoji: '👀' },
    completed: { icon: <CheckCircle2 size={16} />, label: 'Completed', color: '#10b981', emoji: '✅' },
    ongoing: { icon: <PlayCircle size={16} />, label: 'Ongoing', color: '#f59e0b', emoji: '▶️' }
  }

  const getMoveTargets = (currentList) => {
    const all = ['watchlist', 'completed', 'ongoing']
    return all.filter(l => l !== currentList)
  }

  return (
    <ErrorBoundary>
      <div className="glow-bg-primary"></div>
      <div className="glow-bg-secondary"></div>

      <div className="app-container main-layout">
        {/* NAVBAR */}
        <header className="navbar-simple">
          <div className="logo" onClick={() => setActiveTab('home')} style={{ cursor: 'pointer' }}>
            <Film className="logo-icon" size={22} />
            <span>CINEMIND AI</span>
          </div>
          <nav className="nav-links-simple">
            <button 
              className={`nav-tab-btn ${activeTab === 'home' ? 'active' : ''}`}
              onClick={() => setActiveTab('home')}
            >
              Home
            </button>
            <button 
              className={`nav-tab-btn ${activeTab === 'chat' ? 'active' : ''}`}
              onClick={() => setActiveTab('chat')}
            >
              Chat
            </button>
            <button 
              className={`nav-tab-btn ${activeTab === 'lists' ? 'active' : ''}`}
              onClick={() => setActiveTab('lists')}
            >
              <ListChecks size={14} style={{ marginRight: '4px', verticalAlign: 'middle' }} />
              My Lists
            </button>
          </nav>
        </header>

        <main className="mid-content">
          
          {/* HOME TAB */}
          {activeTab === 'home' && (
            <div className="tab-view-home">
              <div className="search-section">
                <div className="hero-minimal-hint">
                  <span>Start chatting to discover movies...</span>
                </div>
                <form className="search-wrapper" onSubmit={handleFormSubmit}>
                  <div className="search-bar-container">
                    <Search className="search-icon" size={22} />
                    <input
                      type="text"
                      className="search-input"
                      placeholder="Tell CineMind what type of movie you want to watch..."
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                    />
                    <button type="submit" className="send-button" disabled={isLoading}>
                      <span>Send</span>
                      <Send size={15} />
                    </button>
                  </div>
                </form>
              </div>
            </div>
          )}

          {/* CHAT TAB */}
          {activeTab === 'chat' && (
            <div className="tab-view-chat">
              <div className="chat-demo-container">
                <div className="chat-messages" ref={chatContainerRef}>
                  {messages.length === 0 && !isLoading ? (
                    <div className="chat-welcome-agent">
                      <Bot size={36} className="welcome-bot-icon" />
                      <h3>CineMind AI Chatbot</h3>
                      <p>Ask me anything about movies — recommendations, ratings, trailers, or genres. You can also say "add Inception to my watchlist"!</p>
                    </div>
                  ) : (
                    messages.map((msg) => (
                      <div key={msg.id} className={`message-bubble ${msg.sender}`}>
                        <div className="msg-content">
                          <div className="msg-text-header">
                            <span className="sender-indicator">
                              {msg.sender === 'bot' ? '🤖 CineMind' : '👤 You'}
                            </span>
                          </div>
                          <div className="msg-text-body">{renderFormattedMessage(msg.text)}</div>
                        </div>
                      </div>
                    ))
                  )}

                  {/* Typing / loading indicator */}
                  {isLoading && (
                    <div className="message-bubble bot">
                      <div className="msg-content">
                        <div className="typing-indicator">
                          <div className="typing-dot"></div>
                          <div className="typing-dot"></div>
                          <div className="typing-dot"></div>
                        </div>
                      </div>
                    </div>
                  )}
                </div>

                {/* STICKY BOTTOM INPUT */}
                <div className="chat-input-sticky-area">
                  <form className="search-wrapper" onSubmit={handleFormSubmit}>
                    <div className="search-bar-container">
                      <Search className="search-icon" size={20} />
                      <input
                        type="text"
                        className="search-input"
                        placeholder="Ask about movies, or say 'add [movie] to my watchlist'..."
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        disabled={isLoading}
                      />
                      <button type="submit" className="send-button" disabled={isLoading}>
                        {isLoading ? <Loader2 size={15} className="spin-icon" /> : (
                          <>
                            <span>Send</span>
                            <Send size={15} />
                          </>
                        )}
                      </button>
                    </div>
                  </form>
                </div>
              </div>
            </div>
          )}

          {/* LISTS TAB */}
          {activeTab === 'lists' && (
            <div className="tab-view-lists">
              <div className="lists-container">
                {/* Lists Header */}
                <div className="lists-header">
                  <div className="lists-title-row">
                    <h2 className="lists-main-title">My Movie Lists</h2>
                    <button className="add-movie-fab" onClick={() => setShowAddModal(true)}>
                      <Plus size={18} />
                      <span>Add Movie</span>
                    </button>
                  </div>

                  {/* Stats Cards */}
                  <div className="lists-stats">
                    {Object.entries(listTabConfig).map(([key, config]) => (
                      <div 
                        key={key} 
                        className={`stat-card ${activeListTab === key ? 'active' : ''}`}
                        onClick={() => setActiveListTab(key)}
                        style={{ '--stat-color': config.color }}
                      >
                        <div className="stat-icon">{config.emoji}</div>
                        <div className="stat-info">
                          <span className="stat-count">{movieLists[key]?.length || 0}</span>
                          <span className="stat-label">{config.label}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Active List Content */}
                <div className="list-content-area">
                  <div className="list-content-header">
                    <div className="list-content-title">
                      {listTabConfig[activeListTab].icon}
                      <h3>{listTabConfig[activeListTab].label}</h3>
                      <span className="list-count-badge">{movieLists[activeListTab]?.length || 0}</span>
                    </div>
                  </div>

                  {listsLoading ? (
                    <div className="lists-loading">
                      <Loader2 size={28} className="spin-icon" />
                      <p>Loading your lists...</p>
                    </div>
                  ) : movieLists[activeListTab]?.length === 0 ? (
                    <div className="list-empty-state">
                      <div className="empty-icon">{listTabConfig[activeListTab].emoji}</div>
                      <h4>No movies here yet</h4>
                      <p>Add movies via the button above or ask CineMind in the chat!</p>
                    </div>
                  ) : (
                    <div className="movie-list-items">
                      {movieLists[activeListTab].map((movie, index) => (
                        <div key={`${movie.title}-${index}`} className="movie-list-card" style={{ animationDelay: `${index * 0.05}s` }}>
                          <div className="movie-list-card-left">
                            <div className="movie-list-index">{index + 1}</div>
                            <div className="movie-list-info">
                              <span className="movie-list-title">{movie.title}</span>
                              {movie.added_at && (
                                <span className="movie-list-date">
                                  <Clock size={11} />
                                  {new Date(movie.added_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}
                                </span>
                              )}
                            </div>
                          </div>
                          <div className="movie-list-card-actions">
                            {getMoveTargets(activeListTab).map(target => (
                              <button
                                key={target}
                                className="move-btn"
                                onClick={() => handleMoveMovie(activeListTab, movie.title, target)}
                                title={`Move to ${listTabConfig[target].label}`}
                                style={{ '--btn-color': listTabConfig[target].color }}
                              >
                                <ArrowRightLeft size={13} />
                                <span>{listTabConfig[target].label}</span>
                              </button>
                            ))}
                            <button
                              className="remove-btn"
                              onClick={() => handleRemoveMovie(activeListTab, movie.title)}
                              title="Remove"
                            >
                              <Trash2 size={14} />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </main>
      </div>

      {/* NOTIFICATION TOAST */}
      {listNotification && (
        <div className={`list-toast ${listNotification.type}`}>
          {listNotification.type === 'success' ? <CheckCircle2 size={16} /> : <AlertTriangle size={16} />}
          <span>{listNotification.msg}</span>
        </div>
      )}

      {/* ADD MOVIE MODAL */}
      {showAddModal && (
        <div className="modal-overlay" onClick={() => setShowAddModal(false)}>
          <div className="modal-content" onClick={e => e.stopPropagation()}>
            <div className="modal-header">
              <h3>Add Movie</h3>
              <button className="modal-close" onClick={() => setShowAddModal(false)}>
                <X size={18} />
              </button>
            </div>
            <div className="modal-body">
              <label className="modal-label">Movie Title</label>
              <input
                type="text"
                className="modal-input"
                placeholder="e.g. Inception, The Dark Knight..."
                value={newMovieTitle}
                onChange={e => setNewMovieTitle(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter') handleAddMovie() }}
                autoFocus
              />
              <label className="modal-label">Add to List</label>
              <div className="modal-list-selector">
                {Object.entries(listTabConfig).map(([key, config]) => (
                  <button
                    key={key}
                    className={`modal-list-option ${addToList === key ? 'selected' : ''}`}
                    onClick={() => setAddToList(key)}
                    style={{ '--opt-color': config.color }}
                  >
                    {config.emoji} {config.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="modal-footer">
              <button className="modal-cancel" onClick={() => setShowAddModal(false)}>Cancel</button>
              <button className="modal-submit" onClick={handleAddMovie} disabled={!newMovieTitle.trim()}>
                <BookmarkPlus size={16} />
                Add Movie
              </button>
            </div>
          </div>
        </div>
      )}
    </ErrorBoundary>
  )
}

export default App
