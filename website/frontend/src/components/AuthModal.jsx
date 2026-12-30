import React, { useState, useEffect } from 'react'
import {
  X,
  User,
  Mail,
  Lock,
  Eye,
  EyeOff,
  Loader2,
  LogIn,
  UserPlus,
  AlertCircle,
  CheckCircle2
} from 'lucide-react'
import './AuthModal.css'

const API_URL = 'http://localhost:8000'

export default function AuthModal({ isOpen, onClose, initialMode = 'login', onSuccess }) {
  const [mode, setMode] = useState(initialMode)
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState('')
  const [successMsg, setSuccessMsg] = useState('')

  useEffect(() => {
    setMode(initialMode)
    setError('')
    setSuccessMsg('')
  }, [initialMode, isOpen])

  if (!isOpen) return null

  const resetForm = () => {
    setUsername('')
    setEmail('')
    setPassword('')
    setConfirmPassword('')
    setError('')
    setSuccessMsg('')
  }

  const switchMode = (newMode) => {
    setMode(newMode)
    setError('')
    setSuccessMsg('')
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setSuccessMsg('')

    // Client-side validations
    if (mode === 'register') {
      if (!username.trim() || username.trim().length < 3) {
        setError('Username must be at least 3 characters long.')
        return
      }
      if (!email.trim() || !email.includes('@') || !email.includes('.')) {
        setError('Please enter a valid email address.')
        return
      }
      if (!password || password.length < 6) {
        setError('Password must be at least 6 characters long.')
        return
      }
      if (password !== confirmPassword) {
        setError('Passwords do not match.')
        return
      }
    } else {
      if (!username.trim()) {
        setError('Please enter your username or email.')
        return
      }
      if (!password) {
        setError('Please enter your password.')
        return
      }
    }

    setIsLoading(true)

    try {
      const endpoint = mode === 'register' ? `${API_URL}/api/auth/register` : `${API_URL}/api/auth/login`
      const payload = mode === 'register'
        ? { username: username.trim(), email: email.trim(), password }
        : { username_or_email: username.trim(), password }

      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      })

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.detail || 'Authentication failed. Please try again.')
      }

      // Save token and user info in localStorage
      localStorage.setItem('cinemind_token', data.token)
      localStorage.setItem('cinemind_user', JSON.stringify(data.user))

      setSuccessMsg(mode === 'register' ? 'Account created successfully! 🎉' : 'Welcome back! 👋')

      setTimeout(() => {
        if (onSuccess) onSuccess(data.user, data.token)
        resetForm()
        onClose()
      }, 900)

    } catch (err) {
      setError(err.message)
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="auth-overlay" onClick={onClose}>
      <div className="auth-card" onClick={(e) => e.stopPropagation()}>
        {/* Close Button */}
        <button className="auth-close-btn" onClick={onClose} aria-label="Close modal">
          <X size={20} />
        </button>

        {/* Modal Header & Tabs */}
        <div className="auth-header">
          <div className="auth-logo-badge">
            {mode === 'login' ? <LogIn size={24} /> : <UserPlus size={24} />}
          </div>
          <h2>{mode === 'login' ? 'Welcome Back' : 'Create an Account'}</h2>
          <p className="auth-subtitle">
            {mode === 'login'
              ? 'Sign in to access your saved watchlists and AI recommendations'
              : 'Join CineMind AI to get personalized movie advice and build custom lists'}
          </p>

          <div className="auth-tabs">
            <button
              className={`auth-tab ${mode === 'login' ? 'active' : ''}`}
              onClick={() => switchMode('login')}
              type="button"
            >
              Sign In
            </button>
            <button
              className={`auth-tab ${mode === 'register' ? 'active' : ''}`}
              onClick={() => switchMode('register')}
              type="button"
            >
              Register
            </button>
          </div>
        </div>

        {/* Feedback Alerts */}
        {error && (
          <div className="auth-alert auth-alert-error">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}

        {successMsg && (
          <div className="auth-alert auth-alert-success">
            <CheckCircle2 size={18} />
            <span>{successMsg}</span>
          </div>
        )}

        {/* Auth Form */}
        <form className="auth-form" onSubmit={handleSubmit}>
          {/* Username / Email field */}
          <div className="auth-input-group">
            <label>{mode === 'register' ? 'Username' : 'Username or Email'}</label>
            <div className="auth-input-wrapper">
              <User className="input-icon" size={18} />
              <input
                type="text"
                placeholder={mode === 'register' ? 'e.g. cinemaniac' : 'Enter username or email'}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                disabled={isLoading}
              />
            </div>
          </div>

          {/* Email field (Register only) */}
          {mode === 'register' && (
            <div className="auth-input-group">
              <label>Email Address</label>
              <div className="auth-input-wrapper">
                <Mail className="input-icon" size={18} />
                <input
                  type="email"
                  placeholder="name@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  disabled={isLoading}
                />
              </div>
            </div>
          )}

          {/* Password field */}
          <div className="auth-input-group">
            <label>Password</label>
            <div className="auth-input-wrapper">
              <Lock className="input-icon" size={18} />
              <input
                type={showPassword ? 'text' : 'password'}
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                disabled={isLoading}
              />
              <button
                type="button"
                className="toggle-password-btn"
                onClick={() => setShowPassword(!showPassword)}
                tabIndex={-1}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </div>

          {/* Confirm Password field (Register only) */}
          {mode === 'register' && (
            <div className="auth-input-group">
              <label>Confirm Password</label>
              <div className="auth-input-wrapper">
                <Lock className="input-icon" size={18} />
                <input
                  type={showPassword ? 'text' : 'password'}
                  placeholder="••••••••"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                  disabled={isLoading}
                />
              </div>
            </div>
          )}

          {/* Submit Button */}
          <button type="submit" className="auth-submit-btn" disabled={isLoading}>
            {isLoading ? (
              <>
                <Loader2 className="spinner-icon" size={18} />
                <span>{mode === 'login' ? 'Signing in...' : 'Creating Account...'}</span>
              </>
            ) : (
              <span>{mode === 'login' ? 'Sign In' : 'Create Account'}</span>
            )}
          </button>
        </form>

        {/* Footer switch prompt */}
        <div className="auth-footer">
          {mode === 'login' ? (
            <p>
              Don't have an account?{' '}
              <button type="button" onClick={() => switchMode('register')} className="auth-link">
                Register now
              </button>
            </p>
          ) : (
            <p>
              Already have an account?{' '}
              <button type="button" onClick={() => switchMode('login')} className="auth-link">
                Sign in
              </button>
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
