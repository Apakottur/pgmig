-- Indexes (standalone only; constraint-backed indexes are excluded).
SELECT
    n.nspname AS schema_name,
    c.relname AS relation_name,
    ic.relname AS index_name,
    stripped.def AS index_def,
    replace(stripped.def, 'INDEX ' || quote_ident(ic.relname) || ' ON ', 'INDEX ON ') AS index_canonical,
    -- Every column of the owning relation the index depends on: dropping any one of them
    -- makes Postgres drop the index too, so the diff must not then emit its own DROP INDEX.
    -- pg_depend is the whole set -- indkey carries a bare 0 for an expression key and says
    -- nothing at all about a partial index's WHERE predicate.
    (
        SELECT
            array_agg(DISTINCT a.attname)
        FROM
            pg_depend d
            JOIN pg_attribute a ON a.attrelid = d.refobjid
                AND a.attnum = d.refobjsubid
        WHERE
            d.classid = 'pg_class'::regclass
            AND d.objid = i.indexrelid
            AND d.refclassid = 'pg_class'::regclass
            AND d.refobjid = i.indrelid
            AND d.refobjsubid > 0) AS index_dependency_columns,
    -- pg_class.reloptions (key=value storage parameters): indexes differing only in these are
    -- altered in place (ALTER INDEX ... SET/RESET), which a partitioned-parent index rejects.
    ic.reloptions AS index_options,
    ic.relkind = 'I' AS index_is_partitioned,
    obj_description(i.indexrelid, 'pg_class') AS index_comment
FROM
    pg_index i
    JOIN pg_class ic ON ic.oid = i.indexrelid
    JOIN pg_class c ON c.oid = i.indrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    -- A partitioned-parent index deparses as "... ON ONLY parent ..."; strip ONLY once here so
    -- the emitted CREATE INDEX cascades to (and stays valid across) all partitions, and
    -- index_canonical derives from the same stripped definition.
    CROSS JOIN LATERAL (
        SELECT
            replace(pg_get_indexdef(i.indexrelid), ' ON ONLY ', ' ON ') AS def) stripped
WHERE
    c.relkind IN ('r', 'p')
    AND n.nspname NOT LIKE 'pg_%'
    AND n.nspname <> 'information_schema'
    -- Exclude the auto-created child mirror indexes of a partitioned-parent index: they
    -- are (re)created by the parent's cascading CREATE INDEX, so emitting them too would
    -- duplicate and never converge. A child's own local index has no pg_inherits row.
    AND NOT EXISTS (
        SELECT
            1
        FROM
            pg_inherits ii
        WHERE
            ii.inhrelid = i.indexrelid)
    -- Extension-ownership exclusion checklist (see the sibling queries: every query must
    -- carry all applicable legs or the loader KeyErrors on an object left in the model
    -- whose owner was dropped):
    --   [x] namespace leg    -- index in an extension-owned schema (n.oid)
    --   [x] owning-table leg -- index on an extension-owned table (c.oid)
    --   [-] self leg         -- an extension-owned index sits on an extension-owned
    --                           table, so the owning-table leg already excludes it
    AND NOT EXISTS (
        SELECT
            1
        FROM
            pg_depend d
        WHERE
            d.objid = n.oid
            AND d.deptype = 'e')
    -- Exclude indexes on tables an extension owns directly: they are recreated by
    -- CREATE EXTENSION, so re-emitting them would conflict.
    AND NOT EXISTS (
        SELECT
            1
        FROM
            pg_depend d
        WHERE
            d.objid = c.oid
            AND d.deptype = 'e')
    AND NOT i.indisprimary
    AND NOT EXISTS (
        SELECT
            1
        FROM
            pg_depend d
        WHERE
            d.classid = 'pg_class'::regclass
            AND d.objid = i.indexrelid
            AND d.refclassid = 'pg_constraint'::regclass
            AND d.deptype = 'i')
ORDER BY
    n.nspname,
    c.relname,
    ic.relname;
