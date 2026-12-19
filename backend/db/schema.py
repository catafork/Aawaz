"""Aawaz database schema (SQLite)."""

SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS provinces (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  name_ne TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS districts (
  id INTEGER PRIMARY KEY,
  province_id INTEGER NOT NULL REFERENCES provinces(id),
  name TEXT NOT NULL,
  name_ne TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS municipalities (
  id INTEGER PRIMARY KEY,
  district_id INTEGER NOT NULL REFERENCES districts(id),
  province_id INTEGER NOT NULL REFERENCES provinces(id),
  name TEXT NOT NULL,
  name_ne TEXT NOT NULL,
  type TEXT NOT NULL CHECK (type IN ('metropolitan','sub_metropolitan','municipality','rural_municipality')),
  ward_count INTEGER NOT NULL,
  lat REAL NOT NULL,
  lng REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_municipalities_district ON municipalities(district_id);
CREATE INDEX IF NOT EXISTS idx_municipalities_province ON municipalities(province_id);

CREATE TABLE IF NOT EXISTS wards (
  id INTEGER PRIMARY KEY,
  municipality_id INTEGER NOT NULL REFERENCES municipalities(id),
  ward_number INTEGER NOT NULL,
  UNIQUE (municipality_id, ward_number)
);
CREATE INDEX IF NOT EXISTS idx_wards_municipality ON wards(municipality_id);

CREATE TABLE IF NOT EXISTS departments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  municipality_id INTEGER NOT NULL REFERENCES municipalities(id),
  key TEXT NOT NULL,
  name TEXT NOT NULL,
  name_ne TEXT NOT NULL,
  UNIQUE (municipality_id, key)
);

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  google_sub TEXT UNIQUE,
  email TEXT NOT NULL UNIQUE,
  username TEXT UNIQUE,
  email_verified INTEGER NOT NULL DEFAULT 0,
  password_hash TEXT,
  role TEXT NOT NULL DEFAULT 'citizen' CHECK (role IN ('citizen','officer','admin')),
  municipality_id INTEGER REFERENCES municipalities(id),
  avatar_url TEXT,
  created_at TEXT NOT NULL,
  last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS citizen_profiles (
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  full_name TEXT NOT NULL,
  public_display_name TEXT NOT NULL,
  phone TEXT,
  province_id INTEGER NOT NULL REFERENCES provinces(id),
  district_id INTEGER NOT NULL REFERENCES districts(id),
  municipality_id INTEGER NOT NULL REFERENCES municipalities(id),
  ward_id INTEGER NOT NULL REFERENCES wards(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY,
  citizen_id INTEGER NOT NULL REFERENCES users(id),
  description TEXT NOT NULL,
  language TEXT NOT NULL DEFAULT 'en' CHECK (language IN ('en','ne')),
  translated_description TEXT,
  translation_status TEXT NOT NULL DEFAULT 'not_needed'
    CHECK (translation_status IN ('not_needed','completed','failed','unavailable')),
  summary TEXT,
  category TEXT NOT NULL,
  severity TEXT NOT NULL CHECK (severity IN ('low','medium','high','critical')),
  priority_score INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'submitted'
    CHECK (status IN ('submitted','under_review','in_progress','resolved','rejected','duplicate')),
  department_id INTEGER REFERENCES departments(id),
  municipality_id INTEGER NOT NULL REFERENCES municipalities(id),
  ward_id INTEGER NOT NULL REFERENCES wards(id),
  lat REAL,
  lng REAL,
  location_source TEXT CHECK (location_source IN ('gps','map','manual')),
  location_accuracy_m REAL,
  location_label TEXT,
  ai_status TEXT NOT NULL DEFAULT 'pending' CHECK (ai_status IN ('pending','processing','completed','failed')),
  is_demo INTEGER NOT NULL DEFAULT 0,
  resolution_note TEXT,
  resolved_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reports_citizen ON reports(citizen_id, created_at);
CREATE INDEX IF NOT EXISTS idx_reports_municipality ON reports(municipality_id, status);
CREATE INDEX IF NOT EXISTS idx_reports_created ON reports(created_at);
CREATE INDEX IF NOT EXISTS idx_reports_ward ON reports(ward_id);

CREATE TABLE IF NOT EXISTS report_images (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
  filename TEXT NOT NULL,
  width INTEGER NOT NULL,
  height INTEGER NOT NULL,
  phash TEXT,
  sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_report_images_report ON report_images(report_id);

CREATE TABLE IF NOT EXISTS ai_analyses (
  report_id TEXT PRIMARY KEY REFERENCES reports(id) ON DELETE CASCADE,
  engine TEXT NOT NULL CHECK (engine IN ('llm','rules')),
  model TEXT,
  category TEXT NOT NULL,
  severity TEXT NOT NULL,
  priority_score INTEGER NOT NULL,
  summary TEXT NOT NULL,
  department_key TEXT,
  entities TEXT,
  image_findings TEXT,
  reasoning TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS report_duplicates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
  duplicate_of_report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
  score REAL NOT NULL,
  reasons TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'suggested' CHECK (status IN ('suggested','confirmed','dismissed')),
  reviewed_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  reviewed_at TEXT,
  UNIQUE (report_id, duplicate_of_report_id)
);

CREATE TABLE IF NOT EXISTS report_status_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
  from_status TEXT,
  to_status TEXT NOT NULL,
  changed_by INTEGER REFERENCES users(id),
  note TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_status_history_report ON report_status_history(report_id, created_at);

CREATE TABLE IF NOT EXISTS verifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  action TEXT NOT NULL CHECK (action IN ('confirm','resolved','disputed','duplicate')),
  note TEXT,
  evidence_image TEXT,
  duplicate_of_report_id TEXT REFERENCES reports(id),
  created_at TEXT NOT NULL,
  UNIQUE (report_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_verifications_user ON verifications(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_verifications_report ON verifications(report_id);

CREATE TABLE IF NOT EXISTS xp_transactions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  amount INTEGER NOT NULL,
  reason TEXT NOT NULL,
  ref_type TEXT NOT NULL,
  ref_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (user_id, reason, ref_type, ref_id)
);
CREATE INDEX IF NOT EXISTS idx_xp_user_created ON xp_transactions(user_id, created_at);

CREATE TABLE IF NOT EXISTS abuse_flags (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER REFERENCES users(id),
  kind TEXT NOT NULL,
  detail TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_records (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  client_report_id TEXT NOT NULL,
  report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
  received_at TEXT NOT NULL,
  UNIQUE (user_id, client_report_id)
);
"""
