import pytest

from tests._api.generate_setup import GenerateSetup

# Shared setup: a referenced table (with a primary key) and a referencing table, on both sides.
_TABLES = [
    "CREATE TABLE team (id integer NOT NULL, CONSTRAINT team_pkey PRIMARY KEY (id))",
    "CREATE TABLE person (team_id integer)",
]


async def test_foreign_key_add(gen_setup: GenerateSetup) -> None:
    """
    Foreign key present in target but missing in source -> ADD CONSTRAINT.
    """
    await gen_setup.assert_diff(
        both=_TABLES,
        src=[],
        dst=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)"],
        diff=[
            'ALTER TABLE "public"."person" ADD CONSTRAINT "person_team_fkey" '
            "FOREIGN KEY (team_id) REFERENCES public.team(id)"
        ],
    )


async def test_foreign_key_drop(gen_setup: GenerateSetup) -> None:
    """
    Foreign key present in source but missing in target -> DROP CONSTRAINT.
    """
    await gen_setup.assert_diff(
        both=_TABLES,
        src=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)"],
        dst=[],
        diff=['ALTER TABLE "public"."person" DROP CONSTRAINT "person_team_fkey"'],
    )


async def test_foreign_key_rename(gen_setup: GenerateSetup) -> None:
    """
    Same definition on both sides, only the name differs -> RENAME CONSTRAINT.
    """
    await gen_setup.assert_diff(
        both=_TABLES,
        src=["ALTER TABLE person ADD CONSTRAINT person_team_old FOREIGN KEY (team_id) REFERENCES team (id)"],
        dst=["ALTER TABLE person ADD CONSTRAINT person_team_new FOREIGN KEY (team_id) REFERENCES team (id)"],
        diff=['ALTER TABLE "public"."person" RENAME CONSTRAINT "person_team_old" TO "person_team_new"'],
    )


async def test_foreign_key_definition_changed(gen_setup: GenerateSetup) -> None:
    """
    Same name, different definition -> DROP CONSTRAINT then ADD CONSTRAINT.
    """
    await gen_setup.assert_diff(
        both=_TABLES,
        src=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)"],
        dst=[
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey "
            "FOREIGN KEY (team_id) REFERENCES team (id) ON DELETE CASCADE"
        ],
        diff=[
            'ALTER TABLE "public"."person" DROP CONSTRAINT "person_team_fkey"',
            'ALTER TABLE "public"."person" ADD CONSTRAINT "person_team_fkey" '
            "FOREIGN KEY (team_id) REFERENCES public.team(id) ON DELETE CASCADE",
        ],
    )


async def test_foreign_key_add_deferrable(gen_setup: GenerateSetup) -> None:
    """
    Foreign key created with DEFERRABLE INITIALLY DEFERRED -> ADD CONSTRAINT carries the clause.
    """
    await gen_setup.assert_diff(
        both=_TABLES,
        src=[],
        dst=[
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey "
            "FOREIGN KEY (team_id) REFERENCES team (id) DEFERRABLE INITIALLY DEFERRED"
        ],
        diff=[
            'ALTER TABLE "public"."person" ADD CONSTRAINT "person_team_fkey" '
            "FOREIGN KEY (team_id) REFERENCES public.team(id) DEFERRABLE INITIALLY DEFERRED"
        ],
    )


async def test_foreign_key_make_deferrable(gen_setup: GenerateSetup) -> None:
    """
    Only the deferrability differs (not deferrable -> deferrable initially deferred): emit a
    single ALTER CONSTRAINT rather than dropping and re-adding the constraint.
    """
    await gen_setup.assert_diff(
        both=[
            *_TABLES,
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)",
        ],
        src=[],
        dst=[
            "ALTER TABLE person DROP CONSTRAINT person_team_fkey",
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey "
            "FOREIGN KEY (team_id) REFERENCES team (id) DEFERRABLE INITIALLY DEFERRED",
        ],
        diff=['ALTER TABLE "public"."person" ALTER CONSTRAINT "person_team_fkey" DEFERRABLE INITIALLY DEFERRED'],
    )


