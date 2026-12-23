-- Constraints (primary key, unique, check, and exclusion).
SELECT
    n.nspname AS schema_name,
    c.relname AS table_name,
    con.conname AS con_name,
    pg_get_constraintdef(con.oid) AS con_def,
    con.contype::text AS con_type,
    con.condeferrable AS con_deferrable,
    con.condeferred AS con_deferred,
    (
        SELECT
            array_agg(a.attname ORDER BY k.ord)
        FROM
            unnest(con.conkey)
            WITH ORDINALITY AS k (attnum, ord)
            JOIN pg_attribute a ON a.attrelid = con.conrelid
                AND a.attnum = k.attnum) AS con_columns,
        -- Every column of the owning table the constraint depends on directly: dropping any
        -- one of them makes Postgres drop the constraint too, so the diff must not then emit
        -- its own DROP CONSTRAINT. Only the constraint's own pg_depend rows count. A column
        -- an index-backed constraint reaches solely through an expression in its backing
        -- index is deliberately excluded: there the column drop maps to the constraint as a
        -- non-auto dependent and Postgres refuses it outright ("cannot drop column ...
        -- because other objects depend on it") rather than cascading, so the constraint is
        -- still there and its DROP CONSTRAINT must still be emitted. DISTINCT because a
        -- check constraint records both an auto and a normal dependency on its columns.
        (
            SELECT
                array_agg(DISTINCT a.attname)
            FROM
                pg_depend d
            JOIN pg_attribute a ON a.attrelid = d.refobjid
                AND a.attnum = d.refobjsubid
        WHERE
            d.classid = 'pg_constraint'::regclass
            AND d.objid = con.oid
            AND d.refclassid = 'pg_class'::regclass
            AND d.refobjid = con.conrelid
            AND d.refobjsubid > 0) AS con_dependency_columns,
        -- The columns the constraint reaches only through its backing index -- an exclusion
        -- constraint's expression or WHERE predicate, the one place a constraint can name a
        -- column without recording a dependency of its own. Dropping one of these does not
        -- cascade: the drop maps to the constraint as a non-auto dependent and Postgres
        -- refuses it outright, so the constraint has to be dropped before the column is.
        (
            SELECT
                array_agg(DISTINCT a.attname)
            FROM
                pg_depend d
                JOIN pg_attribute a ON a.attrelid = d.refobjid
                    AND a.attnum = d.refobjsubid
            WHERE
                con.conindid <> 0
                AND d.classid = 'pg_class'::regclass
                AND d.objid = con.conindid
                AND d.refclassid = 'pg_class'::regclass
                AND d.refobjid = con.conrelid
                AND d.refobjsubid > 0) AS con_index_dependency_columns,
        obj_description(con.oid, 'pg_constraint') AS con_comment,
    rtn.nspname AS con_referenced_table_schema,
    rt.relname AS con_referenced_table_name,
    rin.nspname AS con_referenced_index_schema,
    ri.relname AS con_referenced_index_name
FROM
    pg_constraint con
    JOIN pg_class c ON c.oid = con.conrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    -- The table a foreign key references, and the unique index on it the constraint depends
    -- on. A partition's index attached to a parent index goes away with that parent index, so
    -- resolve to the topmost one (pg_partition_root is NULL for an index outside any partition tree).
    LEFT JOIN pg_class rt ON con.contype = 'f'
        AND rt.oid = con.confrelid
    LEFT JOIN pg_namespace rtn ON rtn.oid = rt.relnamespace
    LEFT JOIN pg_class ri ON con.contype = 'f'
        AND ri.oid = COALESCE(pg_partition_root (con.conindid), con.conindid)
    LEFT JOIN pg_namespace rin ON rin.oid = ri.relnamespace
WHERE
    c.relkind IN ('r', 'p')
    AND con.contype IN ('p', 'u', 'c', 'f', 'x')
    -- Exclude constraints inherited from a partitioned parent (conparentid <> 0): they are
    -- (re)created by the parent's cascading ADD CONSTRAINT. A parent-level declaration and
    -- a child's own local constraint both have conparentid = 0 and are kept.
    AND con.conparentid = 0
    AND n.nspname NOT LIKE 'pg_%'
    AND n.nspname <> 'information_schema'
    -- Extension-ownership exclusion checklist (see the sibling queries: every query must
    -- carry all applicable legs or the loader KeyErrors on an object left in the model
    -- whose owner was dropped):
    --   [x] namespace leg    -- constraint in an extension-owned schema (n.oid)
    --   [x] owning-table leg -- constraint on an extension-owned table (c.oid)
    --   [-] self leg         -- an extension-owned constraint sits on an extension-owned
    --                           table, so the owning-table leg already excludes it
    AND NOT EXISTS (
        SELECT
            1
        FROM
            pg_depend d
        WHERE
            d.objid = n.oid
            AND d.deptype = 'e')
    -- Exclude constraints on tables an extension owns directly: they are recreated by
    -- CREATE EXTENSION, so re-emitting them would conflict.
    AND NOT EXISTS (
        SELECT
            1
        FROM
            pg_depend d
        WHERE
            d.objid = c.oid
            AND d.deptype = 'e');
