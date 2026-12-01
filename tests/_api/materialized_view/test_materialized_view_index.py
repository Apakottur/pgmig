from tests._api.generate_setup import GenerateSetup


async def test_matview_index_on_created_matview(gen_setup: GenerateSetup) -> None:
    """
    Matview created on target with an index -> CREATE MATERIALIZED VIEW then CREATE INDEX.
    """
    await gen_setup.assert_diff(
        src=[],
        dst=["CREATE MATERIALIZED VIEW report AS SELECT 1 AS x", "CREATE INDEX report_x_idx ON report (x)"],
        diff=[
            'CREATE MATERIALIZED VIEW "public"."report" AS SELECT 1 AS x WITH NO DATA',
            "CREATE INDEX report_x_idx ON public.report USING btree (x)",
        ],
    )


async def test_matview_index_dropped_with_matview(gen_setup: GenerateSetup) -> None:
    """
    Matview (with an index) dropped -> DROP MATERIALIZED VIEW only; the index rides along.
    """
    await gen_setup.assert_diff(
        src=["CREATE MATERIALIZED VIEW report AS SELECT 1 AS x", "CREATE INDEX report_x_idx ON report (x)"],
        dst=[],
        diff=['DROP MATERIALIZED VIEW "public"."report"'],
    )


async def test_matview_index_recreated_with_changed_matview(gen_setup: GenerateSetup) -> None:
    """
    The gap this closes: a changed matview definition drops and recreates the matview,
    which loses its indexes, so every target index must be recreated after the matview.
    """
    await gen_setup.assert_diff(
        src=["CREATE MATERIALIZED VIEW report AS SELECT 1 AS x", "CREATE INDEX report_x_idx ON report (x)"],
        dst=["CREATE MATERIALIZED VIEW report AS SELECT 2 AS x", "CREATE INDEX report_x_idx ON report (x)"],
        diff=[
            'DROP MATERIALIZED VIEW "public"."report"',
            'CREATE MATERIALIZED VIEW "public"."report" AS SELECT 2 AS x WITH NO DATA',
            "CREATE INDEX report_x_idx ON public.report USING btree (x)",
        ],
    )


async def test_matview_index_recreated_over_retyped_column(gen_setup: GenerateSetup) -> None:
    """
    The bug this closes: a matview reading a column whose type changes is dropped and
    recreated even though its definition is unchanged (only the matview-on-column edge
    catches it), which loses its indexes -- including the unique index REFRESH CONCURRENTLY
    needs. The index differ must treat this matview as recreated and create every index fresh.
    """
    body = gen_setup.select_body("val", "t", "public.t")
    await gen_setup.assert_diff(
        src=[
            "CREATE TABLE t (id int, val integer)",
            "CREATE MATERIALIZED VIEW m AS SELECT val FROM t",
            "CREATE UNIQUE INDEX m_val ON m (val)",
        ],
        dst=[
            "CREATE TABLE t (id int, val bigint)",
            "CREATE MATERIALIZED VIEW m AS SELECT val FROM t",
            "CREATE UNIQUE INDEX m_val ON m (val)",
        ],
        diff=[
            'DROP MATERIALIZED VIEW "public"."m"',
            'ALTER TABLE "public"."t" ALTER COLUMN "val" TYPE bigint USING "val"::bigint',
            f'CREATE MATERIALIZED VIEW "public"."m" AS {body} WITH NO DATA',
            "CREATE UNIQUE INDEX m_val ON public.m USING btree (val)",
        ],
    )


async def test_matview_index_storage_parameter_set_in_place(gen_setup: GenerateSetup) -> None:
    """
    Matview index differing only in a storage parameter -> ALTER INDEX SET, matview untouched.
    """
    await gen_setup.assert_diff(
        both=["CREATE MATERIALIZED VIEW report AS SELECT 1 AS x"],
        src=["CREATE INDEX report_x_idx ON report (x)"],
        dst=["CREATE INDEX report_x_idx ON report (x) WITH (fillfactor = 80)"],
        diff=['ALTER INDEX "public"."report_x_idx" SET (fillfactor = \'80\')'],
    )
