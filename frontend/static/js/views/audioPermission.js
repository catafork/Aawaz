import { api, errorMessage } from '../api.js';
import { navigate } from '../router.js';
import { refreshSession, state } from '../state.js';

export async function renderAudioPermissionView(root) {
  const audioPerm = sessionStorage.getItem('aawaz-audio-permission');
  if (audioPerm === 'granted' || audioPerm === 'skipped') {
    if (state.user?.role === 'officer' || state.user?.role === 'admin') {
      navigate('/municipal');
    } else if (!state.profile) {
      navigate('/onboarding');
    } else {
      navigate('/');
    }
    return;
  }

  root.innerHTML = `
    <div class="audio-permission-shell">
      <div class="audio-permission-card">
        <div class="audio-icon">
          <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/>
            <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
            <line x1="12" y1="19" x2="12" y2="22"/>
          </svg>
        </div>
        
        <h1>Enable Voice Reporting</h1>
        
        <p class="audio-lead">
          Aawaz lets you report civic issues by <strong>speaking in Nepali</strong> — no typing required.
        </p>

        <div class="audio-benefits">
          <div class="benefit">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="20 6 9 17 4 12"/>
            </svg>
            <span>Record in <strong>नेपाली (Nepali)</strong> — AI transcribes & translates</span>
          </div>
          <div class="benefit">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="20 6 9 17 4 12"/>
            </svg>
            <span>Faster than typing — just tap, speak, and submit</span>
          </div>
          <div class="benefit">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="20 6 9 17 4 12"/>
            </svg>
            <span>Review & edit the transcript before submitting</span>
          </div>
        </div>

        <div class="audio-privacy">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
            <path d="M9 12l2 2 4-4"/>
          </svg>
          <span>
            <strong>Privacy-first:</strong> Audio is processed securely via Deepgram API. 
            We never store raw recordings — only the transcribed text.
          </span>
        </div>

        <div class="audio-actions">
          <button type="button" id="grant-audio-btn" class="btn btn-primary btn-lg">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/>
              <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
              <line x1="12" y1="19" x2="12" y2="22"/>
            </svg>
            <span>Allow Microphone Access</span>
          </button>
          
          <button type="button" id="skip-audio-btn" class="btn btn-outline btn-lg">
            Skip for now — I'll type my reports
          </button>
        </div>

        <div id="audio-status" class="audio-status"></div>
      </div>
    </div>
  `;

  const grantBtn = document.getElementById('grant-audio-btn');
  const skipBtn = document.getElementById('skip-audio-btn');
  const statusEl = document.getElementById('audio-status');

  async function requestAudioPermission() {
    grantBtn.disabled = true;
    grantBtn.innerHTML = `
      <svg class="spinner" width="20" height="20" viewBox="0 0 24 24">
        <circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="3" fill="none" stroke-dasharray="31.4 31.4" stroke-linecap="round"/>
      </svg>
      <span>Requesting permission…</span>
    `;

    try {
      // Request microphone access
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach(track => track.stop());
      
      // Permission granted
      sessionStorage.setItem('aawaz-audio-permission', 'granted');
      
      statusEl.innerHTML = `
        <div class="status success">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <polyline points="20 6 9 17 4 12"/>
          </svg>
          <span>Microphone access granted! Redirecting…</span>
        </div>
      `;
      
      grantBtn.style.display = 'none';
      skipBtn.style.display = 'none';
      
      // Check speech service status
      try {
        const speechStatus = await api('/api/speech/status');
        if (!speechStatus.configured) {
          statusEl.innerHTML += `
            <div class="status warn" style="margin-top: 8px;">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
                <line x1="12" y1="9" x2="12" y2="13"/>
                <line x1="12" y1="17" x2="12.01" y2="17"/>
              </svg>
              <span>Note: Deepgram API not configured on this server. Voice transcription will be unavailable, but you can still type reports in Nepali.</span>
            </div>
          `;
        }
      } catch {
        // Ignore speech status errors
      }
      
      setTimeout(() => {
        if (state.user?.role === 'officer' || state.user?.role === 'admin') {
          navigate('/municipal');
        } else if (!state.profile) {
          navigate('/onboarding');
        } else {
          navigate('/');
        }
      }, 1500);
      
    } catch (err) {
      let message = 'Could not access microphone. ';
      if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
        message += 'Please allow microphone access in your browser settings and try again.';
      } else if (err.name === 'NotFoundError') {
        message += 'No microphone found on this device.';
      } else if (err.name === 'NotReadableError') {
        message += 'Microphone is in use by another application.';
      } else {
        message += err.message;
      }
      
      statusEl.innerHTML = `
        <div class="status error">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="12" cy="12" r="10"/>
            <line x1="15" y1="9" x2="9" y2="15"/>
            <line x1="9" y1="9" x2="15" y2="15"/>
          </svg>
          <span>${message}</span>
        </div>
      `;
      
      grantBtn.disabled = false;
      grantBtn.innerHTML = `
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/>
          <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
          <line x1="12" y1="19" x2="12" y2="22"/>
        </svg>
        <span>Allow Microphone Access</span>
      `;
    }
  }

  function skipAudio() {
    sessionStorage.setItem('aawaz-audio-permission', 'skipped');
    
    if (state.user?.role === 'officer' || state.user?.role === 'admin') {
      navigate('/municipal');
    } else if (!state.profile) {
      navigate('/onboarding');
    } else {
      navigate('/');
    }
  }

  grantBtn.addEventListener('click', requestAudioPermission);
  skipBtn.addEventListener('click', skipAudio);
}