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
  ListChecks,
  User,
  LogIn,
  UserPlus,
  LogOut,
  Home,
  MessageSquare
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

import AuthModal from './components/AuthModal'
import './components/AuthModal.css'
import './App.css'

const API_URL = 'http://localhost:8000'

const getAuthHeaders = (token) => {
  const headers = { 'Content-Type': 'application/json' }
  if (token) headers['Authorization'] = `Bearer ${token}`
  return headers
}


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

// Embedded Interactive Movie Card for Chat Responses
const MovieCard = ({ movie, onAddToWatchlist }) => {
  const [added, setAdded] = useState(false);
  const [isAdding, setIsAdding] = useState(false);

  const handleAdd = async () => {
    if (!movie.title || isAdding) return;
    setIsAdding(true);
    try {
      if (onAddToWatchlist) {
        await onAddToWatchlist(movie.title);
      }
      setAdded(true);
      setTimeout(() => setAdded(false), 3500);
    } catch (e) {
      console.error('Failed to add movie to list', e);
    } finally {
      setIsAdding(false);
    }
  };

  const videoId = getYouTubeVideoId(movie.trailerUrl);

  const platforms = movie.streaming
    ? movie.streaming.split(/[,|]/).map(s => s.trim()).filter(Boolean)
    : [];

  return (
    <div className="movie-card-clean">
      <div className="movie-card-main">
        {/* Left: Poster */}
        <div className="movie-card-poster-col">
          <MoviePoster src={movie.posterUrl} alt={movie.title || "Movie Poster"} />
        </div>

        {/* Right: Content */}
        <div className="movie-card-content-col">
          <div className="movie-card-header-row">
            <h3 className="movie-card-title-text">{movie.title || "Movie Details"}</h3>
            {movie.title && (
              <button
                className={`quick-add-btn ${added ? 'added' : ''}`}
                onClick={handleAdd}
                disabled={isAdding}
                title="Add to Watchlist"
              >
                {isAdding ? (
                  <Loader2 size={13} className="spin-icon" />
                ) : added ? (
                  <CheckCircle2 size={13} />
                ) : (
                  <BookmarkPlus size={13} />
                )}
                <span>{added ? 'In Watchlist' : 'Add to Watchlist'}</span>
              </button>
            )}
          </div>

          {/* Badges */}
          <div className="movie-card-badges-row">
            {movie.year && (
              <span className="movie-badge badge-year">
                <Clock size={12} /> {movie.year}
              </span>
            )}
            {movie.rating && (
              <span className="movie-badge badge-rating">
                <span className="star-icon">★</span> {movie.rating}
              </span>
            )}
            {movie.popularity && (
              <span className="movie-badge badge-popularity">
                🔥 {movie.popularity}
              </span>
            )}
          </div>

          {/* Overview */}
          {movie.overview && (
            <div className="movie-card-overview">
              <p>{movie.overview}</p>
            </div>
          )}

          {/* Streaming Platforms */}
          {platforms.length > 0 && (
            <div className="movie-card-streaming">
              <span className="streaming-label">Streaming On:</span>
              <div className="streaming-pills-list">
                {platforms.map((platform, idx) => (
                  <span key={idx} className="streaming-pill">
                    {platform}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Trailer */}
      {videoId && (
        <div className="movie-card-trailer-section">
          <div className="trailer-section-title">
            <PlayCircle size={14} className="play-icon-red" />
            <span>Official Trailer</span>
          </div>
          <YouTubeEmbed videoId={videoId} url={movie.trailerUrl} />
        </div>
      )}
    </div>
  );
};

// Parser to extract structured movie entries from LLM response text
const parseMovieCardsFromText = (text) => {
  if (!text) return { introText: '', cards: [], outroText: '' };

  const hasMovieKey = (text.includes('Year:') || text.includes('**Year**')) &&
                     (text.includes('Rating:') || text.includes('**Rating**') || text.includes('Overview:') || text.includes('**Overview**'));

  if (!hasMovieKey) {
    return { introText: text, cards: [], outroText: '' };
  }

  // First split text by markdown horizontal line rule --- if present
  let rawBlocks = text.split(/\r?\n\s*---\s*\r?\n/);

  // If no --- delimiters were used, split before each movie poster entry
  if (rawBlocks.length === 1) {
    rawBlocks = text.split(/(?=\r?\n\s*!\[[^\n\]]*\]\([^)]+\))/gi);
  }

  const cards = [];
  let introText = '';
  let outroText = '';

  rawBlocks.forEach((chunk, index) => {
    const trimmed = chunk.trim();
    if (!trimmed) return;

    // A valid movie block MUST contain metadata (Year, Rating, or Overview)
    const hasMetadata = (trimmed.includes('Year:') || trimmed.includes('**Year**')) ||
                        (trimmed.includes('Rating:') || trimmed.includes('**Rating**')) ||
                        (trimmed.includes('Overview:') || trimmed.includes('**Overview**'));

    if (hasMetadata) {
      // 1. Poster URL
      const posterMatch = trimmed.match(/!\[.*?\]\((https?:\/\/[^\s\)]+)\)/) ||
                          trimmed.match(/(https?:\/\/image\.tmdb\.org\/t\/p\/[^\s\)\n]+)/);
      const posterUrl = posterMatch ? (posterMatch[1] || posterMatch[0]) : null;

      // 2. Title
      let title = '';
      const titleMatches = [...trimmed.matchAll(/\*\*([^*]+)\*\*/g)];
      for (const m of titleMatches) {
        const candidate = m[1].replace(/\[|\]/g, '').trim();
        const low = candidate.toLowerCase();
        if (!['year', 'rating', 'popularity', 'trailer', 'streaming on', 'overview', 'movie poster'].includes(low) && !low.includes('http')) {
          title = candidate;
          break;
        }
      }
      if (!title) {
        const h3Match = trimmed.match(/###\s*(.*)/);
        if (h3Match) title = h3Match[1].replace(/\[|\]/g, '').trim();
      }

      // 3. Year
      const yearMatch = trimmed.match(/(?:-\s*)?\*\*Year\*\*:\s*([^\n\r]+)/i) || trimmed.match(/Year:\s*([^\n\r]+)/i);
      const year = yearMatch ? yearMatch[1].replace(/\*/g, '').trim() : '';

      // 4. Rating
      const ratingMatch = trimmed.match(/(?:-\s*)?\*\*Rating\*\*:\s*([^\n\r]+)/i) || trimmed.match(/Rating:\s*([^\n\r]+)/i);
      const rating = ratingMatch ? ratingMatch[1].replace(/\*/g, '').trim() : '';

      // 5. Popularity
      const popularityMatch = trimmed.match(/(?:-\s*)?\*\*Popularity\*\*:\s*([^\n\r]+)/i) || trimmed.match(/Popularity:\s*([^\n\r]+)/i);
      const popularity = popularityMatch ? popularityMatch[1].replace(/\*/g, '').trim() : '';

      // 6. Trailer URL
      const trailerMatch = trimmed.match(/(?:-\s*)?\*\*Trailer\*\*:\s*(https?:\/\/[^\s\n\r]+)/i) ||
                           trimmed.match(/(https?:\/\/(?:www\.)?youtube\.com\/(?:watch\?v=|embed\/)[a-zA-Z0-9_-]{11}[^\s\n\r]*)/i) ||
                           trimmed.match(/(https?:\/\/youtu\.be\/[a-zA-Z0-9_-]{11})/i);
      const trailerUrl = trailerMatch ? (trailerMatch[1] || trailerMatch[0]) : null;

      // 7. Streaming On
      const streamingMatch = trimmed.match(/(?:-\s*)?\*\*Streaming On\*\*:\s*([^\n\r]+)/i) || trimmed.match(/Streaming On:\s*([^\n\r]+)/i);
      const streaming = streamingMatch ? streamingMatch[1].replace(/\*/g, '').trim() : '';

      // 8. Overview
      const overviewMatch = trimmed.match(/(?:-\s*)?\*\*Overview\*\*:\s*([\s\S]+)/i) || trimmed.match(/Overview:\s*([\s\S]+)/i);
      let overview = '';
      if (overviewMatch) {
        overview = overviewMatch[1].trim();

        // Truncate overview if it starts matching subsequent metadata or next movie entries
        const stopRegex = /(?:\r?\n\s*(?:-\s*)?\*\*(?:Year|Rating|Popularity|Trailer|Streaming On|Overview)\*\*|!\[|\*\*---)/i;
        const stopMatch = overview.match(stopRegex);
        if (stopMatch && stopMatch.index > 0) {
          overview = overview.slice(0, stopMatch.index).trim();
        }

        // Clean out any embedded raw image markup or leftover section headers
        overview = overview.replace(/!\[.*?\]\([^)]+\)/g, '')
                           .replace(/https?:\/\/image\.tmdb\.org\/t\/p\/[^\s\)]+/g, '')
                           .replace(/(?:-\s*)?\*\*Trailer\*\*:.*/gi, '')
                           .replace(/(?:-\s*)?\*\*Streaming On\*\*:.*/gi, '')
                           .trim();
      }

      // Check if there's any intro text preceding the movie card in the first chunk
      let blockIntro = '';
      if (index === 0) {
        let firstPos = trimmed.length;
        if (posterMatch && posterMatch.index >= 0) firstPos = Math.min(firstPos, posterMatch.index);
        if (title && trimmed.indexOf('**' + title) >= 0) firstPos = Math.min(firstPos, trimmed.indexOf('**' + title));
        if (firstPos > 0 && firstPos < trimmed.length) {
          blockIntro = trimmed.slice(0, firstPos).trim();
        }
      }

      if (blockIntro) {
        introText = blockIntro;
      }

      // Only push card if it has BOTH title/poster AND metadata
      if ((title || posterUrl) && (year || rating || overview)) {
        cards.push({ title, posterUrl, year, rating, popularity, trailerUrl, streaming, overview });
      }
    } else {
      if (cards.length === 0) {
        introText += (introText ? '\n\n' : '') + trimmed;
      } else {
        outroText += (outroText ? '\n\n' : '') + trimmed;
      }
    }
  });

  return { introText, cards, outroText };
};