async def test_foreign_key_make_not_deferrable(gen_setup: GenerateSetup) -> None:
    """
    Deferrability drops away (deferrable initially deferred -> not deferrable): a single
    ALTER CONSTRAINT ... NOT DEFERRABLE.
    """
    await gen_setup.assert_diff(
        both=_TABLES,
        src=[
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey "
            "FOREIGN KEY (team_id) REFERENCES team (id) DEFERRABLE INITIALLY DEFERRED"
        ],
        dst=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)"],
        diff=['ALTER TABLE "public"."person" ALTER CONSTRAINT "person_team_fkey" NOT DEFERRABLE'],
    )


async def test_foreign_key_deferred_to_immediate(gen_setup: GenerateSetup) -> None:
    """
    Deferrable on both sides, only the initial timing differs (deferred -> immediate):
    ALTER CONSTRAINT ... DEFERRABLE INITIALLY IMMEDIATE.
    """
    await gen_setup.assert_diff(
        both=_TABLES,
        src=[
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey "
            "FOREIGN KEY (team_id) REFERENCES team (id) DEFERRABLE INITIALLY DEFERRED"
        ],
        dst=[
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey "
            "FOREIGN KEY (team_id) REFERENCES team (id) DEFERRABLE INITIALLY IMMEDIATE"
        ],
        diff=['ALTER TABLE "public"."person" ALTER CONSTRAINT "person_team_fkey" DEFERRABLE INITIALLY IMMEDIATE'],
    )


async def test_foreign_key_deferrable_unchanged(gen_setup: GenerateSetup) -> None:
    """
    Identical deferrable foreign key on both sides -> no migration SQL.
    """
    await gen_setup.assert_diff(
        both=[
            *_TABLES,
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey "
            "FOREIGN KEY (team_id) REFERENCES team (id) DEFERRABLE INITIALLY DEFERRED",
        ],
        src=[],
        dst=[],
        diff=[],
    )


async def test_foreign_key_deferrability_and_definition_change_recreates(gen_setup: GenerateSetup) -> None:
    """
    Both the deferrability and the referential action change at once: this is a real
    definition change, so it falls back to DROP + ADD (the ALTER CONSTRAINT fast path only
    covers a pure deferrability difference).
    """
    await gen_setup.assert_diff(
        both=_TABLES,
        src=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)"],
        dst=[
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey "
            "FOREIGN KEY (team_id) REFERENCES team (id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED"
        ],
        diff=[
            'ALTER TABLE "public"."person" DROP CONSTRAINT "person_team_fkey"',
            'ALTER TABLE "public"."person" ADD CONSTRAINT "person_team_fkey" '
            "FOREIGN KEY (team_id) REFERENCES public.team(id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED",
        ],
    )


async def test_foreign_key_add_ordered_after_referenced_pk(gen_setup: GenerateSetup) -> None:
    """
    Creating referenced and referencing tables together: the referenced PRIMARY KEY
    is added before the FOREIGN KEY, and both come after the CREATE TABLEs.
    """
    await gen_setup.assert_diff(
        src=[],
        dst=[
            "CREATE TABLE team (id integer NOT NULL, CONSTRAINT team_pkey PRIMARY KEY (id))",
            "CREATE TABLE person (team_id integer)",
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)",
        ],
        diff=[
            'CREATE TABLE "public"."person" ("team_id" integer)',
            'CREATE TABLE "public"."team" ("id" integer NOT NULL)',
            'ALTER TABLE "public"."team" ADD CONSTRAINT "team_pkey" PRIMARY KEY (id)',
            'ALTER TABLE "public"."person" ADD CONSTRAINT "person_team_fkey" FOREIGN KEY (team_id) REFERENCES public.team(id)',
        ],
    )


