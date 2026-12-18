\pset pager off
\timing on

SELECT now() AS captured_at, version();

SELECT name, setting, unit
FROM pg_settings
WHERE name IN (
  'max_connections',
  'shared_buffers',
  'work_mem',
  'maintenance_work_mem',
  'effective_cache_size',
  'track_io_timing',
  'shared_preload_libraries',
  'temp_file_limit'
)
ORDER BY name;

SELECT application_name, state, wait_event_type, wait_event, count(*)
FROM pg_stat_activity
WHERE datname = current_database()
GROUP BY 1, 2, 3, 4
ORDER BY 1, 2, 3, 4;

SELECT numbackends,
       xact_commit,
       xact_rollback,
       blks_read,
       blks_hit,
       CASE WHEN blks_hit + blks_read = 0 THEN NULL
            ELSE round(100.0 * blks_hit / (blks_hit + blks_read), 2)
       END AS cache_hit_percent,
       temp_files,
       temp_bytes,
       deadlocks,
       blk_read_time,
       blk_write_time
FROM pg_stat_database
WHERE datname = current_database();

SELECT count(*) AS active_connections
FROM pg_stat_activity
WHERE datname = current_database() AND state = 'active';

SELECT count(*) AS blocked_sessions
FROM pg_stat_activity
WHERE datname = current_database()
  AND cardinality(pg_blocking_pids(pid)) > 0;

SELECT locktype, mode, granted, count(*)
FROM pg_locks
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3;

SELECT pg_size_pretty(pg_database_size(current_database())) AS database_size;

SELECT CASE WHEN to_regclass('public.pg_stat_statements') IS NULL
            THEN 'not installed'
            ELSE 'installed'
       END AS pg_stat_statements_status;

-- Run only when pg_stat_statements is already installed and enabled. Do not restart a real database for the test.
-- SELECT queryid, calls, total_exec_time, mean_exec_time, rows,
--        shared_blks_read, shared_blks_hit, temp_blks_written
-- FROM pg_stat_statements
-- WHERE dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
-- ORDER BY total_exec_time DESC
-- LIMIT 20;