// Helper function to render formatted message content with structured Movie Cards or standard Markdown
const renderFormattedMessage = (text, onAddToWatchlist) => {
  if (!text) return null;

  try {
    const { introText, cards, outroText } = parseMovieCardsFromText(text);

    if (cards.length > 0) {
      return (
        <div className="formatted-chat-response">
          {introText && (
            <div className="markdown-body intro-markdown">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{introText}</ReactMarkdown>
            </div>
          )}

          <div className="movie-cards-grid-chat">
            {cards.map((movie, idx) => (
              <MovieCard key={idx} movie={movie} onAddToWatchlist={onAddToWatchlist} />
            ))}
          </div>

          {outroText && (
            <div className="markdown-body outro-markdown">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{outroText}</ReactMarkdown>
            </div>
          )}
        </div>
      );
    }

    return (
      <div className="markdown-body">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            img: (props) => <MoviePoster src={props.src} alt={props.alt} />,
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
            p: ({ children, ...props }) => {
              const processed = React.Children.map(children, (child) => {
                if (typeof child !== 'string') return child;
                const urlRegex = /(https?:\/\/(?:www\.)?(?:youtube\.com\/watch\?v=|youtu\.be\/)([a-zA-Z0-9_-]{11})(?:\S*)?)|(https?:\/\/image\.tmdb\.org\/t\/p\/[a-zA-Z0-9_-]+\/[a-zA-Z0-9_.-]+)/g;
                const parts = [];
                let lastIndex = 0;
                let match;
                while ((match = urlRegex.exec(child)) !== null) {
                  if (match.index > lastIndex) {
                    parts.push(child.slice(lastIndex, match.index));
                  }
                  if (match[1]) {
                    parts.push(
                      <YouTubeEmbed key={match.index} videoId={match[2]} url={match[1]} />
                    );
                  } else if (match[3]) {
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
  const [messages, setMessages] = useState(() => {
    try {
      const saved = localStorage.getItem('cinemind_user')
      if (saved) {
        const user = JSON.parse(saved)
        const msgs = localStorage.getItem(`cinemind_messages_${user.id}`)
        return msgs ? JSON.parse(msgs) : []
      }
    } catch {}
    return []
  })
  const [isLoading, setIsLoading] = useState(false)
  const chatContainerRef = useRef(null)

  // Auth state
  const [currentUser, setCurrentUser] = useState(() => {
    try {
      const saved = localStorage.getItem('cinemind_user')
      return saved ? JSON.parse(saved) : null
    } catch {
      return null
    }
  })
  const [authToken, setAuthToken] = useState(() => localStorage.getItem('cinemind_token') || null)
  const [showAuthModal, setShowAuthModal] = useState(false)
  const [authMode, setAuthMode] = useState('login')

  // Movie lists state
  const [movieLists, setMovieLists] = useState({ watchlist: [], completed: [], ongoing: [] })
  const [activeListTab, setActiveListTab] = useState('watchlist')
  const [showAddModal, setShowAddModal] = useState(false)
  const [newMovieTitle, setNewMovieTitle] = useState('')
  const [addToList, setAddToList] = useState('watchlist')
  const [listsLoading, setListsLoading] = useState(false)
  const [listNotification, setListNotification] = useState(null)
  
  // Recommendations state
  const [recommendations, setRecommendations] = useState([])
  const [isRecommendationsLoading, setIsRecommendationsLoading] = useState(false)

  const handleOpenAuth = (mode = 'login') => {
    setAuthMode(mode)
    setShowAuthModal(true)
  }

  const handleAuthSuccess = (user, token) => {
    setCurrentUser(user)
    setAuthToken(token)
    // Load this user's chat history from localStorage
    try {
      const savedMessages = localStorage.getItem(`cinemind_messages_${user.id}`)
      setMessages(savedMessages ? JSON.parse(savedMessages) : [])
    } catch { setMessages([]) }
    showNotification(`Welcome, @${user.username}! ✨`)
  }

  const handleLogout = async () => {
    if (authToken) {
      try {
        await fetch(`${API_URL}/api/auth/logout`, {
          method: 'POST',
          headers: { Authorization: `Bearer ${authToken}` }
        })
      } catch (e) {
        console.error('Logout request failed:', e)
      }
    }
    localStorage.removeItem('cinemind_user')
    localStorage.removeItem('cinemind_token')
    setCurrentUser(null)
    setAuthToken(null)
    setMovieLists({ watchlist: [], completed: [], ongoing: [] })
    setRecommendations([])
    setMessages([])
    showNotification('Logged out successfully.')
  }


  useEffect(() => {
    if (activeTab === 'chat' && chatContainerRef.current) {
      chatContainerRef.current.scrollTo({
        top: chatContainerRef.current.scrollHeight,
        behavior: 'smooth'
      })
    }
    window.scrollTo(0, 0)
  }, [messages, isLoading, activeTab])

  // Persist chat messages per user in localStorage
  useEffect(() => {
    if (currentUser && messages.length > 0) {
      localStorage.setItem(`cinemind_messages_${currentUser.id}`, JSON.stringify(messages.slice(-50)))
    }
  }, [messages, currentUser])

  // Fetch movie lists when lists tab is active
  useEffect(() => {
    if (activeTab === 'lists') {
      fetchMovieLists()
    }
  }, [activeTab, authToken])

  const fetchMovieLists = async () => {
    setListsLoading(true)
    try {
      const headers = {}
      if (authToken) headers['Authorization'] = `Bearer ${authToken}`
      const res = await fetch(`${API_URL}/api/lists`, { headers })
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

  useEffect(() => {
    if (activeTab === 'home') {
      fetchRecommendations()
    }
  }, [activeTab, authToken])

  const fetchRecommendations = async () => {
    setIsRecommendationsLoading(true)
    try {
      const headers = {}
      if (authToken) headers['Authorization'] = `Bearer ${authToken}`
      const res = await fetch(`${API_URL}/api/recommendations`, { headers })
      if (res.ok) {
        const data = await res.json()
        setRecommendations(data)
      }
    } catch (err) {
      console.error('Failed to fetch recommendations:', err)
    } finally {
      setIsRecommendationsLoading(false)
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
        headers: getAuthHeaders(authToken),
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

  const handleQuickAddWatchlist = async (movieTitle) => {
    try {
      const res = await fetch(`${API_URL}/api/lists/watchlist`, {
        method: 'POST',
        headers: getAuthHeaders(authToken),
        body: JSON.stringify({ title: movieTitle.trim() })
      })
      if (res.ok) {
        showNotification(`Added "${movieTitle}" to Watchlist! 🎬`)
        fetchMovieLists()
      } else {
        const err = await res.json()
        showNotification(err.detail || `"${movieTitle}" is already in your Watchlist`, 'info')
      }
    } catch (err) {
      showNotification('Failed to connect to server', 'error')
    }
  }

  const handleRemoveMovie = async (listName, movieTitle) => {
    try {
      const encoded = encodeURIComponent(movieTitle)
      const headers = {}
      if (authToken) headers['Authorization'] = `Bearer ${authToken}`
      const res = await fetch(`${API_URL}/api/lists/${listName}/${encoded}`, {
        method: 'DELETE',
        headers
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
        headers: getAuthHeaders(authToken),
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
        headers: getAuthHeaders(authToken),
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
              <Home size={15} />
              <span>Home</span>
            </button>
            <button
              className={`nav-tab-btn ${activeTab === 'chat' ? 'active' : ''}`}
              onClick={() => setActiveTab('chat')}
            >
              <MessageSquare size={15} />
              <span>Chat</span>
            </button>
            <button
              className={`nav-tab-btn ${activeTab === 'lists' ? 'active' : ''}`}
              onClick={() => setActiveTab('lists')}
            >
              <ListChecks size={15} />
              <span>My Lists</span>
            </button>
          </nav>


          {/* USER AUTH PROFILE / BUTTONS */}
          <div className="user-profile-bar">
            {currentUser ? (
              <div className="user-badge">
                <div className="user-avatar-circle">
                  {currentUser.username ? currentUser.username[0].toUpperCase() : 'U'}
                </div>
                <span className="user-name-text">@{currentUser.username}</span>
                <button
                  className="btn-auth-header btn-auth-logout"
                  onClick={handleLogout}
                  title="Logout"
                >
                  <LogOut size={14} />
                  <span>Logout</span>
                </button>
              </div>
            ) : (
              <>
                <button
                  className="btn-auth-header btn-auth-login"
                  onClick={() => handleOpenAuth('login')}
                >
                  <LogIn size={14} />
                  <span>Sign In</span>
                </button>
                <button
                  className="btn-auth-header btn-auth-register"
                  onClick={() => handleOpenAuth('register')}
                >
                  <UserPlus size={14} />
                  <span>Register</span>
                </button>
              </>
            )}
          </div>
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
              
              {/* Recommendations Section */}
              <div className="recommendations-section">
                <div className="recommendations-main-header">
                  <h2 className="recommendations-main-title">Recommended For You</h2>
                  <p className="recommendations-main-subtitle">Handpicked movies and personalized rows updated in real-time</p>
                </div>

                {isRecommendationsLoading ? (
                  <div className="recommendations-loading">
                    <Loader2 size={24} className="spin-icon" />
                    <span>Discovering movies for you...</span>
                  </div>
                ) : recommendations.length > 0 ? (
                  <div className="recommendation-rows-container">
                    {recommendations[0]?.movies ? (
                      recommendations.map((section, sIdx) => (
                        <div className="recommendation-row" key={section.id || sIdx}>
                          <div className="rec-row-header">
                            <h3 className="rec-row-title">
                              <span className="rec-row-title-icon">✨</span>
                              {section.title}
                            </h3>
                            {section.subtitle && <span className="rec-row-subtitle">{section.subtitle}</span>}
                          </div>
                          <div className="rec-horizontal-scroll">
                            {section.movies.map((movie, idx) => (
                              <div 
                                className="rec-card-horizontal" 
                                key={idx}
                                onClick={() => {
                                  setActiveTab('chat')
                                  sendToAgent(`Tell me about the movie ${movie.title}`)
                                }}
                              >
                                <div className="rec-poster-wrapper">
                                  <img src={movie.posterUrl} alt={movie.title} className="rec-poster" loading="lazy" />
                                  <div className="rec-overlay">
                                    <MessageSquare size={18} />
                                    <span>Ask AI</span>
                                  </div>
                                </div>
                                <div className="rec-info">
                                  <h4 className="rec-title">{movie.title}</h4>
                                  <div className="rec-badges">
                                    {movie.year && <span className="rec-badge">{movie.year}</span>}
                                    {movie.rating && <span className="rec-badge rating"><span className="star-icon">★</span> {movie.rating}</span>}
                                  </div>
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      ))
                    ) : (
                      <div className="recommendation-row">
                        <div className="rec-row-header">
                          <h3 className="rec-row-title">
                            <span className="rec-row-title-icon">✨</span>
                            Top Recommended Hits
                          </h3>
                          <span className="rec-row-subtitle">Popular choices based on your preferences</span>
                        </div>
                        <div className="rec-horizontal-scroll">
                          {recommendations.map((movie, idx) => (
                            <div 
                              className="rec-card-horizontal" 
                              key={idx}
                              onClick={() => {
                                setActiveTab('chat')
                                sendToAgent(`Tell me about the movie ${movie.title}`)
                              }}
                            >
                              <div className="rec-poster-wrapper">
                                <img src={movie.posterUrl} alt={movie.title} className="rec-poster" loading="lazy" />
                                <div className="rec-overlay">
                                  <MessageSquare size={18} />
                                  <span>Ask AI</span>
                                </div>
                              </div>
                              <div className="rec-info">
                                <h4 className="rec-title">{movie.title}</h4>
                                <div className="rec-badges">
                                  {movie.year && <span className="rec-badge">{movie.year}</span>}
                                  {movie.rating && <span className="rec-badge rating"><span className="star-icon">★</span> {movie.rating}</span>}
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="recommendations-empty">
                    <p>Add movies to your lists to get personalized recommendations!</p>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* CHAT TAB */}
          {activeTab === 'chat' && (
            <div className="tab-view-chat">
              <div className="chat-demo-container">
                {/* Chat Header Bar */}
                <div className="chat-header-bar">
                  <div className="chat-header-bot-info">
                    <div className="chat-bot-avatar">
                      <Bot size={18} />
                      <span className="online-indicator-dot"></span>
                    </div>
                    <div className="chat-bot-details">
                      <h4 className="chat-bot-name">CineMind Assistant</h4>
                      <span className="chat-bot-status">Online • AI Movie Expert</span>
                    </div>
                  </div>
                </div>

                <div className="chat-messages" ref={chatContainerRef}>
                  {messages.length === 0 && !isLoading ? (
                    <div className="chat-welcome-agent">
                      <div className="welcome-avatar-wrapper">
                        <Bot size={38} className="welcome-bot-icon" />
                      </div>
                      <h3>Welcome to CineMind AI</h3>
                      <p>Ask about recommendations, release dates, ratings, plot overviews, or say "add Inception to my watchlist"!</p>
                      
                      <div className="welcome-quick-chips">
                        <button className="suggestion-chip" onClick={() => sendToAgent("Recommend top 3 mind bending sci-fi movies")}>
                          🍿 Mind-bending Sci-Fi
                        </button>
                        <button className="suggestion-chip" onClick={() => sendToAgent("Tell me about Titanic 1997 movie")}>
                          🚢 Titanic (1997)
                        </button>
                        <button className="suggestion-chip" onClick={() => sendToAgent("Top rated movies of all time")}>
                          ⭐ Top Rated Movies
                        </button>
                        <button className="suggestion-chip" onClick={() => sendToAgent("Show my movie watchlist")}>
                          📋 View Watchlist
                        </button>
                      </div>
                    </div>
                  ) : (
                    messages.map((msg) => (
                      <div key={msg.id} className={`message-bubble ${msg.sender}`}>
                        <div className="msg-content">
                          <div className="msg-text-header">
                            <span className={`sender-indicator ${msg.sender === 'bot' ? 'bot-indicator' : 'user-indicator'}`}>
                              {msg.sender === 'bot' ? (
                                <>
                                  <span className="bot-header-dot"></span>
                                  🤖 CINEMIND AI
                                </>
                              ) : (
                                <>👤 YOU</>
                              )}
                            </span>
                          </div>
                          <div className="msg-text-body">{renderFormattedMessage(msg.text, handleQuickAddWatchlist)}</div>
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
                  {messages.length > 0 && (
                    <div className="quick-suggestions-row">
                      <button className="suggestion-chip compact" onClick={() => sendToAgent("Recommend sci-fi thrillers")}>🍿 Sci-Fi</button>
                      <button className="suggestion-chip compact" onClick={() => sendToAgent("Top rated movies")}>⭐ Top Rated</button>
                      <button className="suggestion-chip compact" onClick={() => sendToAgent("What is in my watchlist?")}>📋 Watchlist</button>
                    </div>
                  )}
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
              {!currentUser ? (
                <div className="lists-container" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', minHeight: '40vh', gap: '1rem', textAlign: 'center' }}>
                  <div style={{ fontSize: '3rem' }}>🔒</div>
                  <h3 style={{ color: '#f8fafc', fontSize: '1.3rem', fontWeight: 600 }}>Sign in to see your lists</h3>
                  <p style={{ color: '#94a3b8', fontSize: '0.95rem' }}>Your watchlist, completed, and ongoing lists are saved per account.</p>
                  <button
                    className="btn-auth-header btn-auth-login"
                    onClick={() => handleOpenAuth('login')}
                    style={{ marginTop: '0.5rem', padding: '0.6rem 1.5rem', fontSize: '0.95rem' }}
                  >
                    <LogIn size={16} />
                    <span>Sign In</span>
                  </button>
                </div>
              ) : (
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
              )}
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

      {/* AUTH MODAL (LOGIN & REGISTER) */}
      <AuthModal
        isOpen={showAuthModal}
        onClose={() => setShowAuthModal(false)}
        initialMode={authMode}
        onSuccess={handleAuthSuccess}
      />
    </ErrorBoundary>
  )
}


export default App