async def test_foreign_key_drop_ordered_before_referenced_table(gen_setup: GenerateSetup) -> None:
    """
    Dropping a referenced table: the FOREIGN KEY is dropped before the DROP TABLE.
    """
    await gen_setup.assert_diff(
        src=[
            "CREATE TABLE team (id integer NOT NULL, CONSTRAINT team_pkey PRIMARY KEY (id))",
            "CREATE TABLE person (team_id integer)",
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)",
        ],
        dst=["CREATE TABLE person (team_id integer)"],
        diff=[
            'ALTER TABLE "public"."person" DROP CONSTRAINT "person_team_fkey"',
            'DROP TABLE "public"."team"',
        ],
    )


async def test_foreign_key_add_not_enforced(gen_setup: GenerateSetup) -> None:
    """
    A NOT ENFORCED foreign key (Postgres 18+) rides through pg_get_constraintdef on a fresh ADD.
    """
    if gen_setup.pg_major < 18:
        pytest.skip("NOT ENFORCED constraints require Postgres 18+")
    await gen_setup.assert_diff(
        both=_TABLES,
        src=[],
        dst=[
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id) NOT ENFORCED"
        ],
        diff=[
            'ALTER TABLE "public"."person" ADD CONSTRAINT "person_team_fkey" '
            "FOREIGN KEY (team_id) REFERENCES public.team(id) NOT ENFORCED"
        ],
    )


async def test_foreign_key_enforce_to_not_enforced(gen_setup: GenerateSetup) -> None:
    """
    Only the enforced state differs (Postgres 18+): ALTER CONSTRAINT ... NOT ENFORCED, not drop + re-add.
    """
    if gen_setup.pg_major < 18:
        pytest.skip("NOT ENFORCED constraints require Postgres 18+")
    await gen_setup.assert_diff(
        both=_TABLES,
        src=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)"],
        dst=[
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id) NOT ENFORCED"
        ],
        diff=['ALTER TABLE "public"."person" ALTER CONSTRAINT "person_team_fkey" NOT ENFORCED'],
    )


async def test_foreign_key_not_enforced_to_enforced(gen_setup: GenerateSetup) -> None:
    """
    The reverse enforced-state change (Postgres 18+): ALTER CONSTRAINT ... ENFORCED.
    """
    if gen_setup.pg_major < 18:
        pytest.skip("NOT ENFORCED constraints require Postgres 18+")
    await gen_setup.assert_diff(
        both=_TABLES,
        src=[
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id) NOT ENFORCED"
        ],
        dst=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)"],
        diff=['ALTER TABLE "public"."person" ALTER CONSTRAINT "person_team_fkey" ENFORCED'],
    )


async def test_foreign_key_not_enforced_unchanged(gen_setup: GenerateSetup) -> None:
    """
    Identical NOT ENFORCED foreign key on both sides (Postgres 18+) -> no migration SQL.
    """
    if gen_setup.pg_major < 18:
        pytest.skip("NOT ENFORCED constraints require Postgres 18+")
    await gen_setup.assert_diff(
        both=[
            *_TABLES,
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey "
            "FOREIGN KEY (team_id) REFERENCES team (id) NOT ENFORCED",
        ],
        src=[],
        dst=[],
        diff=[],
    )


async def test_foreign_key_dropped_with_its_own_table_before_referenced_table(gen_setup: GenerateSetup) -> None:
    """
    Both the referencing table and the referenced table are dropped: the FOREIGN KEY
    must be dropped before either DROP TABLE, otherwise Postgres rejects dropping the
    referenced table while the referencing table's constraint still depends on it.
    """
    await gen_setup.assert_diff(
        src=[
            "CREATE TABLE team (id integer NOT NULL, CONSTRAINT team_pkey PRIMARY KEY (id))",
            "CREATE TABLE person (team_id integer)",
            "ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)",
        ],
        dst=[],
        diff=[
            'ALTER TABLE "public"."person" DROP CONSTRAINT "person_team_fkey"',
            'DROP TABLE "public"."person"',
            'DROP TABLE "public"."team"',
        ],
    )


