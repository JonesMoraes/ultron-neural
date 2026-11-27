import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const SESSION_FILE = process.env.ELO_DATA_DIR
  ? path.join(process.env.ELO_DATA_DIR, 'browser-session.json')
  : path.resolve(__dirname, '..', '.session.json');

export function loadSession() {
  try {
    if (fs.existsSync(SESSION_FILE)) {
      const data = JSON.parse(fs.readFileSync(SESSION_FILE, 'utf8'));
      if (data && data.sessionId) {
        return data;
      }
    }
  } catch {}

  const newSession = {
    sessionId: crypto.randomUUID(),
    activeTabId: null,
    updatedAt: new Date().toISOString()
  };
  saveSession(newSession);
  return newSession;
}

export function saveSession(session) {
  try {
    session.updatedAt = new Date().toISOString();
    const dir = path.dirname(SESSION_FILE);
    if (!fs.existsSync(dir)) {
      fs.mkdirSync(dir, { recursive: true });
    }
    fs.writeFileSync(SESSION_FILE, JSON.stringify(session, null, 2), 'utf8');
  } catch (err) {
    console.error('Failed to save session:', err.message);
  }
}
