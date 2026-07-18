import React, { useState, useEffect, useRef } from 'react'
import { 
  Film, 
  Search, 
  Send, 
  Bot, 
  User 
} from 'lucide-react'
import './App.css'

function App() {
  const [activeTab, setActiveTab] = useState('home'); // 'home' or 'chat'
  const [searchQuery, setSearchQuery] = useState('');
  const [messages, setMessages] = useState([]);
  const messagesEndRef = useRef(null);

  useEffect(() => {
    if (activeTab === 'chat') {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, activeTab]);

  const handleFormSubmit = (e) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;

    const query = searchQuery;
    setSearchQuery('');

    // Add user message
    const userMsgId = 'user-' + Date.now();
    setMessages(prev => [...prev, { id: userMsgId, sender: 'user', text: query }]);

    // Route page state to chat if submitted from home
    if (activeTab === 'home') {
      setActiveTab('chat');
    }
  };

  return (
    <>
      <div className="glow-bg-primary"></div>
      <div className="glow-bg-secondary"></div>

      <div className="app-container main-layout">
        {/* NAVBAR WITH TAB ROUTING */}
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
          </nav>
        </header>

        {/* MID CONTENT CONTAINER */}
        <main className="mid-content">
          
          {/* HOME TAB VIEW */}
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
                    <button type="submit" className="send-button">
                      <span>Send</span>
                      <Send size={15} />
                    </button>
                  </div>
                </form>
              </div>
            </div>
          )}

          {/* CHAT TAB VIEW */}
          {activeTab === 'chat' && (
            <div className="tab-view-chat">
              <div className="chat-demo-container">
                <div className="chat-messages">
                  {messages.length === 0 ? (
                    <div className="chat-welcome-agent">
                      <Bot size={36} className="welcome-bot-icon" />
                      <h3>CineMind AI Chatbot</h3>
                      <p>Send a message key or a movie prompt to kick off the query sequence.</p>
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
                          <div>{msg.text}</div>
                        </div>
                      </div>
                    ))
                  )}

                  <div ref={messagesEndRef} />
                </div>

                {/* STICKY BOTTOM INPUT FOR CHAT VIEW */}
                <div className="chat-input-sticky-area">
                  <form className="search-wrapper" onSubmit={handleFormSubmit}>
                    <div className="search-bar-container">
                      <Search className="search-icon" size={20} />
                      <input
                        type="text"
                        className="search-input"
                        placeholder="Type standard tags or custom vibes..."
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                      />
                      <button type="submit" className="send-button">
                        <span>Send</span>
                        <Send size={15} />
                      </button>
                    </div>
                  </form>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>
    </>
  )
}

export default App