async def test_foreign_key_validate(gen_setup: GenerateSetup) -> None:
    """
    Foreign key is NOT VALID in source, valid in target (same definition) ->
    VALIDATE CONSTRAINT in place, not a drop-and-recheck under a stronger lock.
    """
    await gen_setup.assert_diff(
        both=_TABLES,
        src=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id) NOT VALID"],
        dst=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)"],
        diff=['ALTER TABLE "public"."person" VALIDATE CONSTRAINT "person_team_fkey"'],
    )


async def test_foreign_key_becomes_not_valid(gen_setup: GenerateSetup) -> None:
    """
    Foreign key is valid in source, NOT VALID in target -> Postgres has no un-validate
    ALTER, so drop and re-add it NOT VALID.
    """
    await gen_setup.assert_diff(
        both=_TABLES,
        src=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id)"],
        dst=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id) NOT VALID"],
        diff=[
            'ALTER TABLE "public"."person" DROP CONSTRAINT "person_team_fkey"',
            'ALTER TABLE "public"."person" ADD CONSTRAINT "person_team_fkey" '
            "FOREIGN KEY (team_id) REFERENCES public.team(id) NOT VALID",
        ],
    )


async def test_foreign_key_add_not_valid(gen_setup: GenerateSetup) -> None:
    """
    New foreign key created NOT VALID -> the NOT VALID rides in the definition.
    """
    await gen_setup.assert_diff(
        both=_TABLES,
        src=[],
        dst=["ALTER TABLE person ADD CONSTRAINT person_team_fkey FOREIGN KEY (team_id) REFERENCES team (id) NOT VALID"],
        diff=[
            'ALTER TABLE "public"."person" ADD CONSTRAINT "person_team_fkey" '
            "FOREIGN KEY (team_id) REFERENCES public.team(id) NOT VALID"
        ],
    )


# A parent table whose id is covered by both a unique index and a primary key. Postgres ties a
# foreign key on id to the index created first, i.e. to the unique index.
_PARENT = "CREATE TABLE parent (id bigint NOT NULL, x integer)"
_PARENT_UNIQUE_INDEX = "CREATE UNIQUE INDEX parent_id_key ON parent (id)"
_PARENT_PKEY = "ALTER TABLE parent ADD CONSTRAINT parent_pkey PRIMARY KEY (id)"
_CHILD = "CREATE TABLE child (parent_id bigint)"
_CHILD_FK = "ALTER TABLE child ADD CONSTRAINT child_fk FOREIGN KEY (parent_id) REFERENCES parent (id)"

_DROP_CHILD_FK = 'ALTER TABLE "public"."child" DROP CONSTRAINT "child_fk"'
_ADD_CHILD_FK = (
    'ALTER TABLE "public"."child" ADD CONSTRAINT "child_fk" FOREIGN KEY (parent_id) REFERENCES public.parent(id)'
)


@pytest.mark.parametrize("index_concurrently", [False, True])
async def test_foreign_key_recreated_around_index_drop(gen_setup: GenerateSetup, *, index_concurrently: bool) -> None:
    """
    The unique index a foreign key relies on is dropped -> the foreign key is dropped before it
    and re-added after, moving to the primary key. Its comment comes back too.
    """
    comment = "COMMENT ON CONSTRAINT child_fk ON child IS 'note'"
    await gen_setup.assert_diff(
        src=[_PARENT, _PARENT_UNIQUE_INDEX, _PARENT_PKEY, _CHILD, _CHILD_FK, comment],
        dst=[_PARENT, _PARENT_PKEY, _CHILD, _CHILD_FK, comment],
        diff=[
            _DROP_CHILD_FK,
            f'DROP INDEX {"CONCURRENTLY " if index_concurrently else ""}"public"."parent_id_key"',
            _ADD_CHILD_FK,
            'COMMENT ON CONSTRAINT "child_fk" ON "public"."child" IS \'note\'',
        ],
        index_concurrently=index_concurrently,
        # A multi-statement execute is an implicit transaction, which CONCURRENTLY rejects.
        apply=not index_concurrently,
    )


