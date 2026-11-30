CREATE ROLE jarvis_migrator LOGIN PASSWORD 'jarvis-migrator-dev';
CREATE ROLE jarvis_runtime LOGIN PASSWORD 'jarvis-runtime-dev';
CREATE ROLE jarvis_memory LOGIN PASSWORD 'jarvis-memory-dev';

ALTER DATABASE jarvis OWNER TO jarvis_migrator;
REVOKE ALL ON DATABASE jarvis FROM PUBLIC;
GRANT CONNECT ON DATABASE jarvis TO jarvis_migrator, jarvis_runtime, jarvis_memory;
CREATE EXTENSION vector;
ALTER ROLE postgres PASSWORD NULL;
