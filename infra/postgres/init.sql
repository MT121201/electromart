-- PostgreSQL initialization script
-- Run once when the container first starts

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Grant all privileges to app user
GRANT ALL PRIVILEGES ON DATABASE electromart TO em_user;