async def test_foreign_key_recreated_around_unique_constraint_drop(gen_setup: GenerateSetup) -> None:
    """
    The unique constraint a foreign key relies on is dropped -> the foreign key is recreated.
    """
    unique = "ALTER TABLE parent ADD CONSTRAINT parent_id_key UNIQUE (id)"
    await gen_setup.assert_diff(
        src=[_PARENT, unique, _PARENT_PKEY, _CHILD, _CHILD_FK],
        dst=[_PARENT, _PARENT_PKEY, _CHILD, _CHILD_FK],
        diff=[_DROP_CHILD_FK, 'ALTER TABLE "public"."parent" DROP CONSTRAINT "parent_id_key"', _ADD_CHILD_FK],
    )


async def test_foreign_key_recreated_around_index_redefinition(gen_setup: GenerateSetup) -> None:
    """
    The index a foreign key relies on is dropped and recreated under its own name -> the
    foreign key is recreated around both.
    """
    await gen_setup.assert_diff(
        src=[_PARENT, _PARENT_UNIQUE_INDEX, _CHILD, _CHILD_FK],
        dst=[_PARENT, f"{_PARENT_UNIQUE_INDEX} INCLUDE (x)", _CHILD, _CHILD_FK],
        diff=[
            _DROP_CHILD_FK,
            'DROP INDEX "public"."parent_id_key"',
            "CREATE UNIQUE INDEX parent_id_key ON public.parent USING btree (id) INCLUDE (x)",
            _ADD_CHILD_FK,
        ],
    )


async def test_foreign_key_recreated_when_primary_key_replaces_index(gen_setup: GenerateSetup) -> None:
    """
    The index a foreign key relies on gives way to a new primary key -> the foreign key is
    re-added only once the primary key exists.
    """
    await gen_setup.assert_diff(
        src=[_PARENT, _PARENT_UNIQUE_INDEX, _CHILD, _CHILD_FK],
        dst=[_PARENT, _PARENT_PKEY, _CHILD, _CHILD_FK],
        diff=[
            _DROP_CHILD_FK,
            'DROP INDEX "public"."parent_id_key"',
            'ALTER TABLE "public"."parent" ADD CONSTRAINT "parent_pkey" PRIMARY KEY (id)',
            _ADD_CHILD_FK,
        ],
    )


@pytest.mark.parametrize(
    "unique",
    [
        f"{_PARENT_UNIQUE_INDEX} INCLUDE (x)",
        "ALTER TABLE parent ADD CONSTRAINT parent_id_key UNIQUE (id) INCLUDE (x)",
    ],
    ids=["index", "constraint"],
)
async def test_foreign_key_recreated_around_included_column_drop(gen_setup: GenerateSetup, unique: str) -> None:
    """
    Dropping a column takes the index a foreign key relies on with it -> the foreign key is
    dropped before the column is.
    """
    await gen_setup.assert_diff(
        src=[_PARENT, unique, _PARENT_PKEY, _CHILD, _CHILD_FK],
        dst=["CREATE TABLE parent (id bigint NOT NULL)", _PARENT_PKEY, _CHILD, _CHILD_FK],
        diff=[_DROP_CHILD_FK, 'ALTER TABLE "public"."parent" DROP COLUMN "x"', _ADD_CHILD_FK],
    )


async def test_foreign_key_renamed_and_index_dropped(gen_setup: GenerateSetup) -> None:
    """
    A foreign key renamed in the same migration that drops its index is recreated, not renamed.
    """
    await gen_setup.assert_diff(
        src=[_PARENT, _PARENT_UNIQUE_INDEX, _PARENT_PKEY, _CHILD, _CHILD_FK],
        dst=[_PARENT, _PARENT_PKEY, _CHILD, _CHILD_FK.replace("child_fk", "child_fk_new")],
        diff=[
            _DROP_CHILD_FK,
            'DROP INDEX "public"."parent_id_key"',
            _ADD_CHILD_FK.replace("child_fk", "child_fk_new"),
        ],
    )


async def test_foreign_key_kept_when_index_renamed(gen_setup: GenerateSetup) -> None:
    """
    A rename keeps the index, so the foreign key relying on it is left alone.
    """
    await gen_setup.assert_diff(
        src=[_PARENT, _PARENT_UNIQUE_INDEX, _CHILD, _CHILD_FK],
        dst=[_PARENT, _PARENT_UNIQUE_INDEX.replace("parent_id_key", "parent_id_new"), _CHILD, _CHILD_FK],
        diff=['ALTER INDEX "public"."parent_id_key" RENAME TO "parent_id_new"'],
    )


async def test_foreign_key_kept_when_index_options_altered(gen_setup: GenerateSetup) -> None:
    """
    An in-place storage-parameter change keeps the index, so the foreign key is left alone.
    """
    await gen_setup.assert_diff(
        src=[_PARENT, _PARENT_UNIQUE_INDEX, _CHILD, _CHILD_FK],
        dst=[_PARENT, f"{_PARENT_UNIQUE_INDEX} WITH (fillfactor = 70)", _CHILD, _CHILD_FK],
        diff=['ALTER INDEX "public"."parent_id_key" SET (fillfactor = \'70\')'],
    )


async def test_foreign_key_kept_when_other_index_dropped(gen_setup: GenerateSetup) -> None:
    """
    Dropping an equivalent index the foreign key does not rely on leaves the foreign key alone.
    """
    await gen_setup.assert_diff(
        src=[_PARENT, _PARENT_PKEY, _PARENT_UNIQUE_INDEX, _CHILD, _CHILD_FK],
        dst=[_PARENT, _PARENT_PKEY, _CHILD, _CHILD_FK],
        diff=['DROP INDEX "public"."parent_id_key"'],
    )


async def test_foreign_key_relying_on_different_index_is_no_diff(gen_setup: GenerateSetup) -> None:
    """
    Which of two equivalent indexes a foreign key relies on is an accident of creation order,
    not a schema difference.
    """
    await gen_setup.assert_diff(
        src=[_PARENT, _PARENT_UNIQUE_INDEX, _PARENT_PKEY, _CHILD, _CHILD_FK],
        dst=[_PARENT, _PARENT_PKEY, _PARENT_UNIQUE_INDEX, _CHILD, _CHILD_FK],
        diff=[],
    )


@pytest.mark.parametrize("referenced", ["parent", "parent_0"])
async def test_foreign_key_recreated_around_partitioned_index_drop(gen_setup: GenerateSetup, referenced: str) -> None:
    """
    Dropping a partitioned table's index takes its partitions' indexes with it -> a foreign key
    to the parent, or directly to a partition, is recreated.
    """
    tables = [
        "CREATE TABLE parent (id bigint NOT NULL) PARTITION BY HASH (id)",
        "CREATE TABLE parent_0 PARTITION OF parent FOR VALUES WITH (MODULUS 1, REMAINDER 0)",
    ]
    foreign_key = _CHILD_FK.replace("parent (id)", f"{referenced} (id)")
    await gen_setup.assert_diff(
        src=[*tables, _PARENT_UNIQUE_INDEX, _PARENT_PKEY, _CHILD, foreign_key],
        dst=[*tables, _PARENT_PKEY, _CHILD, foreign_key],
        diff=[
            _DROP_CHILD_FK,
            'DROP INDEX "public"."parent_id_key"',
            _ADD_CHILD_FK.replace("public.parent(", f"public.{referenced}("),
        ],
    )


async def test_foreign_key_recreated_around_repartitioned_table(gen_setup: GenerateSetup) -> None:
    """
    A referenced table recreated for a partition key change -> the foreign key is recreated.
    """
    await gen_setup.assert_diff(
        src=[_PARENT, _PARENT_PKEY, _CHILD, _CHILD_FK],
        dst=[f"{_PARENT} PARTITION BY HASH (id)", _PARENT_PKEY, _CHILD, _CHILD_FK],
        diff=[
            _DROP_CHILD_FK,
            'DROP TABLE "public"."parent"',
            'CREATE TABLE "public"."parent" ("id" bigint NOT NULL, "x" integer) PARTITION BY HASH (id)',
            'ALTER TABLE "public"."parent" ADD CONSTRAINT "parent_pkey" PRIMARY KEY (id)',
            _ADD_CHILD_FK,
        ],
    )


async def test_foreign_key_between_repartitioned_tables(gen_setup: GenerateSetup) -> None:
    """
    Both ends of a foreign key are recreated for a partition key change -> the foreign key is
    dropped explicitly, since the referenced table may be dropped first.
    """
    # "pupil" sorts after "parent", so the referenced table's DROP TABLE comes first.
    child = _CHILD.replace("child", "pupil")
    foreign_key = _CHILD_FK.replace("TABLE child", "TABLE pupil")
    await gen_setup.assert_diff(
        src=[_PARENT, _PARENT_PKEY, child, foreign_key],
        dst=[
            f"{_PARENT} PARTITION BY HASH (id)",
            _PARENT_PKEY,
            f"{child} PARTITION BY HASH (parent_id)",
            foreign_key,
        ],
        diff=[
            _DROP_CHILD_FK.replace('"child"', '"pupil"'),
            'DROP TABLE "public"."parent"',
            'DROP TABLE "public"."pupil"',
            'CREATE TABLE "public"."parent" ("id" bigint NOT NULL, "x" integer) PARTITION BY HASH (id)',
            'CREATE TABLE "public"."pupil" ("parent_id" bigint) PARTITION BY HASH (parent_id)',
            'ALTER TABLE "public"."parent" ADD CONSTRAINT "parent_pkey" PRIMARY KEY (id)',
            _ADD_CHILD_FK.replace('"child"', '"pupil"'),
        ],
    )


async def test_foreign_key_recreated_around_partition_drop(gen_setup: GenerateSetup) -> None:
    """
    A foreign key to a partitioned table also depends on its partitions, so dropping one of
    them recreates the foreign key.
    """
    parent = "CREATE TABLE parent (id bigint NOT NULL) PARTITION BY RANGE (id)"
    partition = "CREATE TABLE parent_0 PARTITION OF parent FOR VALUES FROM (0) TO (10)"
    await gen_setup.assert_diff(
        src=[parent, partition, _PARENT_PKEY, _CHILD, _CHILD_FK],
        dst=[parent, _PARENT_PKEY, _CHILD, _CHILD_FK],
        diff=[_DROP_CHILD_FK, 'DROP TABLE "public"."parent_0"', _ADD_CHILD_FK],
    )


async def test_foreign_key_recreated_around_nested_repartition(gen_setup: GenerateSetup) -> None:
    """
    A partition recreated for a partition key change -> a foreign key to the table above it is
    recreated.
    """
    parent = "CREATE TABLE parent (id bigint NOT NULL) PARTITION BY HASH (id)"
    partition = "CREATE TABLE parent_0 PARTITION OF parent FOR VALUES WITH (MODULUS 1, REMAINDER 0) PARTITION BY"
    await gen_setup.assert_diff(
        src=[parent, f"{partition} HASH (id)", _PARENT_PKEY, _CHILD, _CHILD_FK],
        dst=[parent, f"{partition} RANGE (id)", _PARENT_PKEY, _CHILD, _CHILD_FK],
        diff=[
            _DROP_CHILD_FK,
            'DROP TABLE "public"."parent_0"',
            'CREATE TABLE "public"."parent_0" PARTITION OF "public"."parent" '
            "FOR VALUES WITH (modulus 1, remainder 0) PARTITION BY RANGE (id)",
            _ADD_CHILD_FK,
        ],
    )
